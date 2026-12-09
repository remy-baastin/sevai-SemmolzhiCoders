"""Engine tests.

The scenarios mirror real schemes from the corpus (vcy = Valmiki Chhatravritti
Yojana, whose OR-shaped residency clause is why flat predicate lists were
rejected; the exclusion block mirrors Namo Shetkari's).
"""

import pytest

from rules.engine import ELIGIBLE, INELIGIBLE, NEEDS_INFO, evaluate
from rules.tristate import Tri, tri_and, tri_not, tri_or
from rules.validate import RuleValidationError, validate

T, F, U = Tri.TRUE, Tri.FALSE, Tri.UNKNOWN


class TestKleene:
    def test_and_truth_table(self):
        assert tri_and([T, T]) is T
        assert tri_and([T, F]) is F
        assert tri_and([T, U]) is U
        assert tri_and([F, U]) is F  # FALSE dominates UNKNOWN
        assert tri_and([]) is T

    def test_or_truth_table(self):
        assert tri_or([F, F]) is F
        assert tri_or([F, T]) is T
        assert tri_or([F, U]) is U
        assert tri_or([T, U]) is T  # absorption: satisfied branch wins
        assert tri_or([]) is F

    def test_not(self):
        assert tri_not(T) is F
        assert tri_not(F) is T
        assert tri_not(U) is U

    def test_tri_refuses_bool_coercion(self):
        # `if verdict:` must crash, not silently treat UNKNOWN as falsy.
        with pytest.raises(TypeError):
            bool(U)


# The real vcy scheme: (resident of Jharkhand OR passed class 10 there)
# AND income <= 2.5 lakh.
VCY = {"all": [
    {"any": [
        {"attr": "state", "op": "eq", "value": "Jharkhand"},
        {"all": [
            {"attr": "education_level", "op": "gte", "value": "class_10th"},
            {"attr": "education_state", "op": "eq", "value": "Jharkhand"},
        ]},
    ]},
    {"attr": "annual_income", "op": "lte", "value": 250000},
]}


class TestVcyScenarios:
    def test_resident_with_low_income_is_eligible(self):
        result = evaluate(VCY, {"state": "Jharkhand", "annual_income": 100000})
        assert result.verdict == ELIGIBLE

    def test_absorption_makes_unknown_schooling_irrelevant(self):
        # Resident: the OR is satisfied, education branch stays unknown,
        # and the verdict must NOT be needs_info.
        result = evaluate(VCY, {"state": "Jharkhand", "annual_income": 100000})
        assert result.verdict == ELIGIBLE
        assert result.unknown_attributes() == set()

    def test_high_income_is_ineligible_with_the_right_reason(self):
        result = evaluate(VCY, {"state": "Jharkhand", "annual_income": 900000})
        assert result.verdict == INELIGIBLE
        failing = result.failing_atoms()
        assert len(failing) == 1
        assert failing[0]["attr"] == "annual_income"

    def test_unknown_income_needs_info_and_names_it(self):
        result = evaluate(VCY, {"state": "Jharkhand"})
        assert result.verdict == NEEDS_INFO
        assert result.unknown_attributes() == {"annual_income"}
        assert result.unlock_sets() == [frozenset({"annual_income"})]

    def test_non_resident_can_still_qualify_via_schooling(self):
        result = evaluate(VCY, {
            "state": "Bihar",
            "education_level": "class_12th",  # >= class_10th on the ordered scale
            "education_state": "Jharkhand",
            "annual_income": 100000,
        })
        assert result.verdict == ELIGIBLE

    def test_unlock_sets_offer_both_or_branches(self):
        result = evaluate(VCY, {"annual_income": 100000})
        sets_ = result.unlock_sets()
        assert frozenset({"state"}) in sets_
        assert frozenset({"education_level", "education_state"}) in sets_


class TestExclusions:
    # Namo Shetkari-style: farmer, but NOT a government employee.
    RULE = {"all": [
        {"attr": "occupation", "op": "eq", "value": "farmer"},
        {"not": {"attr": "employment_sector", "op": "eq", "value": "government"}},
    ]}

    def test_government_farmer_is_excluded(self):
        result = evaluate(self.RULE, {"occupation": "farmer",
                                      "employment_sector": "government"})
        assert result.verdict == INELIGIBLE

    def test_unknown_sector_gates_at_needs_info(self):
        # NOT UNKNOWN = UNKNOWN: we cannot clear the exclusion without data.
        result = evaluate(self.RULE, {"occupation": "farmer"})
        assert result.verdict == NEEDS_INFO
        assert result.unknown_attributes() == {"employment_sector"}


