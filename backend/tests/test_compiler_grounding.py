"""Grounding is the compiler's containment wall -- it gets its own tests."""

import pytest

from compiler.grounding import GroundingFailure, ground_tree
from rules.render import render_atom

NORM = {
    "eligibility": "The applicant must be a resident of Jharkhand state. The "
                   "annual income of the applicant should not exceed Rs. 2,50,000/-. "
                   "The applicant should be aged between 18 and 40 years.",
    "details": "This scholarship supports students from poor families.",
    "documents": "", "benefits": "",
}


def atom(**kw):
    return dict(kw)


class TestQuoteLocation:
    def test_verbatim_quote_gets_span_and_field(self):
        tree = atom(attr="state", op="eq", value="Jharkhand",
                    quote="resident of Jharkhand state")
        ground_tree(tree, NORM)
        assert tree["source_field"] == "eligibility"
        start, end = tree["span"]
        assert NORM["eligibility"][start:end] == "resident of Jharkhand state"

    def test_whitespace_differences_tolerated(self):
        tree = atom(attr="state", op="eq", value="Jharkhand",
                    quote="resident  of\nJharkhand state")
        ground_tree(tree, NORM)  # must not raise

    def test_fabricated_quote_rejected(self):
        tree = atom(attr="gender", op="eq", value="female",
                    quote="the applicant must be a woman")
        with pytest.raises(GroundingFailure, match="quote_not_found"):
            ground_tree(tree, NORM)

    def test_missing_quote_rejected(self):
        with pytest.raises(GroundingFailure, match="missing_quote"):
            ground_tree(atom(attr="state", op="eq", value="Jharkhand"), NORM)

    def test_quote_may_come_from_details(self):
        tree = atom(attr="is_student", op="eq", value=True,
                    quote="supports students from poor families")
        ground_tree(tree, NORM)
        assert tree["source_field"] == "details"


class TestThresholdReconciliation:
    def test_income_matching_lakh_notation(self):
        tree = atom(attr="annual_income", op="lte", value=250000,
                    quote="annual income of the applicant should not exceed Rs. 2,50,000/-")
        ground_tree(tree, NORM)  # 2,50,000 -> 250000 via the money extractor

    def test_hallucinated_threshold_rejected(self):
        # Quote is real but the model inverted/invented the number.
        tree = atom(attr="annual_income", op="lte", value=100000,
                    quote="annual income of the applicant should not exceed Rs. 2,50,000/-")
        with pytest.raises(GroundingFailure, match="threshold_unsourced"):
            ground_tree(tree, NORM)

    def test_age_between_checks_both_bounds(self):
        good = atom(attr="age", op="between", value=[18, 40],
                    quote="aged between 18 and 40 years")
        ground_tree(good, NORM)
        bad = atom(attr="age", op="between", value=[18, 45],
                   quote="aged between 18 and 40 years")
        with pytest.raises(GroundingFailure, match="threshold_unsourced"):
            ground_tree(bad, NORM)

    def test_unsupported_atom_quotes_the_source_too(self):
        ok = {"unsupported": "resident of Jharkhand state"}
        ground_tree(ok, NORM)
        with pytest.raises(GroundingFailure, match="quote_not_found"):
            ground_tree({"unsupported": "must own a fishing boat"}, NORM)


class TestRenderAtom:
    def test_readable_conditions_for_entailment(self):
        assert render_atom({"attr": "annual_income", "op": "lte", "value": 250000}) \
            == "the applicant's annual income is at most 250000"
        assert render_atom({"attr": "gender", "op": "eq", "value": "female"}) \
            == "the applicant's gender is female"
        assert render_atom({"attr": "age", "op": "between", "value": [18, 40]}) \
            == "the applicant's age is between 18 and 40"


class TestCoverage:
    def test_dropped_requirement_sentence_is_auto_parked(self):
        from compiler.coverage import enforce_coverage
        elig = ("The couple should be residing in Karnataka. The combined annual "
                "income of the couple must be less than ₹2,00,000/-.")
        # Compiler only produced the residency atom; income sentence dropped.
        tree = {"attr": "state", "op": "eq", "value": "Karnataka",
                "quote": "residing in Karnataka",
                "source_field": "eligibility",
                "span": [elig.find("The couple"), elig.find(".") + 1]}
        added = enforce_coverage(tree, elig)
        assert added == 1
        assert "all" in tree  # root was wrapped in a conjunction
        parked = [n for n in tree["all"] if "unsupported" in n]
        assert "combined annual income" in parked[0]["unsupported"]

    def test_fully_covered_tree_is_untouched(self):
        from compiler.coverage import enforce_coverage
        elig = "The applicant must be a native of Chhattisgarh."
        tree = {"attr": "state", "op": "eq", "value": "Chhattisgarh",
                "quote": "native of Chhattisgarh",
                "source_field": "eligibility", "span": [0, len(elig)]}
        assert enforce_coverage(tree, elig) == 0
        assert "all" not in tree
