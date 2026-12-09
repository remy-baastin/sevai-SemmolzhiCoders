"""Stage 1 -- parse.

CSV to typed records with stable identifiers. Deduplicates, assigns a content
hash for incremental recompilation, and does nothing else: no cleaning, no
inference. Keeping stage 1 dumb means any later disagreement with the source
can be traced to exactly one stage.
"""

import csv
import hashlib
import sys
from collections import Counter

from .. import config

# Some eligibility clauses run to thousands of characters.
csv.field_size_limit(min(sys.maxsize, 2**31 - 1))


def _content_hash(row: dict) -> str:
    """Stable hash of the fields that matter, for change detection.

    Uses a unit separator as the delimiter so that field boundaries cannot be
    forged by content, and iterates a fixed field order so the hash does not
    depend on CSV column order.
    """
    joined = "\x1f".join((row.get(f) or "") for f in config.HASHED_FIELDS)
    return "sha256:" + hashlib.sha256(joined.encode("utf-8")).hexdigest()


def run() -> dict:
    with open(config.SOURCE_CSV, encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))

    stats = {
        "rows_read": len(rows),
        "dropped_columns": sorted(config.DROPPED_COLUMNS),
        "exact_duplicates_removed": 0,
        "slug_collisions": 0,
    }

    records = []
    seen_hashes = {}

    for index, row in enumerate(rows):
        row = {k: v for k, v in row.items() if k not in config.DROPPED_COLUMNS}
        digest = _content_hash(row)

        # The three collisions in this corpus are byte-identical rows, not
        # distinct schemes that happen to share a slug. Dropping them is safe;
        # a slug collision between *differing* rows is a real problem and is
        # surfaced below rather than silently resolved.
        if digest in seen_hashes:
            stats["exact_duplicates_removed"] += 1
            continue
        seen_hashes[digest] = index

        records.append(
            {
                "id": (row.get("slug") or "").strip(),
                "source_row": index,
                "source_hash": digest,
                "raw": {f: (row.get(f) or "") for f in config.HASHED_FIELDS},
            }
        )

    collisions = [i for i, n in Counter(r["id"] for r in records).items() if n > 1]
    stats["slug_collisions"] = len(collisions)
    stats["colliding_slugs"] = sorted(collisions)
    stats["rows_written"] = len(records)

    if collisions:
        # Differing rows sharing a slug cannot be auto-resolved: the identifier
        # has to stay stable across data refreshes, so a human picks the suffix.
        raise ValueError(
            "Slug collisions between non-identical rows: "
            f"{sorted(collisions)}. Add explicit ids to data/manual/ before rerunning."
        )

    return {"records": records, "stats": stats}