class TestSpecialAtoms:
    def test_unsupported_is_fail_open(self):
        rule = {"all": [
            {"attr": "gender", "op": "eq", "value": "female"},
            {"unsupported": "priority given to families of deceased fishermen"},
        ]}
        # Satisfying every compilable atom still yields NEEDS_INFO, never
        # a hard TRUE -- and never FALSE.
        result = evaluate(rule, {"gender": "female"})
        assert result.verdict == NEEDS_INFO
        # ...and unlock sets must not pretend the user can fix it.
        assert result.unlock_sets() == [frozenset()]

    def test_requires_document(self):
        rule = {"requires_document": "caste_certificate"}
        assert evaluate(rule, {}).verdict == NEEDS_INFO
        assert evaluate(rule, {}, documents={"caste_certificate"}).verdict == ELIGIBLE

    def test_at_least(self):
        rule = {"at_least": 2, "of": [
            {"attr": "bpl", "op": "eq", "value": True},
            {"attr": "disability", "op": "eq", "value": True},
            {"attr": "minority", "op": "eq", "value": True},
        ]}
        assert evaluate(rule, {"bpl": True, "disability": True}).verdict == ELIGIBLE
        assert evaluate(rule, {"bpl": True, "disability": False,
                               "minority": False}).verdict == INELIGIBLE
        assert evaluate(rule, {"bpl": True}).verdict == NEEDS_INFO

    def test_var_comparison(self):
        rule = {"attr": "disability_pct", "op": "gte", "value": 40}
        assert evaluate(rule, {"disability_pct": 60}).verdict == ELIGIBLE
        assert evaluate(rule, {"disability_pct": 30}).verdict == INELIGIBLE


class TestSetOps:
    def test_board_registration_contains(self):
        rule = {"attr": "board_registrations", "op": "contains",
                "value": "tn_construction_board"}
        held = {"board_registrations": ["tn_construction_board"]}
        assert evaluate(rule, held).verdict == ELIGIBLE
        assert evaluate(rule, {"board_registrations": []}).verdict == INELIGIBLE
        assert evaluate(rule, {}).verdict == NEEDS_INFO


class TestValidator:
    def test_accepts_the_vcy_tree(self):
        validate(VCY)  # must not raise

    def test_rejects_unknown_attribute(self):
        with pytest.raises(RuleValidationError, match="unknown attribute"):
            validate({"attr": "favourite_colour", "op": "eq", "value": "blue"})

    def test_rejects_wrong_op_for_type(self):
        with pytest.raises(RuleValidationError, match="not valid"):
            validate({"attr": "gender", "op": "lte", "value": "female"})

    def test_rejects_off_vocabulary_value(self):
        with pytest.raises(RuleValidationError, match="invalid"):
            validate({"attr": "caste_category", "op": "eq", "value": "brahmin"})

    def test_rejects_empty_unsupported(self):
        with pytest.raises(RuleValidationError, match="source clause"):
            validate({"unsupported": "   "})

    def test_rejects_var_type_mismatch(self):
        with pytest.raises(RuleValidationError, match="type differs"):
            validate({"attr": "annual_income", "op": "lte",
                      "value": {"var": "gender"}})

    def test_rejects_bool_masquerading_as_number(self):
        with pytest.raises(RuleValidationError):
            validate({"attr": "age", "op": "lte", "value": True})


class TestUnlockSetMinimality:
    def test_supersets_are_dropped(self):
        # (income) OR (income AND bpl) -> asking for bpl too is pointless.
        rule = {"any": [
            {"attr": "annual_income", "op": "lte", "value": 100000},
            {"all": [
                {"attr": "annual_income", "op": "lte", "value": 200000},
                {"attr": "bpl", "op": "eq", "value": True},
            ]},
        ]}
        assert evaluate(rule, {}).unlock_sets() == [frozenset({"annual_income"})]
