"""Deterministic segmentation of enriched schemes into indexable units.

Two granularities, two jobs:

  scheme docs -- one text per scheme ("what is this scheme about"), for
                 finding schemes from a stated need;
  passages    -- field-scoped windows within a scheme, for answering
                 questions about a scheme the user is already looking at.

Long fields split at sentence boundaries into windows sized for the embedding
model's 512-token limit -- the exact failure being fixed: MiniLM truncated at
256 tokens, so most schemes' eligibility text was never embedded at all.
"""

import re

# Conservative token estimate: ~1.3 tokens/word for this corpus's English.
TARGET_WORDS = 160  # ~208 tokens, comfortable inside a 512 window
OVERLAP_SENTENCES = 1

PASSAGE_FIELDS = ("details", "benefits", "eligibility", "application", "documents")

_SENT = re.compile(r"(?<=[.;!?])\s+|\n+")


def scheme_doc(record) -> str:
    """The scheme-level text: identity + topical signal, deliberately short."""
    n = record["normalized"]
    d = record["derived"]
    parts = [n["scheme_name"]]
    tags = d["tags"]["value"]
    if tags:
        parts.append(", ".join(tags))
    cats = d["categories"]["value"]
    if cats:
        parts.append(", ".join(cats))
    state = d["state"]["value"]
    parts.append(f"{state} state scheme" if state else "Central government scheme of India")
    details = n.get("details", "")
    if details:
        parts.append(" ".join(details.split()[:120]))
    return ". ".join(parts)


def _windows(text):
    sentences = [s.strip() for s in _SENT.split(text) if s.strip()]
    if not sentences:
        return
    window, count = [], 0
    for sentence in sentences:
        words = len(sentence.split())
        if window and count + words > TARGET_WORDS:
            yield " ".join(window)
            window = window[-OVERLAP_SENTENCES:]
            count = sum(len(s.split()) for s in window)
        window.append(sentence)
        count += words
    if window:
        yield " ".join(window)


def passages(record):
    """Yield {"scheme_id", "field", "seq", "text"} for one scheme."""
    for field in PASSAGE_FIELDS:
        text = record["normalized"].get(field, "")
        if not text.strip():
            continue
        for seq, window in enumerate(_windows(text)):
            yield {
                "scheme_id": record["id"],
                "field": field,
                "seq": seq,
                "text": window,
            }
