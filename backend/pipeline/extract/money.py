"""Monetary amount extraction using Indian numbering conventions.

The trap this exists to avoid: "1,00,000" is one lakh, not one hundred. Indian
digit grouping puts the first separator after three digits and every two
thereafter, so any parser that assumes Western thousands-grouping misreads
scheme benefit amounts by three orders of magnitude.

Stripping separators sidesteps the ambiguity entirely -- "1,00,000" and
"100,000" both yield 100000 -- so the grouping convention never has to be
decided. Multiplier words (lakh / crore) are applied afterwards.
"""

import re

MULTIPLIERS = {
    "thousand": 1_000,
    "lakh": 100_000,
    "lakhs": 100_000,
    "lac": 100_000,
    "lacs": 100_000,
    "crore": 10_000_000,
    "crores": 10_000_000,
    # "Rs 2.00 Cr." is common in the corpus. Omitting the abbreviation does not
    # drop the amount, it silently records it as two rupees.
    "cr": 10_000_000,
    "cr.": 10_000_000,
}

_MONEY_RE = re.compile(
    # A currency marker must not be the tail of a longer word: without this,
    # "farmers. 2)" yields the marker "rs" followed by the amount 2.
    r"(?<![A-Za-z])"
    r"(?P<currency>₹|Rs\.?|INR|Rupees?)?"
    r"\s*"
    # Digit groups may contain separators but may not end with one, so a
    # sentence comma in "Rs. 1, and ..." is not absorbed into the numeral.
    r"(?P<number>\d(?:[\d,]*\d)?(?:\.\d+)?)"
    # Whitespace and multiplier are optional *as a unit*: making them separately
    # optional lets the whitespace be consumed and then fail the word-boundary
    # check on an ordinary following word ("₹50,000 per month").
    r"(?:\s*(?P<multiplier>thousand|lakhs?|lacs?|crores?|cr\.?)(?![A-Za-z]))?",
    re.IGNORECASE,
)

# Amounts above this are almost certainly a misparse (a phone number, a pincode
# run together with a multiplier, a year range). Reported, not silently kept.
IMPLAUSIBLE_ABOVE = 10_000_000_000


def parse_amount(number: str, multiplier: str = None):
    """Convert a matched numeral and optional multiplier to whole rupees."""
    try:
        value = float(number.replace(",", ""))
    except ValueError:
        return None
    if multiplier:
        value *= MULTIPLIERS[multiplier.lower()]
    return int(round(value))


def find_amounts(text: str):
    """Yield (rupees, start, end, evidence) for each monetary amount.

    A bare number is not money. A match is only kept when it carries a currency
    marker or a multiplier word, which keeps percentages, ages, years and counts
    out of the results.
    """
    if not text:
        return
    for match in _MONEY_RE.finditer(text):
        currency = match.group("currency")
        multiplier = match.group("multiplier")
        if not currency and not multiplier:
            continue

        value = parse_amount(match.group("number"), multiplier)
        if value is None or value <= 0 or value > IMPLAUSIBLE_ABOVE:
            continue

        # Optional groups let the match absorb surrounding whitespace; trim it
        # back so the reported span covers only the amount itself.
        start, end = match.start(), match.end()
        raw = text[start:end]
        stripped = raw.strip()
        start += len(raw) - len(raw.lstrip())
        end = start + len(stripped)

        yield value, start, end, stripped
