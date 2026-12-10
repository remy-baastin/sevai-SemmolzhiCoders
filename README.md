# Sev-ai: government scheme discovery

Sev-ai helps Indian citizens find the government schemes they qualify for. Describe yourself in chat ("I am a farmer in Tamil Nadu"), or upload a document such as a marksheet or certificate. You get the matching schemes, a verdict on each and what is still missing.

**Live app: https://sev-ai.pages.dev** · API: https://sev-ai.onrender.com/docs (free hosting: the first request after a quiet spell takes about a minute while the API wakes up).

The app has five parts: **Home**, a **scheme explorer** (search and filter all 3,397 schemes, with a page per scheme: benefits, who can apply, documents, how to apply, official link), **Ask Sev-ai** chat, **My profile** (fill in facts or read them from a certificate on your device) and an **application tracker** with document checklists.

![Sev-ai demo: on-device extraction, chat, and the server-memory panel](docs/screenshot.png)

## Why it is built this way

- **Rules decide eligibility, not an LLM.** An LLM turns each scheme's eligibility text into a rule tree once, offline, and every rule is checked against its source text. At request time a deterministic three-valued engine (eligible / not eligible / need more info) gives the verdict. The LLM only phrases the answer, and if it is unavailable the app still works.
- **Documents never reach the server.** OCR and a small on-device model (Qwen 0.5B/1.5B in the browser) read the document locally. Only derived attributes such as `state` or `occupation` are sent. The right-hand panel shows everything the server stores, and the API rejects identifying fields.
- **Real data.** It covers 3,397 schemes from myScheme, normalised by a reproducible pipeline that uses only the Python standard library.

## Stack

FastAPI · Python 3.12 · bge-small embeddings + BM25 hybrid retrieval with a MiniLM cross-encoder reranker (ONNX Runtime) · Gemini or Groq (rule compiler + chat narration) · Tesseract.js + WebLLM in the browser · 68 pytest tests.

## Run it

```powershell
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt   # serving only: no PyTorch, ~470 MB RAM
python -m uvicorn server:app --port 8000
```

The search index is committed (`backend/data/index/`). To rebuild the data and index:

```powershell
pip install -r requirements-build.txt
python -m pipeline run          # scheme data (~10 s, stdlib only)
python -m rag build             # embeddings for 3,397 schemes + 22,107 passages
```

Open <http://localhost:8000/app/> for the demo, or <http://localhost:8000/docs> for the API.

The LLM key is optional: `GEMINI_API_KEY` (used first) or `GROQ_API_KEY`, in `backend/.env`. Without one, search and the rule-based verdicts still work, but chat replies are not written in prose and attributes are not extracted from free text. `GEMINI_MODEL` overrides the default `gemini-2.5-flash`.

```powershell
python -m pytest tests/ -q      # 68 tests, no network (needs requirements-build.txt)
```

## Deploy

Frontend: `cd web; npm install; npm run build; npx wrangler pages deploy` (Cloudflare Pages, `BACKEND_URL` in `web/wrangler.toml`).

API: 
`render.yaml` is a Render Blueprint for the free plan: New → Blueprint → this repo. Queries are embedded with the int8 ONNX export of bge-small (cosine ≥ 0.99 to the full model), which keeps the service under the 512 MB limit.

## Evaluation

Measured, not assumed: see [backend/evals/README.md](backend/evals/README.md).

- **Search:** 294 benchmark requests; hybrid BM25 + bge retrieval re-ranked by a MiniLM cross-encoder finds the right scheme in the top 10 for 85% (vs 80% hybrid, 75% either alone), first place 57%.
- **Eligibility:** on 88 test applicants written from scheme text by a second model, verdicts are 84% accurate when decided, and false "eligible" verdicts dropped from 68% to 30% after the fixes the benchmark exposed.

## Layout

| Path | What |
|---|---|
| `backend/pipeline/` | CSV → normalised, enriched scheme records |
| `backend/compiler/` | eligibility prose → validated rule trees (LLM, offline) |
| `backend/rules/` | attribute vocabulary, validator, three-valued evaluator |
| `backend/rag/` | hybrid retrieval and the chat orchestrator |
| `backend/server.py` | API and privacy boundary |
| `web/` | the app (React, Vite, Tailwind), deployed on Cloudflare Pages; `functions/` proxies `/api` and `/extractor` to the API |
| `backend/static/` | on-device document extractor and the original single-page privacy demo (`/app/`) |
| `sev-ai-frontend/`, `backend/main.py`, `backend/app/` | first hackathon prototype (React), kept for reference |

[backend/ARCHITECTURE.md](backend/ARCHITECTURE.md) has the full design.

Built by the Semmolzhi Coders team.
