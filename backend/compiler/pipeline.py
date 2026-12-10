"""Compile orchestration: the escalation ladder over the whole corpus.

Per scheme:

    compile (k=1, t=0)
      -> free checks: structural validate, quote grounding, thresholds
      -> entailment audit (1 call, different framing)
      -> pass: store
      -> any failure: escalate -- recompile k=3 at t=0.4, first candidate
         that passes everything wins
      -> none passes: status "failed", carrying every failure reason,
         for the human review queue

Results append to data/derived/04_rules.jsonl keyed by (id, source_hash):
a rerun skips schemes already compiled from identical source text, so a data
refresh costs the diff and an interrupted run resumes for free.
"""

import json
from datetime import date

from pipeline import config as pconfig
from pipeline import io as pio
from rules.render import atoms, render_atom
from rules.validate import RuleValidationError, validate

from .client import LLMError, QuotaExhausted, make_llm
from .coverage import enforce_coverage
from .grounding import GroundingFailure, ground_tree
from .prompts import compile_messages, entailment_messages

RULES_PATH = pconfig.DERIVED_DIR / "04_rules.jsonl"
SCHEMA_VERSION = 1
ESCALATION_K = 3

STATUS_OK = "compiled"
STATUS_PARTIAL = "compiled_with_unsupported"
STATUS_FAILED = "failed"


def _source_text(record):
    # Entailment reads the same fields grounding may quote from.
    n = record["normalized"]
    parts = [n.get("eligibility", "")]
    for f in ("details", "documents"):
        if n.get(f):
            parts.append(n[f])
    return "\n\n".join(parts)


def _try_candidate(candidate, record, llm, failures):
    """Run one compiled tree through every check. Returns tree or None."""
    tree = candidate.get("tree") if isinstance(candidate, dict) else None
    if not isinstance(tree, dict):
        failures.append("no_tree_in_output")
        return None
    try:
        validate(tree)
    except RuleValidationError as exc:
        failures.append(f"structural:{exc}")
        return None
    try:
        ground_tree(tree, record["normalized"])
    except GroundingFailure as exc:
        failures.append(f"grounding:{exc}")
        return None

    # Entailment audit on the compilable atoms (unsupported ones are, by
    # definition, not claims about the text -- they ARE text).
    conditions = [render_atom(a) for a in atoms(tree) if "unsupported" not in a]
    if conditions:
        try:
            reply = llm.ask(entailment_messages(_source_text(record), conditions))
            verdicts = reply.get("verdicts", [])
            bad = [v for v in verdicts if v.get("verdict") != "SUPPORTED"]
            if len(verdicts) != len(conditions) or bad:
                failures.append(
                    f"entailment:{len(bad) or 'count_mismatch'} unsupported condition(s)"
                )
                return None
        except QuotaExhausted:
            raise
        except LLMError as exc:
            failures.append(f"entailment_error:{exc}")
            return None
    return tree


def compile_scheme(record, llm):
    name = record["normalized"]["scheme_name"]
    state = record["derived"]["state"]["value"]
    eligibility = record["normalized"]["eligibility"]
    failures = []

    # Rung 1: single deterministic attempt.
    try:
        candidate = llm.ask(compile_messages(eligibility, name, state))
    except QuotaExhausted:
        raise
    except LLMError as exc:
        candidate, _ = None, failures.append(f"compile_error:{exc}")
    tree = _try_candidate(candidate, record, llm, failures) if candidate else None

    attempts = 1
    if tree is None:
        # Rung 2: sampled retries; first candidate to pass everything wins.
        for _ in range(ESCALATION_K):
            attempts += 1
            try:
                candidate = llm.ask(
                    compile_messages(eligibility, name, state), temperature=0.4
                )
            except QuotaExhausted:
                raise
            except LLMError as exc:
                failures.append(f"compile_error:{exc}")
                continue
            tree = _try_candidate(candidate, record, llm, failures)
            if tree is not None:
                break

    entry = {
        "id": record["id"],
        "source_hash": record["source_hash"],
        "schema_version": SCHEMA_VERSION,
        "model": llm.model,
        "compiled_on": date.today().isoformat(),
        "attempts": attempts,
    }
    if tree is None:
        entry.update(status=STATUS_FAILED, tree=None, failures=failures[-6:])
        return entry

    # Recall enforcement: requirement sentences no atom covers are auto-parked,
    # so a condition the model dropped can never silently widen eligibility.
    auto_parked = enforce_coverage(tree, eligibility)
    if auto_parked:
        entry["auto_parked"] = auto_parked

    unsupported = [a["unsupported"] for a in atoms(tree) if "unsupported" in a]
    entry.update(
        status=STATUS_PARTIAL if unsupported else STATUS_OK,
        tree=tree,
        unsupported_count=len(unsupported),
    )
    if failures:
        entry["earlier_failures"] = failures[-4:]
    return entry


def load_existing():
    if not RULES_PATH.exists():
        return {}
    return {e["id"]: e for e in pio.read_jsonl(RULES_PATH)}


def run(limit=None, only=None, force=False, requests_per_second=1.0):
    records = list(pio.read_jsonl(pconfig.STAGE_OUTPUTS[3]))
    existing = load_existing()
    llm = make_llm(requests_per_second=requests_per_second)

    todo = []
    for r in records:
        if only and r["id"] not in only:
            continue
        prior = existing.get(r["id"])
        fresh = prior and prior["source_hash"] == r["source_hash"] \
            and prior["status"] != STATUS_FAILED
        if fresh and not force:
            continue
        todo.append(r)
    if limit:
        todo = todo[:limit]

    print(f"{len(records)} schemes, {len(existing)} already compiled, "
          f"{len(todo)} to do (model {llm.model})")

    counts = {STATUS_OK: 0, STATUS_PARTIAL: 0, STATUS_FAILED: 0}
    for i, record in enumerate(todo, 1):
        try:
            entry = compile_scheme(record, llm)
        except QuotaExhausted as exc:
            print(f"\nstopped: daily quota used up ({str(exc)[:120]}). "
                  f"Rerun later; finished schemes are kept.")
            break
        existing[entry["id"]] = entry
        counts[entry["status"]] += 1
        # Checkpoint every scheme: a crash costs one scheme, not the run.
        pio.write_jsonl(RULES_PATH, sorted(existing.values(), key=lambda e: e["id"]))
        flag = {"compiled": "+", "compiled_with_unsupported": "~", "failed": "!"}
        print(f"  [{i}/{len(todo)}] {flag[entry['status']]} {entry['id']}"
              + (f"  ({entry.get('unsupported_count')} unsupported)"
                 if entry.get("unsupported_count") else "")
              + (f"  {entry['failures'][-1][:90]}" if entry["status"] == STATUS_FAILED else ""))

    print(f"\ndone: {counts[STATUS_OK]} clean, {counts[STATUS_PARTIAL]} partial, "
          f"{counts[STATUS_FAILED]} failed, {llm.calls} API calls")
    return counts
