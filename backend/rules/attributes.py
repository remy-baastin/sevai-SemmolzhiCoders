"""The canonical user-attribute vocabulary.

This is the closed schema both sides compile against: the rule compiler may
only emit atoms over these attributes, and the document-extraction layer may
only emit values for them. A closed vocabulary is what makes hallucination
mechanically detectable -- an atom naming an attribute not listed here is
rejected at validation time, before it can ever affect a citizen's answer.

Frequencies in comments are measured over the 3,397-scheme corpus.
"""

# `rules` and `pipeline` are sibling top-level packages rooted at backend/.
from pipeline.vocab.states import ALL_REGIONS  # noqa: F401  (re-exported)

# Attribute types
CATEGORICAL = "categorical"  # unordered enum; ops: eq, ne, in, not_in
ORDERED = "ordered"  # ordered enum; adds lte/gte/between via rank
NUMERIC = "numeric"  # int/float; ops: eq, ne, lte, gte, between
BOOLEAN = "boolean"  # ops: eq
SET = "set"  # set of tokens; ops: contains, exists

GENDERS = ("male", "female", "transgender")
CASTE_CATEGORIES = ("general", "obc", "sc", "st", "pvtg", "dnt")
RESIDENCE_AREAS = ("urban", "rural")
MARITAL_STATUSES = ("single", "married", "widowed", "divorced", "deserted")
EMPLOYMENT_SECTORS = ("government", "private", "self_employed", "unemployed")

# Ordered low -> high; comparisons use list position as rank.
EDUCATION_LEVELS = (
    "below_10th",
    "class_10th",
    "class_12th",
    "diploma",
    "undergraduate",
    "postgraduate",
    "doctorate",
)

OCCUPATIONS = (
    "farmer",
    "fisherman",
    "construction_worker",
    "artisan",
    "weaver",
    "handloom_worker",
    "street_vendor",
    "domestic_worker",
    "sanitation_worker",
    "transport_worker",
    "entrepreneur",
    "journalist",
    "advocate",
    "teacher",
    "student",
    "homemaker",
    "unorganised_worker",
    "other",
)

ATTRIBUTES = {
    # residence -- 44% of schemes
    "state": {"type": CATEGORICAL, "values": ALL_REGIONS},
    "district": {"type": CATEGORICAL, "values": None},  # open: too many to enumerate
    "residence_area": {"type": CATEGORICAL, "values": RESIDENCE_AREAS},
    # person -- age 32%, gender 17%, caste 13%
    "age": {"type": NUMERIC, "min": 0, "max": 120},
    "gender": {"type": CATEGORICAL, "values": GENDERS},
    "caste_category": {"type": CATEGORICAL, "values": CASTE_CATEGORIES},
    "minority": {"type": BOOLEAN},
    # economic -- income 16%, bpl 6%, land 3%
    "annual_income": {"type": NUMERIC, "min": 0, "max": 10**10},
    "bpl": {"type": BOOLEAN},
    "land_holding_acres": {"type": NUMERIC, "min": 0, "max": 10**6},
    "has_bank_account": {"type": BOOLEAN},
    # work -- occupation 33%, registration 17%, sector 6%
    "occupation": {"type": CATEGORICAL, "values": OCCUPATIONS},
    "employment_sector": {"type": CATEGORICAL, "values": EMPLOYMENT_SECTORS},
    "board_registrations": {"type": SET, "values": None},  # open: board ids vary per state
    # education -- 27%
    "is_student": {"type": BOOLEAN},
    "education_level": {"type": ORDERED, "values": EDUCATION_LEVELS},
    "education_state": {"type": CATEGORICAL, "values": ALL_REGIONS},
    # family & health -- marital 12%, disability 12%
    "marital_status": {"type": CATEGORICAL, "values": MARITAL_STATUSES},
    "disability": {"type": BOOLEAN},
    "disability_pct": {"type": NUMERIC, "min": 0, "max": 100},
}


def rank(attr: str, value):
    """Position of a value in an ordered attribute's scale, for comparisons."""
    values = ATTRIBUTES[attr]["values"]
    return values.index(value)


def is_valid_value(attr: str, value) -> bool:
    spec = ATTRIBUTES.get(attr)
    if spec is None:
        return False
    kind = spec["type"]
    if kind in (CATEGORICAL, ORDERED):
        allowed = spec["values"]
        return allowed is None or value in allowed
    if kind == NUMERIC:
        return isinstance(value, (int, float)) and spec["min"] <= value <= spec["max"]
    if kind == BOOLEAN:
        return isinstance(value, bool)
    if kind == SET:
        return isinstance(value, (list, set, tuple, frozenset))
    return False
