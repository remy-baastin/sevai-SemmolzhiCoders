"""Command line entry point.

    python -m pipeline run              # stages 1-3, then the report
    python -m pipeline run --stages 1,2 # a prefix of the pipeline
    python -m pipeline stats            # summarise an existing run

Each stage is a pure function of the previous stage's output, so rerunning is
always safe and always produces the same bytes for the same input.
"""

import argparse
import sys
import time

from . import config, io, report
from .stages import s01_parse, s02_normalize, s03_enrich

STAGES = {
    1: ("parse", s01_parse.run),
    2: ("normalise", s02_normalize.run),
    3: ("enrich", s03_enrich.run),
}


def _run(stage_ids):
    records = None
    stats = {}
    for stage_id in stage_ids:
        name, fn = STAGES[stage_id]
        started = time.perf_counter()

        result = fn() if stage_id == 1 else fn(records)
        records, stats[stage_id] = result["records"], result["stats"]

        path = config.STAGE_OUTPUTS[stage_id]
        written = io.write_jsonl(path, records)
        elapsed = time.perf_counter() - started
        print(
            f"stage {stage_id} ({name}): {written} records -> "
            f"{path.relative_to(config.BACKEND_ROOT)}  [{elapsed:.2f}s]"
        )
    return stats


def main(argv=None):
    parser = argparse.ArgumentParser(prog="pipeline")
    sub = parser.add_subparsers(dest="command", required=True)

    run_cmd = sub.add_parser("run", help="run pipeline stages")
    run_cmd.add_argument(
        "--stages",
        default="1,2,3",
        help="comma-separated stage numbers to run (default: 1,2,3)",
    )
    run_cmd.add_argument(
        "--no-report", action="store_true", help="skip regenerating the report"
    )

    sub.add_parser("stats", help="summarise the current derived data")

    args = parser.parse_args(argv)

    if args.command == "stats":
        return _stats()

    try:
        stage_ids = sorted({int(x) for x in args.stages.split(",") if x.strip()})
    except ValueError:
        parser.error("--stages must be comma-separated integers")

    unknown = [s for s in stage_ids if s not in STAGES]
    if unknown:
        parser.error(f"unknown stage(s): {unknown}")
    if stage_ids and stage_ids[0] != 1:
        parser.error("stages must start at 1; each stage consumes the previous output")

    stats = _run(stage_ids)

    if not args.no_report and set(stage_ids) == set(STAGES):
        config.REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
        config.REPORT_PATH.write_text(report.build(stats), encoding="utf-8")
        print(f"report -> {config.REPORT_PATH.relative_to(config.BACKEND_ROOT)}")

    return 0


def _stats():
    path = config.STAGE_OUTPUTS[3]
    if not path.exists():
        print("no enriched data; run `python -m pipeline run` first", file=sys.stderr)
        return 1
    total = resolved = 0
    for record in io.read_jsonl(path):
        total += 1
        if record["derived"]["state"]["value"]:
            resolved += 1
    print(f"{total} schemes, {resolved} with a resolved state")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
