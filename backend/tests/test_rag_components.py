"""Deterministic retrieval components: segmentation, BM25, RRF fusion."""

from rag.bm25 import BM25, tokenize
from rag.index import rrf
from rag.segment import _windows, passages, scheme_doc

RECORD = {
    "id": "test-scheme",
    "normalized": {
        "scheme_name": "Test Fishermen Relief",
        "details": "Financial help for fishermen families. " * 30,  # long field
        "benefits": "₹1,00,000 in two installments.",
        "eligibility": "The applicant should be a fisherman in Puducherry.",
        "application": "",
        "documents": "Aadhaar card. Ration card.",
    },
    "derived": {
        "tags": {"value": ["Fisherman", "Relief"]},
        "categories": {"value": ["Social welfare & Empowerment"]},
        "state": {"value": "Puducherry"},
        "level": {"value": "State"},
    },
}


class TestSegmentation:
    def test_scheme_doc_carries_identity_and_state(self):
        doc = scheme_doc(RECORD)
        assert "Test Fishermen Relief" in doc
        assert "Puducherry state scheme" in doc
        assert "Fisherman" in doc

    def test_long_fields_split_with_overlap(self):
        text = ". ".join(f"Sentence number {i} about the scheme rules" for i in range(80))
        windows = list(_windows(text))
        assert len(windows) > 1
        # overlap: each window's first sentence appeared in the previous one
        for prev, cur in zip(windows, windows[1:]):
            first = cur.split(". ")[0].rstrip(".")
            assert first.split()[-1] in prev

    def test_empty_fields_produce_no_passages(self):
        fields = {p["field"] for p in passages(RECORD)}
        assert "application" not in fields
        assert {"details", "benefits", "eligibility", "documents"} <= fields

    def test_passages_carry_scheme_id(self):
        assert all(p["scheme_id"] == "test-scheme" for p in passages(RECORD))


class TestBM25:
    CORPUS = [
        "PM Kisan Samman Nidhi income support for farmers",
        "Scholarship for students from minority communities",
        "Relief assistance for families of missing fishermen",
    ]

    def test_exact_acronym_wins(self):
        idx = BM25(self.CORPUS)
        top = idx.top("PM Kisan", k=1)
        assert top[0][0] == 0

    def test_mask_excludes_documents(self):
        idx = BM25(self.CORPUS)
        hits = idx.top("fishermen relief", k=3, mask=[True, True, False])
        assert all(i != 2 for i, _ in hits)

    def test_unknown_terms_score_zero(self):
        idx = BM25(self.CORPUS)
        assert idx.top("cryptocurrency", k=3) == []

    def test_tokenizer_keeps_numbers(self):
        assert tokenize("Class 12th, ₹2,00,000") == ["class", "12th", "2", "00", "000"]


class TestRRF:
    def test_agreement_beats_single_ranker_top(self):
        # doc 5 is ranked 2nd by both rankers; docs 1 and 9 are each a
        # single ranker's #1. Agreement should win.
        fused, _ = rrf([1, 5, 3], [9, 5, 4])
        assert fused[0] == 5

    def test_disjoint_rankings_interleave_by_rank(self):
        fused, scores = rrf([1, 2], [3, 4])
        assert scores[1] == scores[3]  # same rank, same contribution
        assert set(fused[:2]) == {1, 3}
