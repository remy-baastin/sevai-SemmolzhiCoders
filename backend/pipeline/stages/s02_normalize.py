"""Stage 2 -- normalise.

Makes the prose fields consistent enough to match against, without discarding
anything. Raw text stays in every record; normalisation only ever produces a
parallel copy, so a bad normalisation rule can be fixed by rerunning rather
than by re-scraping.

Provenance spans from stage 3 onwards address the *normalised* text.
"""

import html
import re
import unicodedata

from .. import config

_ZERO_WIDTH = dict.fromkeys(map(ord, "​‌‍﻿"), None)
_HORIZONTAL_WS = re.compile(r"[ \t  -   　]+")
_BLANK_LINES = re.compile(r"\n{3,}")
_SPACE_BEFORE_PUNCT = re.compile(r"[ \t]+([,.;:!?)\]])")


def normalise_text(text: str) -> str:
    if not text:
        return ""

    # Entities appear double-encoded in places ("&amp;nbsp;"), so unescape until
    # it stops changing rather than exactly once.
    for _ in range(3):
        unescaped = html.unescape(text)
        if unescaped == text:
            break
        text = unescaped

    # NFKC folds compatibility forms (ligatures, full-width digits, non-breaking
    # spaces) without touching the rupee sign, which stays as a currency signal
    # for the money extractor.
    text = unicodedata.normalize("NFKC", text)
    text = text.translate(_ZERO_WIDTH)

    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _HORIZONTAL_WS.sub(" ", text)
    text = _SPACE_BEFORE_PUNCT.sub(r"\1", text)
    text = "\n".join(line.strip() for line in text.split("\n"))
    text = _BLANK_LINES.sub("\n\n", text)

    return text.strip()


def run(records: list) -> dict:
    stats = {"records": len(records), "fields_changed": 0, "chars_removed": 0}

    for record in records:
        normalised = {}
        for field in config.NORMALIZED_FIELDS:
            original = record["raw"].get(field, "")
            cleaned = normalise_text(original)
            normalised[field] = cleaned
            if cleaned != original:
                stats["fields_changed"] += 1
                stats["chars_removed"] += len(original) - len(cleaned)
        record["normalized"] = normalised

    return {"records": records, "stats": stats}
