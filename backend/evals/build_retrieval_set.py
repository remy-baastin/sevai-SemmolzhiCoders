"""Build the retrieval benchmark: one realistic citizen request per sampled scheme.

For each sampled scheme an LLM reads the scheme's benefits and eligibility and
writes the kind of request a person it is meant for would type -- describing
their situation and need, never naming the scheme. Retrieval is then scored on
whether that scheme comes back for that request.

Synthetic queries are a standard way to benchmark search when no query logs
exist (e.g. BEIR-style generated queries). Leaky queries (copying 3+ words of
the scheme name, or its acronym) are rejected and regenerated.

    python -m evals.build_retrieval_set --n 300
"""
import argparse
import json
import random
import re
from collections import defaultdict
from pathlib import Path

from compiler.client import GroqJSON, LLMError, QuotaExhausted, make_llm
from pipeline import config as pconfig
from pipeline import io as pio

OUT = Path(__file__).parent / "data" / "retrieval_queries.jsonl"

SYSTEM = """You write realistic test questions for an Indian government-scheme finder.

Given one scheme, write ONE request that a person this scheme is meant for might type.
- First person, plain simple English, 12 to 35 words, like a real citizen typing on a phone.
- Describe their situation and what they need (money, loan, scholarship, training, pension...).
- Mention their state only if the scheme is limited to one state.
- NEVER use the scheme's name, its acronym, the department or ministry name.
Return JSON: {"query": "..."}"""

GENERIC = {"scheme", "yojana", "the", "for", "of", "and", "to", "in", "a", "under", "assistance",
           "financial", "programme", "program", "state", "national", "scheme:", "-", "&"}


def _snip(text, n=600):
    text = " ".join((text or "").split())
    return text[:n]


def leaks(query: str, name: str) -> bool:
    q = query.lower()
    words = [w for w in re.findall(r"[a-z]+", name.lower())]
    for i in range(len(words) - 2):
        if " ".join(words[i:i + 3]) in q:
            return True
    acronym = re.findall(r"\b([A-Z]{3,})\b", name)
    return any(a.lower() in re.findall(r"[a-z]+", q) for a in acronym)


def sample(records, n, seed=7):
    """Stratified by primary category so big categories don't dominate."""
    rng = random.Random(seed)
    by_cat = defaultdict(list)
    for r in records:
        cats = r["derived"]["categories"]["value"] or ["Other"]
        by_cat[cats[0]].append(r)
    for v in by_cat.values():
        rng.shuffle(v)
    picked, cats = [], sorted(by_cat)
    while len(picked) < n and any(by_cat.values()):
        for c in cats:
            if by_cat[c] and len(picked) < n:
                picked.append(by_cat[c].pop())
    return picked


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=300)
    ap.add_argument("--model", default=None, help="override the generator model")
    args = ap.parse_args()

    records = list(pio.read_jsonl(pconfig.STAGE_OUTPUTS[3]))
    done = {}
    if OUT.exists():
        done = {r["scheme_id"]: r for r in pio.read_jsonl(OUT)}
    llm = GroqJSON(model=args.model) if args.model else make_llm(requests_per_second=0.5)
    print(f"generator: {llm.model}; {len(done)} queries already built")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    for i, r in enumerate(sample(records, args.n), 1):
        if r["id"] in done:
            continue
        n = r["normalized"]
        state = r["derived"]["state"]["value"]
        user = (f"SCHEME NAME (do not use): {n['scheme_name']}\n"
                f"LIMITED TO STATE: {state or 'no, all India'}\n"
                f"BENEFITS: {_snip(n.get('benefits'))}\n"
                f"ELIGIBILITY: {_snip(n.get('eligibility'))}")
        query = None
        for _ in range(3):
            try:
                out = llm.ask([{"role": "system", "content": SYSTEM},
                               {"role": "user", "content": user}], temperature=0.7)
            except QuotaExhausted as exc:
                print(f"stopped: quota used up ({str(exc)[:100]}). Rerun later to continue.")
                return
            except LLMError as exc:
                print(f"  ! {r['id']}: {str(exc)[:80]}")
                break
            q = (out.get("query") or "").strip()
            if 8 <= len(q.split()) <= 45 and not leaks(q, n["scheme_name"]):
                query = q
                break
        if not query:
            continue
        done[r["id"]] = {
            "scheme_id": r["id"], "scheme_name": n["scheme_name"], "state": state,
            "level": r["derived"]["level"]["value"],
            "category": (r["derived"]["categories"]["value"] or ["Other"])[0],
            "query": query, "generator": llm.model,
        }
        pio.write_jsonl(OUT, list(done.values()))
        if i % 25 == 0:
            print(f"  {len(done)} queries")
    print(f"done: {len(done)} queries -> {OUT}")


if __name__ == "__main__":
    main()
