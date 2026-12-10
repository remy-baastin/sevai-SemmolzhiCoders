"""Index build, persistence, and hybrid search with RRF fusion.

Layout on disk (data/index/, gitignored -- regenerable in minutes):
    meta.json            model name, dims, counts, build date
    scheme_meta.jsonl    id, name, state, level, categories, doc text
    scheme_vecs.npy      float32 [n_schemes, 384], L2-normalised
    passage_meta.jsonl   scheme_id, field, seq, text
    passage_vecs.npy     float32 [n_passages, 384], L2-normalised

Dense search is exact cosine (a dot product against every row): at this scale
that is single-digit milliseconds and strictly more accurate than ANN.

Fusion is reciprocal-rank: score(d) = sum over rankers of 1/(60 + rank_d).
Rank-based, so BM25 and cosine scores never need to be made commensurable,
and a document must do well in at least one ranker to surface.
"""

import json
from datetime import date

import numpy as np

from pipeline import config as pconfig
from pipeline import io as pio

from . import segment
from .bm25 import BM25

INDEX_DIR = pconfig.DATA_DIR / "index"
RRF_K = 60


def build():
    from . import embedder  # deferred: torch import is slow

    records = list(pio.read_jsonl(pconfig.STAGE_OUTPUTS[3]))

    schemes, passages = [], []
    for r in records:
        d = r["derived"]
        schemes.append({
            "id": r["id"],
            "name": r["normalized"]["scheme_name"],
            "state": d["state"]["value"],
            "level": d["level"]["value"],
            "categories": d["categories"]["value"],
            "text": segment.scheme_doc(r),
        })
        passages.extend(segment.passages(r))

    print(f"embedding {len(schemes)} scheme docs + {len(passages)} passages "
          f"({embedder.MODEL_NAME})")
    scheme_vecs = embedder.encode_documents([s["text"] for s in schemes])
    passage_vecs = embedder.encode_documents([p["text"] for p in passages])

    INDEX_DIR.mkdir(parents=True, exist_ok=True)
    np.save(INDEX_DIR / "scheme_vecs.npy", scheme_vecs.astype(np.float32))
    np.save(INDEX_DIR / "passage_vecs.npy", passage_vecs.astype(np.float32))
    pio.write_jsonl(INDEX_DIR / "scheme_meta.jsonl", schemes)
    pio.write_jsonl(INDEX_DIR / "passage_meta.jsonl", passages)
    (INDEX_DIR / "meta.json").write_text(json.dumps({
        "model": embedder.MODEL_NAME,
        "dims": int(scheme_vecs.shape[1]),
        "schemes": len(schemes),
        "passages": len(passages),
        "built": date.today().isoformat(),
    }, indent=2), encoding="utf-8")
    print(f"index -> {INDEX_DIR}")


def rrf(*rankings, k=RRF_K):
    """Fuse rankings (lists of doc indices, best first) into fused order."""
    scores = {}
    for ranking in rankings:
        for rank, doc in enumerate(ranking):
            scores[doc] = scores.get(doc, 0.0) + 1.0 / (k + rank + 1)
    return sorted(scores, key=lambda d: -scores[d]), scores


class Index:
    def __init__(self):
        self.meta = json.loads((INDEX_DIR / "meta.json").read_text(encoding="utf-8"))
        self.schemes = list(pio.read_jsonl(INDEX_DIR / "scheme_meta.jsonl"))
        self.scheme_vecs = np.load(INDEX_DIR / "scheme_vecs.npy")
        self.scheme_bm25 = BM25([s["text"] for s in self.schemes])
        # Passages are only needed to answer questions about one scheme, so
        # they load on first use, and their vectors are memory-mapped rather
        # than read into RAM (keeps the API inside a 512 MB instance).
        self._passages = None
        self._passage_vecs = None
        self._by_scheme = None

    @property
    def passages(self):
        self._load_passages()
        return self._passages

    @property
    def passage_vecs(self):
        self._load_passages()
        return self._passage_vecs

    def _load_passages(self):
        if self._passages is None:
            self._passages = list(pio.read_jsonl(INDEX_DIR / "passage_meta.jsonl"))
            self._passage_vecs = np.load(INDEX_DIR / "passage_vecs.npy", mmap_mode="r")
            self._by_scheme = {}
            for i, p in enumerate(self._passages):
                self._by_scheme.setdefault(p["scheme_id"], []).append(i)

    # -- mode B: find schemes ------------------------------------------------

    def search_schemes(self, query: str, state=None, k=10):
        """Hybrid scheme search. `state` keeps that state + Central + unknown:
        a Tamil Nadu user must never be shown a Gujarat-only scheme, but
        hiding Central or unresolved-state schemes would be a false negative.
        """
        from . import embedder

        if state:
            allowed = [s["state"] in (state, None) or s["level"] == "Central"
                       for s in self.schemes]
        else:
            allowed = [True] * len(self.schemes)

        qvec = embedder.encode_query(query)
        dense = self.scheme_vecs @ qvec
        dense_rank = [i for i in np.argsort(-dense) if allowed[i]][: k * 4]
        lex_rank = [i for i, _ in self.scheme_bm25.top(query, k * 4, mask=allowed)]

        fused, scores = rrf(dense_rank, lex_rank)
        return [
            {**self.schemes[i], "score": round(scores[i], 4)}
            for i in fused[:k]
        ]

    # -- mode C: answer about one scheme ------------------------------------

    def search_passages(self, query: str, scheme_id: str, k=4):
        from . import embedder

        self._load_passages()
        rows = self._by_scheme.get(scheme_id, [])
        if not rows:
            return []
        qvec = embedder.encode_query(query)
        sub = np.asarray(self.passage_vecs[rows]) @ qvec
        dense_rank = [rows[i] for i in np.argsort(-sub)]
        # lexical ranking over this scheme's few passages only
        local = BM25([self._passages[i]["text"] for i in rows])
        lex_rank = [rows[j] for j, _ in local.top(query, len(rows))]

        fused, scores = rrf(dense_rank, lex_rank)
        return [
            {**self.passages[i], "score": round(scores[i], 4)}
            for i in fused[:k]
        ]
