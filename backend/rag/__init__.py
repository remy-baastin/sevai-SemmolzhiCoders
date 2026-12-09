"""Retrieval layer: hybrid BM25 + dense search over schemes and passages.

Three modes, three different retrieval problems:
  A discovery      -- no retrieval at all; the rule engine owns it
  B need-matching  -- scheme-level index, intersected with the eligible set
  C scheme Q&A     -- passage-level index, hard-filtered to one scheme

In-process by design (exact cosine over numpy + Okapi BM25, fused with RRF):
at 3.4k schemes exact search beats any ANN index, and the Retriever interface
is the seam where Postgres+pgvector slots in later without touching callers.
"""
