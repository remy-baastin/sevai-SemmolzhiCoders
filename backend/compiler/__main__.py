"""CLI.

    python -m compiler run                 # compile everything not yet done
    python -m compiler run --limit 10      # smoke test
    python -m compiler run --only vcy,bay  # specific schemes
    python -m compiler run --force         # recompile even if fresh
    python -m compiler stats               # summarise 04_rules.jsonl
"""

import argparse
from collections import Counter

from . import pipeline


def main(argv=None):
    parser = argparse.ArgumentParser(prog="compiler")
    sub = parser.add_subparsers(dest="command", required=True)

    run_cmd = sub.add_parser("run")
    run_cmd.add_argument("--limit", type=int, default=None)
    run_cmd.add_argument("--only", default=None, help="comma-separated scheme ids")
    run_cmd.add_argument("--force", action="store_true")
    run_cmd.add_argument("--rps", type=float, default=1.0,
                         help="requests per second (default 1.0)")
    sub.add_parser("stats")

    args = parser.parse_args(argv)
    if args.command == "stats":
        return stats()
    only = set(args.only.split(",")) if args.only else None
    pipeline.run(limit=args.limit, only=only, force=args.force,
                 requests_per_second=args.rps)
    return 0


def stats():
    existing = pipeline.load_existing()
    if not existing:
        print("no compiled rules yet")
        return 1
    by_status = Counter(e["status"] for e in existing.values())
    unsupported = sum(e.get("unsupported_count", 0) for e in existing.values())
    print(f"schemes compiled : {len(existing)}")
    for status, n in sorted(by_status.items()):
        print(f"  {status:28} {n}")
    print(f"unsupported clauses parked : {unsupported}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
