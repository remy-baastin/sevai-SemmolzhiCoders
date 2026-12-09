# Sev-ai — architecture

Government-scheme discovery for Indian citizens. A user says what they need, or
uploads a document, and gets back the schemes they can actually get — with the
reason for every verdict.

Two commitments shape every decision below:

1. **Eligibility is decided by rules, not by a language model.** LLMs
   hallucinate; a citizen wrongly told they qualify wastes a trip to a
   government office, and one wrongly told they don't loses money they were
   entitled to. So the model never decides — it *compiles* prose into rules
   offline, and *narrates* results online.
2. **Documents never reach the server.** Extraction runs in the user's browser;
   only derived, non-identifying attributes cross the network.

---

## 1. Running it

From VS Code's terminal (PowerShell), in `backend/`:

```powershell
# one-time setup
python -m venv venv
.\venv\Scripts\Activate.ps1          # if blocked: Set-ExecutionPolicy -Scope Process RemoteSigned
pip install -r requirements.txt

# API key for the offline rule compiler (not needed to browse the app)
"GROQ_API_KEY=gsk_your_key_here" | Out-File -Encoding utf8 .env
```

```powershell
# 1. build scheme data (stdlib only, ~10s, no API key, no network)
python -m pipeline run

# 2. build the retrieval index (~20 min first run: downloads the embedding model)
python -m rag build

# 3. run the app
python -m uvicorn server:app --port 8000 --reload
```

Then open:

| URL | What it is |
|---|---|
| <http://localhost:8000/app/> | **the demo** — upload + chat + the device/server memory split |
| <http://localhost:8000/docs> | Swagger UI: every endpoint, and what the server stores |
| <http://localhost:8000/extractor/> | document extraction on its own |

Other commands:

```powershell
python -m pytest tests/ -q                    # 68 tests, no network needed
python -m pipeline stats                      # scheme data coverage
python -m compiler run --limit 10 --rps 0.5   # compile 10 schemes' rules (uses API)
python -m compiler stats                      # how many schemes have rules
python -m rag search "crop subsidy" --state "Tamil Nadu"
python -m rag ask ira-wrflsncs "what documents do I need"
```

`compiler run` is resumable: it checkpoints after every scheme, so Ctrl-C and
rerun continues where it stopped.

---

## 2. Modules

Data flows left to right. Each module is independently runnable, and the two
offline stages produce files that the online stages only read.

```
                        OFFLINE (batch, run rarely)
  updated_data.csv ──► PIPELINE ──► COMPILER ──► 04_rules.jsonl
   (3,397 schemes)     normalise    prose ──► rule trees
                       + enrich          ▲
                            │            │  data/manual/*.json
                            ▼            │  (human adjudications)
                       03_enriched.jsonl ┘
                            │
                            ▼
                          INDEX  ──► data/index/  (vectors + metadata)

                        ONLINE (per request)
  user message ──► CHAT ──┬─► RETRIEVAL ──► candidate schemes
                          └─► RULES ENGINE ──► verdict + why + what's missing
                                   │
  document ──► EXTRACTOR (browser) ─┘  attributes only
```

| Module | What it does | Files |
|---|---|---|
| **Pipeline** | CSV → clean, enriched scheme records. Deterministic, stdlib-only, byte-reproducible. | `pipeline/` — `stages/s01_parse.py`, `s02_normalize.py`, `s03_enrich.py`, `vocab/states.py`, `vocab/categories.py`, `extract/money.py`, `provenance.py`, `io.py`, `report.py`, `config.py` |
| **Rules** | The eligibility language: attribute vocabulary, validator, three-valued evaluator. No I/O, no model, no network. | `rules/` — `attributes.py`, `validate.py`, `engine.py`, `tristate.py`, `render.py` |
| **Compiler** | Turns eligibility prose into rule trees using an LLM, then proves the output against the source text before accepting it. | `compiler/` — `pipeline.py`, `prompts.py`, `grounding.py`, `coverage.py`, `client.py` |
| **Retrieval (RAG)** | Finds schemes by need, and passages within a scheme for Q&A. | `rag/` — `index.py`, `segment.py`, `bm25.py`, `embedder.py` |
| **Chat** | Routes intent, extracts declared attributes, merges rules + retrieval, decides what to ask next. | `rag/chat.py` |
| **API** | HTTP surface and the privacy boundary. | `server.py` |
| **Extractor (browser)** | OCR + on-device model + masking. Runs on the user's machine. | `static/extractor/` — `slm.js`, `validators.js`, `minimize.js`, `app.js` |
| **UI** | Single-page demo showing device memory vs server memory. | `static/app/index.html` |
| **Tests** | 68 tests across all of the above. | `tests/` |

