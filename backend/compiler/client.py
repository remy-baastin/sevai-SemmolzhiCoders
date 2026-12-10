"""Thin LLM clients (Groq or Gemini): JSON in, parsed JSON out, with backoff and pacing.

Rate limiting is a token bucket on our side -- the public Groq tier throttles
hard, and a compile run that dies at scheme 2,900 for impatience is a waste of
everyone's quota. Every call is checkpointed by the orchestrator, so a crash
or a Ctrl-C resumes where it left off.
"""

import json
import os
import re
import time

import httpx
from dotenv import load_dotenv

DEFAULT_MODEL = "openai/gpt-oss-20b"


class LLMError(Exception):
    pass


class QuotaExhausted(LLMError):
    """Daily quota is used up: retrying today is pointless. Callers that batch
    (the compiler) stop instead of recording the item as failed."""


class GroqJSON:
    def __init__(self, model=None, requests_per_second=1.0, max_retries=5):
        load_dotenv()
        key = os.getenv("GROQ_API_KEY")
        if not key:
            raise LLMError("GROQ_API_KEY missing from backend/.env")
        from groq import Groq
        self.client = Groq(api_key=key)
        self.model = model or os.getenv("COMPILER_MODEL", DEFAULT_MODEL)
        self.min_interval = 1.0 / requests_per_second
        self.max_retries = max_retries
        self._last_call = 0.0
        self.calls = 0

    def _complete(self, messages, temperature):
        reply = self.client.chat.completions.create(
            model=self.model, messages=messages, temperature=temperature,
        )
        return reply.choices[0].message.content

    def _pace(self):
        wait = self.min_interval - (time.monotonic() - self._last_call)
        if wait > 0:
            time.sleep(wait)
        self._last_call = time.monotonic()

    # Fallback order when the active model's daily/token quota is exhausted
    # (an HTTP 429 whose body says tokens/day, which backoff cannot fix).
    # Names are matched as substrings against what the account actually
    # serves via models.list(), so a renamed model degrades to "skip".
    # Only models strong enough to write valid rule trees: small models
    # (llama-3.1-8b, gemma2-9b) produced mostly invalid output in practice.
    FALLBACK_PREFERENCE = ("gpt-oss-120b", "qwen3")

    def _available_models(self):
        try:
            return [m.id for m in self.client.models.list().data]
        except Exception:
            return []

    def _switch_model(self):
        served = self._available_models()
        for want in self.FALLBACK_PREFERENCE:
            for model_id in served:
                if want in model_id and model_id != self.model:
                    print(f"  !! quota exhausted on {self.model}; switching to {model_id}")
                    self.model = model_id
                    return True
        return False

    @staticmethod
    def _quota_exhausted(exc) -> bool:
        text = str(exc).lower()
        return "429" in text and ("day" in text or "quota" in text or "tpd" in text)

    def ask(self, messages, temperature=0.0):
        """One chat call, returns parsed JSON from the reply."""
        last_error = None
        for attempt in range(self.max_retries):
            self._pace()
            try:
                self.calls += 1
                return self._parse(self._complete(messages, temperature))
            except LLMError:
                raise  # unparseable content / quota: the caller's problem, not a retry
            except Exception as exc:  # rate limits, transient network
                last_error = exc
                if self._quota_exhausted(exc):
                    if self._switch_model():
                        continue  # retry immediately on the fallback model
                    raise QuotaExhausted(str(exc)[:300]) from exc
                time.sleep(min(2 ** attempt * 2, 60))
        raise LLMError(f"gave up after {self.max_retries} attempts: {last_error}")

    def ask_text(self, messages, temperature=0.3):
        """Like ask(), but returns the raw reply text (for prose generation)."""
        last_error = None
        for attempt in range(self.max_retries):
            self._pace()
            try:
                self.calls += 1
                return self._complete(messages, temperature).strip()
            except Exception as exc:
                last_error = exc
                if self._quota_exhausted(exc):
                    if self._switch_model():
                        continue
                    raise QuotaExhausted(str(exc)[:300]) from exc
                time.sleep(min(2 ** attempt * 2, 60))
        raise LLMError(f"gave up after {self.max_retries} attempts: {last_error}")

    @staticmethod
    def _parse(content: str):
        # Models wrap JSON in ```json fences or prose despite instructions.
        match = re.search(r"\{.*\}", content, re.DOTALL)
        if not match:
            raise LLMError(f"no JSON object in reply: {content[:120]!r}")
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError as exc:
            raise LLMError(f"malformed JSON: {exc}") from exc


