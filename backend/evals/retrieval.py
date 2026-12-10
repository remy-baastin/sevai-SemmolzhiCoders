"""Score scheme retrieval on the benchmark built by evals.build_retrieval_set.

Systems compared (same index, same queries):
  bm25           lexical only
  dense          bge-small embeddings only (int8 ONNX, as served)
  hybrid         BM25 + dense fused with reciprocal-rank fusion (rag.index)
  hybrid+rerank  hybrid on a cleaned query, re-ranked by category fit and
                 group-restriction penalties (rag.chat.topical_search, as served)
  hybrid+ce-*    top-40 hybrid candidates re-scored by a cross-encoder
                 (MiniLM-L6 or bge-reranker-base, int8 ONNX; rag.reranker)

Two settings: the person's state known (search limited to that state +
central schemes, as in the app once a state is declared) and unknown.

Metrics per system: Recall@1/5/10, MRR@10, nDCG@10 (one relevant scheme per
query), mean latency.

    python -m evals.retrieval            # writes evals/results/retrieval.{json,md}
"""
import json
import math
import time
from collections import defaultdict
from pathlib import Path

import numpy as np

from pipeline import io as pio
from rag import embedder
from rag.chat import topical_search
from rag.index import Index, rrf

HERE = Path(__file__).parent
QUERIES = HERE / "data" / "retrieval_queries.jsonl"
OUT = HERE / "results"
K = 10


def allowed_mask(index, state):
    if not state:
        return [True] * len(index.schemes)
    return [s["state"] in (state, None) or s["level"] == "Central" for s in index.schemes]


def run_bm25(index, q, state):
    return [index.schemes[i]["id"] for i, _ in index.scheme_bm25.top(q, K, mask=allowed_mask(index, state))]


def run_dense(index, q, state):
    mask = allowed_mask(index, state)
    scores = index.scheme_vecs @ embedder.encode_query(q)
    return [index.schemes[i]["id"] for i in np.argsort(-scores) if mask[i]][:K]


def run_hybrid(index, q, state):
    return [h["id"] for h in index.search_schemes(q, state=state, k=K)]


def run_rerank(index, q, state):
    profile = {"state": state} if state else {}
    return [h["id"] for h in topical_search(index, q, profile, state=state, k=K)]


def _ce(model):
    def run(index, q, state):
        from rag import reranker
        cands = index.search_schemes(q, state=state, k=40)
        return [h["id"] for h in reranker.rerank(q, cands, name=model, k=K)]
    return run


SYSTEMS = {"bm25": run_bm25, "dense": run_dense, "hybrid": run_hybrid, "hybrid+rerank": run_rerank,
           "hybrid+ce-minilm": _ce("minilm"), "hybrid+ce-bge": _ce("bge")}


def score(ranked, gold):
    rank = ranked.index(gold) + 1 if gold in ranked else None
    return {
        "r1": float(rank == 1), "r5": float(bool(rank and rank <= 5)), "r10": float(bool(rank)),
        "mrr": 1 / rank if rank else 0.0,
        "ndcg": 1 / math.log2(rank + 1) if rank else 0.0,
    }


def evaluate(index, queries):
    results = {}
    per_query = []
    for setting in ("state_known", "state_unknown"):
        for name, fn in SYSTEMS.items():
            agg, t0 = defaultdict(float), time.perf_counter()
            by_cat = defaultdict(lambda: [0, 0])
            for q in queries:
                state = q["state"] if setting == "state_known" else None
                ranked = fn(index, q["query"], state)
                s = score(ranked, q["scheme_id"])
                for k, v in s.items():
                    agg[k] += v
                by_cat[q["category"]][0] += s["r10"]
                by_cat[q["category"]][1] += 1
                if setting == "state_known" and name == "hybrid+rerank":
                    per_query.append({"query": q["query"], "gold": q["scheme_id"],
                                      "gold_name": q["scheme_name"], "rank": ranked.index(q["scheme_id"]) + 1
                                      if q["scheme_id"] in ranked else None, "top3": ranked[:3]})
            n = len(queries)
            results[f"{setting}/{name}"] = {
                **{k: round(v / n, 3) for k, v in agg.items()},
                "ms_per_query": round((time.perf_counter() - t0) * 1000 / n, 1),
                "recall10_by_category": {c: round(a / b, 2) for c, (a, b) in sorted(by_cat.items())},
            }
            print(f"{setting:14} {name:14} R@1 {agg['r1']/n:.3f}  R@5 {agg['r5']/n:.3f}  "
                  f"R@10 {agg['r10']/n:.3f}  MRR {agg['mrr']/n:.3f}  nDCG {agg['ndcg']/n:.3f}")
    return results, per_query


def to_markdown(results, n, generator):
    lines = [
        f"Benchmark: {n} synthetic citizen requests, one per sampled scheme (stratified by category), "
        f"written by `{generator}` from each scheme's benefits/eligibility without naming it. "
        "Gold = that scheme. Catalogue: 3,397 schemes.", "",
    ]
    for setting, title in (("state_known", "State known (filtered to state + central)"),
                           ("state_unknown", "State unknown (all India)")):
        lines += [f"**{title}**", "", "| System | R@1 | R@5 | R@10 | MRR@10 | nDCG@10 | ms/query |",
                  "|---|---:|---:|---:|---:|---:|---:|"]
        for name in SYSTEMS:
            r = results[f"{setting}/{name}"]
            lines.append(f"| {name} | {r['r1']:.3f} | {r['r5']:.3f} | {r['r10']:.3f} | "
                         f"{r['mrr']:.3f} | {r['ndcg']:.3f} | {r['ms_per_query']} |")
        lines.append("")
    return "\n".join(lines)


def main():
    queries = list(pio.read_jsonl(QUERIES))
    index = Index()
    embedder.encode_query("warm up")
    results, per_query = evaluate(index, queries)
    OUT.mkdir(exist_ok=True)
    generator = queries[0].get("generator", "?") if queries else "?"
    (OUT / "retrieval.json").write_text(json.dumps({"n": len(queries), "results": results},
                                                   indent=1), encoding="utf-8")
    pio.write_jsonl(OUT / "retrieval_misses.jsonl", [p for p in per_query if p["rank"] is None])
    (OUT / "retrieval.md").write_text(to_markdown(results, len(queries), generator), encoding="utf-8")
    print(f"\nwrote {OUT / 'retrieval.md'}")


if __name__ == "__main__":
    main()
