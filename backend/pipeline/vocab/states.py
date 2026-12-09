"""Gazetteer of Indian states and union territories, with spelling variants.

The source data has no state column: for the 2859 state-level schemes the
jurisdiction is stated only in prose ("Domicile of Uttar Pradesh", "permanent
resident of Assam"). State is the single most selective eligibility filter, so
recovering it deterministically is the highest-value derivation in stage 3.
"""

import re

STATES = (
    "Andhra Pradesh",
    "Arunachal Pradesh",
    "Assam",
    "Bihar",
    "Chhattisgarh",
    "Goa",
    "Gujarat",
    "Haryana",
    "Himachal Pradesh",
    "Jharkhand",
    "Karnataka",
    "Kerala",
    "Madhya Pradesh",
    "Maharashtra",
    "Manipur",
    "Meghalaya",
    "Mizoram",
    "Nagaland",
    "Odisha",
    "Punjab",
    "Rajasthan",
    "Sikkim",
    "Tamil Nadu",
    "Telangana",
    "Tripura",
    "Uttar Pradesh",
    "Uttarakhand",
    "West Bengal",
)

UNION_TERRITORIES = (
    "Andaman and Nicobar Islands",
    "Chandigarh",
    "Dadra and Nagar Haveli and Daman and Diu",
    "Delhi",
    "Jammu and Kashmir",
    "Ladakh",
    "Lakshadweep",
    "Puducherry",
)

ALL_REGIONS = STATES + UNION_TERRITORIES

# Variant spellings, historical names and abbreviations seen in the corpus.
ALIASES = {
    "orissa": "Odisha",
    "uttaranchal": "Uttarakhand",
    "pondicherry": "Puducherry",
    "pondichery": "Puducherry",
    "tamilnadu": "Tamil Nadu",
    "tamil nadu": "Tamil Nadu",
    "chattisgarh": "Chhattisgarh",
    "chhatisgarh": "Chhattisgarh",
    "j&k": "Jammu and Kashmir",
    "jammu & kashmir": "Jammu and Kashmir",
    "jammu and kashmir": "Jammu and Kashmir",
    "nct of delhi": "Delhi",
    "national capital territory of delhi": "Delhi",
    "andaman & nicobar": "Andaman and Nicobar Islands",
    "andaman and nicobar": "Andaman and Nicobar Islands",
    "a&n islands": "Andaman and Nicobar Islands",
    "dadra & nagar haveli": "Dadra and Nagar Haveli and Daman and Diu",
    "dadra and nagar haveli": "Dadra and Nagar Haveli and Daman and Diu",
    "daman & diu": "Dadra and Nagar Haveli and Daman and Diu",
    "daman and diu": "Dadra and Nagar Haveli and Daman and Diu",
    "himachal": "Himachal Pradesh",
    "madhya pradesh": "Madhya Pradesh",
    "up state": "Uttar Pradesh",
    "west bengal": "West Bengal",
}

# Phrases that contain a region name but are not evidence of jurisdiction.
# "New Delhi" is a postal address on almost every central scheme; "Government of
# India" would otherwise be noise. Masked to equal-length filler before matching
# so that character offsets stay valid.
DECOY_PHRASES = (
    "New Delhi",
    "Government of India",
    "Reserve Bank of India",
    "State Bank of India",
    "Bank of India",
    "Made in India",
    "Digital India",
    "Skill India",
    "Startup India",
    "Make in India",
)


def _build_lookup():
    lookup = {}
    for region in ALL_REGIONS:
        lookup[region.lower()] = region
    lookup.update(ALIASES)
    return lookup


LOOKUP = _build_lookup()

# Longest-first alternation so "Jammu and Kashmir" wins over a bare "Kashmir"
# and "Dadra and Nagar Haveli and Daman and Diu" wins over "Daman and Diu".
_ALTERNATION = "|".join(
    re.escape(term) for term in sorted(LOOKUP, key=len, reverse=True)
)
REGION_RE = re.compile(r"\b(" + _ALTERNATION + r")\b", re.IGNORECASE)

_DECOY_RE = re.compile(
    "|".join(re.escape(p) for p in sorted(DECOY_PHRASES, key=len, reverse=True)),
    re.IGNORECASE,
)


def mask_decoys(text: str) -> str:
    """Blank out misleading phrases, preserving length so spans stay valid."""
    return _DECOY_RE.sub(lambda m: "\x00" * len(m.group(0)), text)


def find_regions(text: str):
    """Yield (canonical_region, start, end, matched_text) for a field."""
    if not text:
        return
    masked = mask_decoys(text)
    for match in REGION_RE.finditer(masked):
        canonical = LOOKUP.get(match.group(1).lower())
        if canonical:
            yield canonical, match.start(), match.end(), text[match.start() : match.end()]