Data artefacts:

| Path | Contents |
|---|---|
| `updated_data.csv` | **immutable source**, 3,397 schemes from myScheme. Never modified. |
| `data/derived/03_enriched.jsonl` | normalised text + derived fields, every field span-grounded |
| `data/derived/04_rules.jsonl` | compiled rule trees, keyed by scheme + source hash |
| `data/manual/state_overrides.json` | human decisions; only entries marked `confirmed: true` apply |
| `data/index/` | embeddings + metadata (gitignored; rebuild with `rag build`) |
| `data/data_processing.md` | coverage report, **generated by the pipeline** — never hand-edited |

Legacy code from the first prototype (`main.py`, `app/`, `ingest.py`, `seed.py`,
`cli_chat.py`, `test_*.py` at the top level) is superseded by the modules above
and is kept only until the frontend migrates off it.

---

## 3. Design

### 3.1 The model compiles; it never decides

Eligibility text ("annual income should not exceed ₹2,50,000") is prose, but
eligibility itself is a *constraint satisfaction problem*. Cosine similarity
cannot evaluate a constraint, and an LLM asked to do it will produce a fluent,
plausible, occasionally wrong answer with no way to tell which.

So the LLM runs **offline, once per scheme**, translating prose into a rule
tree. That turns hallucination from a per-request lottery into a one-time,
auditable, fixable data-quality problem. At request time the rule engine is a
pure function: same profile, same rules, same verdict, every time — with a
trace explaining it.

### 3.2 Verification, not trust

The compiler's output is never taken at face value. Four independent checks,
cheapest first, each catching what the previous cannot:

1. **Structural validation** (`rules/validate.py`) — closed attribute
   vocabulary, type-correct operators, in-range values. An invented attribute
   or a `lte` on a categorical is rejected outright.
2. **Quote grounding** (`compiler/grounding.py`) — every atom must carry a
   *verbatim quote* from the scheme text. We locate it ourselves (models are
   not trusted with character offsets); a quote that isn't in the source means
   the atom was fabricated. Numeric thresholds must additionally reconcile
   against the deterministic money/number extractors.
3. **Coverage enforcement** (`compiler/coverage.py`) — entailment audits the
   atoms that exist but cannot notice a condition silently *dropped*. So every
   requirement-bearing sentence must intersect some atom's span; uncovered ones
   are auto-parked as `unsupported`.
4. **Round-trip entailment** (`compiler/prompts.py`) — the tree is rendered back
   to English and audited against the source by a *differently framed* prompt
   ("find conditions NOT supported"). This catches rules that are plausible but
   unsupported — the failure mode the other three miss.

Anything that fails all retries is stored as `failed` with its reasons. **No
guess is ever stored as data.**

### 3.3 Failing safe

