"""Stage 3 -- deterministic enrichment.

Everything derivable by rule is derived by rule, and nothing else is attempted.
No model is called here, so this stage is free, offline, byte-reproducible, and
its errors are fixable by editing a gazetteer rather than by re-prompting.

Fields a rule cannot settle are written as explicit unresolved records with the
candidates that were considered. That residue -- not the whole corpus -- is what
a later step routes to a model and to human review.
"""

import json
from collections import Counter

from .. import config, provenance
from ..extract import money
from ..vocab import categories as cat_vocab
from ..vocab import states as state_vocab


def _load_overrides():
    """Human adjudications, keyed by scheme id.

    Only entries with `"confirmed": true` are applied. A proposal sitting in the
    file unconfirmed is a suggestion someone has not checked yet, and applying
    it would put an unverified value into the dataset wearing a human's
    authority -- exactly the thing the review step exists to prevent.
    """
    if not config.STATE_OVERRIDES.exists():
        return {}, 0
    with open(config.STATE_OVERRIDES, encoding="utf-8") as handle:
        entries = json.load(handle)
    entries = {k: v for k, v in entries.items() if not k.startswith("_")}
    confirmed = {
        k: v
        for k, v in entries.items()
        if v.get("confirmed") is True and v.get("state")
    }
    return confirmed, len(entries) - len(confirmed)

# How much a state mention is trusted depending on where it appears. A state in
# the scheme's own name is near-certain; one in the application instructions may
# be an office address.
FIELD_CONFIDENCE = {
    "scheme_name": 1.0,
    "tags": 0.95,
    "eligibility": 0.95,
    "details": 0.90,
    "benefits": 0.85,
    "documents": 0.80,
    "application": 0.70,
}

# Fields scanned for benefit amounts. Application instructions and document
# lists mention fees and stamp values that are not scheme benefits.
MONEY_FIELDS = ("benefits", "details", "eligibility")
MAX_AMOUNTS_PER_FIELD = 25


def _resolve_state(record: dict) -> dict:
    """Determine a state-level scheme's jurisdiction from its prose.

    Cascade, most to least reliable:
      1. the highest-priority field naming exactly one state
      2. exactly one distinct state named anywhere
      3. one state mentioned strictly more often than any other
      4. unresolved, with candidates recorded for review
    """
    level = record["raw"].get("level", "").strip()
    if level != "State":
        return provenance.unresolved("not_a_state_scheme")

    per_field = {}
    for field in config.STATE_EVIDENCE_PRIORITY:
        # Normalised text only: spans are meaningless against anything else.
        hits = list(state_vocab.find_regions(record["normalized"].get(field, "")))
        if hits:
            per_field[field] = hits

    # 1. First trusted field that is unambiguous on its own.
    for field in config.STATE_EVIDENCE_PRIORITY:
        hits = per_field.get(field)
        if not hits:
            continue
        distinct = {h[0] for h in hits}
        if len(distinct) == 1:
            name, start, end, matched = hits[0]
            return provenance.field(
                name,
                provenance.METHOD_GAZETTEER,
                FIELD_CONFIDENCE.get(field, 0.7),
                source_field=field,
                source_span=(start, end),
                evidence=matched,
            )

    if not per_field:
        return provenance.unresolved("no_state_mentioned")

    # 2. Ambiguous within every field, but only one state overall.
    counts = Counter()
    for hits in per_field.values():
        for name, _, _, _ in hits:
            counts[name] += 1

    if len(counts) == 1:
        name = next(iter(counts))
        for field in config.STATE_EVIDENCE_PRIORITY:
            for hit_name, start, end, matched in per_field.get(field, []):
                if hit_name == name:
                    return provenance.field(
                        name,
                        provenance.METHOD_GAZETTEER,
                        FIELD_CONFIDENCE.get(field, 0.7),
                        source_field=field,
                        source_span=(start, end),
                        evidence=matched,
                    )

    # 3. A clear plurality. Weaker, so the confidence says so.
    ranked = counts.most_common()
    if len(ranked) > 1 and ranked[0][1] > ranked[1][1]:
        name = ranked[0][0]
        for field in config.STATE_EVIDENCE_PRIORITY:
            for hit_name, start, end, matched in per_field.get(field, []):
                if hit_name == name:
                    return provenance.field(
                        name,
                        provenance.METHOD_FREQUENCY,
                        0.55,
                        source_field=field,
                        source_span=(start, end),
                        evidence=matched,
                    )

    # 4. Genuinely ambiguous.
    return provenance.unresolved(
        "ambiguous_state", candidates=[n for n, _ in ranked]
    )


