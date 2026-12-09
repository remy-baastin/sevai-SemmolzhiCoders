"""Tests for the deterministic extractors.

These exist because every case below is a bug that was actually present: the
word "farmers" read as a currency marker, "Rs 2.00 Cr." recorded as two rupees,
and a sentence comma absorbed into a numeral. Deterministic extraction is only
worth choosing over a model if it is actually pinned down, and this is what
pins it down.

Run with:  python -m pytest tests/ -q      (from backend/)
"""

import pytest

from pipeline.extract.money import find_amounts
from pipeline.vocab.states import find_regions


def amounts(text):
    return [value for value, _, _, _ in find_amounts(text)]


class TestIndianNumbering:
    """1,00,000 is one lakh, not one hundred."""

    @pytest.mark.parametrize(
        "text,expected",
        [
            ("₹1,00,000", [100_000]),
            ("₹1,00,00,000", [10_000_000]),
            ("Rs. 8 Lakh", [800_000]),
            ("Rs.2.5 lakhs", [250_000]),
            ("Rs. 1,000 crores", [10_000_000_000]),
            # Western grouping of the same value must agree.
            ("₹100,000", [100_000]),
        ],
    )
    def test_grouping_and_multipliers(self, text, expected):
        assert amounts(text) == expected

    def test_abbreviated_crore(self):
        # Dropping "Cr." does not lose the amount, it records 2 instead of
        # 20000000 -- a silent ten-million-fold error.
        assert amounts("Subsidy will not exceed Rs 2.00 Cr. Indicative cost") == [
            20_000_000
        ]


class TestPrecision:
    """A bare number is not money."""

    @pytest.mark.parametrize(
        "text",
        [
            "30% of scholarships are earmarked",
            "aged 18 to 60 years",
            "having land holding of upto 2 hectares",
        ],
    )
    def test_non_monetary_numbers_ignored(self, text):
        assert amounts(text) == []

    def test_currency_marker_must_not_be_a_word_ending(self):
        # "farme|rs. 2" -- case-insensitive matching found "rs" inside a word.
        assert amounts("income of farmers. 2) With investments") == []
        assert amounts("Frequency/Numbers 1. FDP (06 Days)") == []

    def test_sentence_comma_not_absorbed_into_numeral(self):
        assert amounts("Rs. 1, and other things") == [1]

    def test_trailing_word_does_not_break_the_match(self):
        assert amounts("₹50,000 per month for 3 months") == [50_000]


class TestSpans:
    def test_span_selects_exactly_the_evidence(self):
        text = "an amount of ₹ 1,00,000 is paid"
        (_, start, end, evidence), = find_amounts(text)
        assert text[start:end] == evidence
        assert evidence == "₹ 1,00,000"

    def test_multiple_amounts_keep_distinct_spans(self):
        text = "₹ 1,00,000 in two installments of ₹ 50,000 each"
        found = list(find_amounts(text))
        assert [v for v, _, _, _ in found] == [100_000, 50_000]
        for _, start, end, evidence in found:
            assert text[start:end] == evidence


class TestStateGazetteer:
    def test_longest_match_wins(self):
        # A bare "Kashmir" must not shadow the full union territory name.
        regions = [name for name, _, _, _ in find_regions("resident of Jammu and Kashmir")]
        assert regions == ["Jammu and Kashmir"]

    def test_aliases_resolve_to_canonical_names(self):
        assert [n for n, _, _, _ in find_regions("domicile of Orissa")] == ["Odisha"]
        assert [n for n, _, _, _ in find_regions("native of Pondicherry")] == ["Puducherry"]

    def test_decoy_phrases_are_not_jurisdiction_evidence(self):
        # A ministry's postal address is not the scheme's jurisdiction.
        assert list(find_regions("Ministry of Finance, New Delhi 110001")) == []
        assert list(find_regions("funded by the Government of India")) == []

    def test_real_delhi_still_matches(self):
        assert [n for n, _, _, _ in find_regions("resident of Delhi")] == ["Delhi"]

    def test_word_boundaries(self):
        # "Goalpara" is a district in Assam, not evidence for Goa.
        assert list(find_regions("Goalpara district")) == []

    def test_spans_address_the_source_text(self):
        text = "The applicant should be a native of Rajasthan."
        (name, start, end, matched), = find_regions(text)
        assert name == "Rajasthan"
        assert text[start:end] == matched == "Rajasthan"
