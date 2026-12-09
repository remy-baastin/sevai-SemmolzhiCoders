"""Controlled vocabulary for scheme categories.

Frozen from the source corpus: exactly 19 distinct values across 3400 rows.
Anything outside this set is a data change worth noticing, so stage 3 reports
unknown values rather than silently accepting them.
"""

CATEGORIES = (
    "Agriculture",
    "Banking",
    "Business & Entrepreneurship",
    "Education & Learning",
    "Financial Services and Insurance",
    "Health & Wellness",
    "Housing & Shelter",
    "IT & Communications",
    "Law & Justice",
    "Public Safety",
    "Rural & Environment",
    "Science",
    "Skills & Employment",
    "Social welfare & Empowerment",
    "Sports & Culture",
    "Transport & Infrastructure",
    "Travel & Tourism",
    "Utility & Sanitation",
    "Women and Child",
)

_BY_KEY = {c.lower(): c for c in CATEGORIES}

LEVELS = ("Central", "State")


def canonicalise(raw: str):
    """Return the canonical category, or None if it is outside the vocabulary."""
    return _BY_KEY.get(raw.strip().lower())