An eligibility clause the vocabulary cannot express (e.g. "priority to
families of deceased fishermen") becomes an `unsupported` atom that always
evaluates UNKNOWN. It can hold a verdict at "needs info" but can never assert
eligible or ineligible. A scheme is therefore never silently widened or
silently hidden — for a benefits product, a false negative (a citizen never
learns a scheme exists) is worse than a false positive (they check and find
they don't qualify).

### 3.4 Privacy by construction

The masking boundary is not a model's judgement — it is a whitelist:

- **Never leaves the device:** the image, the OCR text, name, date of birth,
  document numbers, address.
- **Crosses the wire:** derived attributes only (`age` not DOB, `state` not
  address), plus which *type* of document evidenced each.
- **Server-side:** `server.py` rejects any identifier-shaped key and anything
  outside the attribute vocabulary, so even a buggy client cannot land PII.

A model can forget to mask something; a whitelist cannot.

A side effect worth noting: the heaviest computation in the product (document
understanding) runs on the user's hardware, so it costs the server nothing and
scales for free with users.

### 3.5 Declaration is enough

Verification is out of scope. A user saying "I am a 12th graduate" produces the
same attribute as a marksheet upload — documents exist for *convenience*, so a
user unaware of a scheme can discover it without knowing what to type. Both
paths write to the same memory, tagged with how it was obtained.

### 3.6 Where the LLM still earns its place

Compiling rules (offline), reading noisy OCR text (on-device), routing intent
and extracting declared attributes (one call per turn), and writing the final
reply — always grounded in retrieved passages and pre-computed verdicts, and
explicitly forbidden from second-guessing the rule engine. If it fails
entirely, structured results still return: the system degrades from
conversational to structured, never from working to down.

---

## 4. Algorithms

### 4.1 Three-valued (Kleene K₃) logic — `rules/tristate.py`

Verdicts are TRUE / FALSE / **UNKNOWN**, where UNKNOWN means "we have no data
for this attribute yet".

```
AND: any FALSE → FALSE, else any UNKNOWN → UNKNOWN, else TRUE
OR : any TRUE  → TRUE,  else any UNKNOWN → UNKNOWN, else FALSE
NOT UNKNOWN    → UNKNOWN
```

This is what makes "close match — upload one more document" correct rather
than a heuristic. Two consequences that a boolean system gets wrong:

- **Absorption:** under `resident of Jharkhand OR schooled there`, a Jharkhand
  resident is eligible *even though* their schooling is unknown. Counting
  unknown atoms would wrongly demand more documents.
- **`NOT UNKNOWN = UNKNOWN`:** an unverified exclusion ("must not be a
  government employee") correctly holds the verdict at "needs info" instead of
  waving the user through.

`Tri.__bool__` raises deliberately, so `if verdict:` cannot silently treat
UNKNOWN as false.

### 4.2 Rule trees and residual simplification — `rules/engine.py`

Rules are boolean trees over atoms: `all` / `any` / `not` / `at_least k of n`,
with operators `eq, ne, in, not_in, lte, gte, between, contains, exists`. A
flat predicate list was rejected because real schemes need disjunction; a full
logic DSL was rejected because power we cannot review is risk, not capability.

Evaluation returns three things:

- **verdict** — from the root truth value;
- **trace** — the tree annotated with each node's value, so explanations are
  read off the structure rather than generated;
- **residual** — the tree *simplified under everything known*, containing only
  still-unknown atoms.

`unlock_sets()` expands the residual into disjunctive normal form to get the
**minimal** attribute sets that would flip the verdict to eligible, dropping
supersets: if income alone qualifies you, we never also ask for a BPL card.
`unsupported` atoms are excluded from unlock sets — no upload resolves them, so
advertising them would be dishonest.

Ordered enums (`education_level`) compare by rank, so "passed class 10" is
`>= class_10th` rather than an equality test.

### 4.3 Predicate indexing with bitsets (design, for scale)

Eligibility matching is the pub/sub *predicate matching* problem. Rather than
evaluating every tree, exclusion bitsets per attribute value are OR-ed and
complemented to get candidates in `O(attributes · log n)`.

Measured: Python's arbitrary-precision `int` as a bitset runs **3.2 µs** for
13,000 schemes × 10 attributes — **4.2× faster than numpy**, because numpy's
per-call overhead dominates at this size while CPython's `int` bitwise ops are
already a tight C loop with no allocation. Naive full-tree evaluation over all
3,397 schemes measures 15.9 ms, so the index is a headroom decision, not a
current need.

### 4.4 Verhoeff checksum — `static/extractor/validators.js`

Aadhaar's own check digit algorithm (dihedral group D₅, with permutation and
multiplication tables). It lets the browser *verify* rather than guess: a
misread digit fails the checksum and is reported as a likely OCR error instead
of being trusted. Similar validator-grade checks exist for dates, pincodes
(prefix → state) and the state gazetteer.

### 4.5 Indian numeral parsing — `pipeline/extract/money.py`

`1,00,000` is one lakh, not one hundred: Indian digit grouping puts the first
separator after three digits and every two thereafter. Stripping separators
sidesteps the ambiguity entirely (both `1,00,000` and `100,000` yield 100000),
then multiplier words (`lakh`, `crore`, `Cr.`) are applied.

Guarded by regression tests for real bugs found in this corpus: a currency
marker matching the tail of a word ("farme**rs**. 2" → ₹2), a missing `Cr.`
abbreviation silently recording ₹2 instead of ₹2,00,00,000, and sentence commas
absorbed into numerals.

### 4.6 State recovery cascade — `pipeline/stages/s03_enrich.py`

The source CSV has **no state column** — for 2,856 state-level schemes the
jurisdiction appears only in prose, and state is the most selective eligibility
filter in the system. A deterministic cascade recovers it:

1. the highest-priority field naming exactly one state (scheme name outranks
   application instructions, which often carry a ministry's postal address);
2. exactly one distinct state named anywhere;
3. a clear plurality, at reduced confidence;
4. otherwise unresolved, with candidates recorded.

"New Delhi", "Government of India" and similar decoys are masked with
equal-length filler first, so character offsets stay valid.

**Result: 2,855 / 2,856 = 99.96%.** The gazetteer resolved 2,813; the remaining
42 were adjudicated against myscheme.gov.in. One is deliberately left
unresolved rather than guessed.

### 4.7 Hybrid retrieval with reciprocal-rank fusion — `rag/index.py`

Dense (bge-small-en-v1.5, 384-dim, exact cosine) and lexical (Okapi BM25,
implemented in `rag/bm25.py`) run in parallel and are fused by

```
score(d) = Σ_rankers 1 / (60 + rank_d)
```

Rank-based fusion needs no score normalisation and no tuned weights. Both are
needed here: scheme names, acronyms (PMKISAN, NSMNY) and transliterations
(Chhatravritti) are exact-match territory where dense embeddings are weakest.

Exact search is used deliberately over ANN — at 3,397 schemes and 22,107
passages it is single-digit milliseconds *and* strictly more accurate.

### 4.8 Two-granularity indexing — `rag/segment.py`

Two indexes, because finding a scheme and answering about one are different
problems:

- **scheme-level** — one vector per scheme (name + tags + categories + state +
  condensed details) for "which scheme matches my need";
- **passage-level** — field-scoped windows (~160 words, sentence boundaries,
  one sentence of overlap), filtered to a single `scheme_id`, so "what
  documents do I need?" retrieves that scheme's documents passage.

This also fixes a real defect in the prototype: the previous embedding model
truncated at 256 tokens while whole schemes were concatenated into one string,
so for most schemes the eligibility and documents text was **never embedded at
all**.

### 4.9 Greedy set-cover for follow-up questions — `rag/chat.py`

After matching, the missing attributes of every "needs info" scheme are counted
and the top-k asked, ranked by how many schemes each answer unblocks. The
questions therefore come from the rule engine — from what would actually change
a verdict — not from what sounds plausible to a model.

### 4.10 Content-addressed incremental compilation — `compiler/pipeline.py`

Each scheme's source text is hashed; compilation is keyed by
`(scheme_id, source_hash)`. A data refresh recompiles only what changed, and an
interrupted run resumes for free. This is what makes the corpus affordable to
recompile as prompts improve.

---

## 5. Status

| | |
|---|---|
| Schemes ingested | 3,397 |
| State coverage | 99.96% (1 deliberately unresolved) |
| Provenance spans validated | 12,717 / 12,717 |
| Rule trees compiled | 70 of 3,397 — the bulk run is API-quota-bound, resumable |
| Retrieval index | 3,397 scheme vectors, 22,107 passage vectors |
| Tests | 68 passing |

Known gaps, deliberately not hidden:

- Most schemes still show **`unverified`** until the compile run finishes. Such
  schemes are shown for discovery but carry no eligibility claim.
- The source CSV lacks myScheme's **Exclusions** and **FAQ** sections; without
  exclusions the engine cannot express "farmers, *but not* income-tax payers".
  Acquiring them is the highest-value data work remaining.
- Some schemes target institutions rather than citizens; a `beneficiary_type`
  attribute would exclude them from citizen discovery.
- Storage is JSONL + in-process index. Postgres + pgvector is the production
  target, behind the existing interfaces.
