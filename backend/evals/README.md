# Evaluation

Two benchmarks, both reproducible from this folder.

## 1. Finding the right scheme (retrieval)

`python -m evals.build_retrieval_set` samples 300 schemes, stratified by category, and has an LLM (`openai/gpt-oss-20b`) write one realistic first-person request per scheme from its benefits and eligibility, without naming it. 6 were rejected for leaking the scheme name, leaving **294 queries**. The gold answer is the scheme the query was written from.

`python -m evals.retrieval` scores every system on the same index (3,397 schemes). The person's state is either known (search limited to that state plus central schemes) or unknown.

| System (state known) | R@1 | R@5 | R@10 | MRR@10 | ms/query* |
|---|---:|---:|---:|---:|---:|
| BM25 | 0.469 | 0.684 | 0.748 | 0.563 | 14 |
| Dense (bge-small, int8 ONNX) | 0.446 | 0.687 | 0.752 | 0.546 | 14 |
| Hybrid (BM25 + dense, RRF) | 0.517 | 0.741 | 0.796 | 0.613 | 23 |
| Hybrid + hand-written re-ranking (query cleaning, category boosts) | 0.415 | 0.653 | 0.769 | 0.520 | 16 |
| Hybrid top-40 + bge-reranker-base | 0.527 | 0.748 | 0.864 | 0.627 | 6,665 |
| Hybrid top-40 + MiniLM-L6 cross-encoder | **0.565** | **0.806** | **0.867** | **0.668** | 971 |
| **Hybrid top-20 + MiniLM-L6 cross-encoder (served)** | **0.565** | 0.803 | 0.847 | 0.664 | 526 |

| System (state unknown) | R@1 | R@5 | R@10 | MRR@10 |
|---|---:|---:|---:|---:|
| Hybrid | 0.466 | 0.724 | 0.765 | 0.572 |
| Hybrid + hand-written re-ranking | 0.255 | 0.497 | 0.612 | 0.354 |
| Hybrid top-20 + MiniLM-L6 (served) | 0.551 | 0.782 | 0.816 | 0.647 |

\* single CPU thread on a laptop; the free hosting instance is slower.

Takeaways: fusing lexical and dense search beats either alone; a small cross-encoder adds about +5 points R@1 and +5 to +7 points R@10 for half a second; the hand-written heuristics that fixed one visible example ("small farmer in Maharashtra") made the average worse, so they were removed. Reranking 20 instead of 40 candidates halves latency for -2 points R@10.

Caveat: queries are synthetic. They are written from the same scheme text that is indexed, which favours lexical overlap; real user queries are usually vaguer.

## 2. Getting eligibility right (verdicts)

`python -m evals.build_verdict_set`: for each scheme with compiled rules, a different model than the compiler (`qwen/qwen3.8-27b`) reads the plain-text eligibility, never the compiled rules, and writes two applicants as structured attributes: one who meets every stated condition and one who fails exactly one. `python -m evals.verdicts` runs the rule engine on both.

44 testable schemes, 88 applicants:

| | Before fixes | After fixes |
|---|---:|---:|
| Accuracy when the engine decides | 0.648 | **0.841** |
| False "eligible" (says yes, should be no) | 0.682 | **0.295** |
| False "not eligible" (says no, should be yes) | 0.023 | 0.023 |

What the benchmark exposed and what changed:
- A state scheme was not limited to its state unless the compiled rules repeated it; the scheme's state is now always enforced. This was most of the improvement.
- Clauses the vocabulary cannot express are parked as "verify manually". They used to block every "eligible" verdict; when all checkable conditions pass, the verdict is now `likely_eligible` with the parked clauses listed. It still counts as a "yes" in this benchmark.
- The remaining false "eligible" cases are mostly conditions the compiler parked although the vocabulary can express them (land ownership, family income ceilings). The compiler prompt now covers those; they take effect on recompilation.

Coverage: only 52 of 3,397 schemes have compiled rules so far (free API quota), so most results in the app are "check manually". Compiling the rest is the main open item.