def _resolve_categories(record: dict):
    raw = record["raw"].get("schemeCategory", "")
    resolved, unknown = [], []
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        canonical = cat_vocab.canonicalise(part)
        if canonical:
            if canonical not in resolved:
                resolved.append(canonical)
        else:
            unknown.append(part)
    return resolved, unknown


def _resolve_tags(record: dict):
    seen, tags = set(), []
    for part in (record["raw"].get("tags") or "").split(","):
        part = " ".join(part.split())
        key = part.lower()
        if part and key not in seen:
            seen.add(key)
            tags.append(part)
    return tags


def _resolve_amounts(record: dict):
    amounts = []
    for field in MONEY_FIELDS:
        text = record["normalized"].get(field, "")
        found = 0
        for value, start, end, evidence in money.find_amounts(text):
            if found >= MAX_AMOUNTS_PER_FIELD:
                break
            amounts.append(
                provenance.field(
                    value,
                    provenance.METHOD_PATTERN,
                    0.9,
                    source_field=field,
                    source_span=(start, end),
                    evidence=evidence,
                )
            )
            found += 1
    return amounts


def run(records: list) -> dict:
    overrides, pending = _load_overrides()

    stats = {
        "records": len(records),
        "overrides_applied": 0,
        "overrides_pending_review": pending,
        "state_level_total": 0,
        "state_resolved": 0,
        "state_by_method": Counter(),
        "state_unresolved": Counter(),
        "state_distribution": Counter(),
        "unknown_categories": Counter(),
        "invalid_levels": Counter(),
        "records_without_categories": 0,
        "records_without_tags": 0,
        "records_with_amounts": 0,
        "total_amounts": 0,
    }

    for record in records:
        derived = {}

        level = (record["raw"].get("level") or "").strip()
        if level in cat_vocab.LEVELS:
            derived["level"] = provenance.field(
                level, provenance.METHOD_PASSTHROUGH, 1.0, source_field="level"
            )
        else:
            derived["level"] = provenance.unresolved("invalid_level")
            stats["invalid_levels"][level] += 1

        if level == "State":
            stats["state_level_total"] += 1

        override = overrides.get(record["id"])
        if override:
            state = provenance.field(
                override["state"],
                provenance.METHOD_MANUAL,
                1.0,
                evidence=override.get("note"),
            )
            stats["overrides_applied"] += 1
        else:
            state = _resolve_state(record)

        derived["state"] = state
        if state["value"]:
            stats["state_resolved"] += 1
            stats["state_by_method"][state["method"]] += 1
            stats["state_distribution"][state["value"]] += 1
        elif level == "State":
            stats["state_unresolved"][state.get("reason", "unknown")] += 1

        resolved_cats, unknown_cats = _resolve_categories(record)
        derived["categories"] = provenance.field(
            resolved_cats,
            provenance.METHOD_VOCAB,
            1.0 if resolved_cats and not unknown_cats else 0.5,
            source_field="schemeCategory",
        )
        for unknown in unknown_cats:
            stats["unknown_categories"][unknown] += 1
        if not resolved_cats:
            stats["records_without_categories"] += 1

        tags = _resolve_tags(record)
        derived["tags"] = provenance.field(
            tags, provenance.METHOD_PASSTHROUGH, 1.0, source_field="tags"
        )
        if not tags:
            stats["records_without_tags"] += 1

        amounts = _resolve_amounts(record)
        derived["monetary_amounts"] = amounts
        if amounts:
            stats["records_with_amounts"] += 1
            stats["total_amounts"] += len(amounts)

        record["derived"] = derived

        # `raw` is dropped from the published artefact: it is a verbatim copy of
        # the immutable source CSV, `source_hash` still ties each record back to
        # it, and carrying it here roughly doubles the committed file size for
        # no reviewing benefit -- spans address the normalised text, not the raw.
        record.pop("raw", None)

    return {"records": records, "stats": stats}
