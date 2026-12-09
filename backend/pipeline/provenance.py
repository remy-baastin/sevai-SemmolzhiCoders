"""Span-grounded provenance for every derived field.

Nothing in `derived` is a bare value. Each one records how it was produced and
which characters of which field it came from, so a reviewer can confirm it by
reading one sentence instead of a 1400-word eligibility clause.

Spans are offsets into the *normalised* text (stage 2 output), which is what a
review UI should display. Normalisation is additive -- the raw text is retained
in every record -- but raw and normalised offsets do not correspond, so a span
is only meaningful against the field it names in the stage 2 output.
"""

from typing import Any, Optional

# How a value was produced, in descending order of trust.
METHOD_PASSTHROUGH = "passthrough"  # copied verbatim from the source column
METHOD_VOCAB = "vocabulary"  # matched against a controlled vocabulary
METHOD_GAZETTEER = "gazetteer"  # matched a known proper-noun list
METHOD_PATTERN = "pattern"  # matched a validated regular expression
METHOD_FREQUENCY = "frequency"  # inferred from repeated mentions; weaker
METHOD_MANUAL = "manual"  # a human decided
METHOD_MODEL = "model"  # produced by a model; always needs verification

# Longest evidence excerpt retained inline. Enough to judge a value at a glance
# without bloating the JSONL.
EVIDENCE_LIMIT = 120


def field(
    value: Any,
    method: str,
    confidence: float,
    source_field: Optional[str] = None,
    source_span: Optional[tuple] = None,
    evidence: Optional[str] = None,
) -> dict:
    """Build one provenance-carrying derived field."""
    record = {
        "value": value,
        "method": method,
        "confidence": round(float(confidence), 3),
    }
    if source_field is not None:
        record["source_field"] = source_field
    if source_span is not None:
        record["source_span"] = [int(source_span[0]), int(source_span[1])]
    if evidence is not None:
        excerpt = " ".join(evidence.split())
        if len(excerpt) > EVIDENCE_LIMIT:
            excerpt = excerpt[: EVIDENCE_LIMIT - 1] + "…"
        record["evidence"] = excerpt
    return record


def unresolved(reason: str, candidates: Optional[list] = None) -> dict:
    """A field we deliberately could not determine.

    Recorded rather than omitted: an explicit null with a reason is reviewable,
    a missing key is invisible. These are the rows that later steps route to a
    model or to human review.
    """
    record = {"value": None, "method": None, "confidence": 0.0, "reason": reason}
    if candidates:
        record["candidates"] = candidates
    return record