class GeminiJSON(GroqJSON):
    """Same interface, backed by Google Gemini's OpenAI-compatible endpoint."""

    ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
    MODELS_URL = "https://generativelanguage.googleapis.com/v1beta/models"
    # newest first; Google retires names for new keys, so the first model this
    # key can actually call is used (GEMINI_MODEL pins one; "auto" = pick)
    PREFERENCE = ["gemini-3.5-flash", "gemini-3-flash", "gemini-3.5-flash-lite",
                  "gemini-3-flash-lite", "gemini-2.5-flash", "gemini-2.0-flash"]

    def __init__(self, model=None, requests_per_second=1.0, max_retries=5):
        load_dotenv()
        self.key = os.getenv("GEMINI_API_KEY")
        if not self.key:
            raise LLMError("GEMINI_API_KEY missing from backend/.env")
        self.http = httpx.Client(timeout=60)
        self.model = model or self._resolve_model()
        self.min_interval = 1.0 / requests_per_second
        self.max_retries = max_retries
        self._last_call = 0.0
        self.calls = 0

    def _resolve_model(self):
        wanted = (os.getenv("GEMINI_MODEL") or "auto").strip()
        candidates = ([wanted] if wanted != "auto" else []) + self.PREFERENCE
        try:
            r = self.http.get(self.MODELS_URL, headers={"x-goog-api-key": self.key},
                              params={"pageSize": 200})
            r.raise_for_status()
            listed = [m["name"].split("/")[-1] for m in r.json().get("models", [])
                      if "generateContent" in m.get("supportedGenerationMethods", [])]
            ordered = [c for c in candidates if c in listed]
            ordered += sorted((n for n in listed if "flash" in n and n not in ordered), reverse=True)
        except Exception:
            ordered = candidates
        for name in ordered:
            try:
                self.model = name
                self._complete([{"role": "user", "content": "Reply with OK"}], 0.0)
                print(f"[gemini] using {name}")
                return name
            except Exception as exc:
                print(f"[gemini] {name} unavailable: {str(exc)[:120]}")
        raise LLMError("no usable Gemini model for this key")

    def _complete(self, messages, temperature):
        r = self.http.post(
            self.ENDPOINT,
            headers={"Authorization": f"Bearer {self.key}"},
            json={"model": self.model, "messages": messages, "temperature": temperature},
        )
        if r.status_code >= 400:
            raise RuntimeError(f"{r.status_code} {r.text[:200]}")
        return r.json()["choices"][0]["message"]["content"] or ""

    def _switch_model(self):
        return False

    @staticmethod
    def _quota_exhausted(exc) -> bool:
        text = str(exc).lower()
        return "429" in text and ("per day" in text or "perday" in text or "daily" in text)


def make_llm(requests_per_second=1.0):
    """Gemini if GEMINI_API_KEY is set, else Groq if GROQ_API_KEY is set.

    Set LLM_PROVIDER=groq or =gemini to force one.
    """
    load_dotenv()
    provider = os.getenv("LLM_PROVIDER", "").lower()
    if provider == "groq" or (not provider and not os.getenv("GEMINI_API_KEY")):
        return GroqJSON(requests_per_second=requests_per_second)
    return GeminiJSON(requests_per_second=requests_per_second)
