"""Paths and shared constants for the scheme data pipeline.

The pipeline is deliberately independent of the FastAPI application: data
processing is a batch concern and importing the web app should never pull in a
CSV parser (nor should running the pipeline load an embedding model).
"""

from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parent.parent

# Immutable source. Never written to, never reformatted.
SOURCE_CSV = BACKEND_ROOT / "updated_data.csv"

DATA_DIR = BACKEND_ROOT / "data"
DERIVED_DIR = DATA_DIR / "derived"
MANUAL_DIR = DATA_DIR / "manual"

# Human adjudications for rows no rule can settle. Reviewed by a person, so
# they outrank anything derived, and only entries explicitly marked confirmed
# are applied.
STATE_OVERRIDES = MANUAL_DIR / "state_overrides.json"

STAGE_OUTPUTS = {
    1: DERIVED_DIR / "01_parsed.jsonl",
    2: DERIVED_DIR / "02_normalized.jsonl",
    3: DERIVED_DIR / "03_enriched.jsonl",
}

REPORT_PATH = DATA_DIR / "data_processing.md"

# Stray empty header produced by a trailing comma in the source CSV header row.
DROPPED_COLUMNS = {""}

# Free-prose fields that get normalised and carry provenance spans.
TEXT_FIELDS = (
    "scheme_name",
    "details",
    "benefits",
    "eligibility",
    "application",
    "documents",
)

# Structured-ish fields carried through as-is at stage 1.
META_FIELDS = ("slug", "level", "schemeCategory", "tags")

# Fields hashed to detect source changes, for incremental recompilation.
HASHED_FIELDS = TEXT_FIELDS + META_FIELDS

# Fields that get a normalised copy. `tags` is included because stage 3 treats
# it as state evidence, and every provenance span must address normalised text --
# a span into a field that was never normalised would silently point at the
# wrong characters.
NORMALIZED_FIELDS = TEXT_FIELDS + ("tags",)

# Order in which fields are trusted as evidence of a scheme's state.
# `application` is last because it frequently carries a ministry postal address
# ("...New Delhi 110001") that is not evidence of the scheme's jurisdiction.
STATE_EVIDENCE_PRIORITY = (
    "scheme_name",
    "tags",
    "eligibility",
    "details",
    "benefits",
    "documents",
    "application",
)
