"""CLI.

    python -m rag build
    python -m rag search "crop subsidy" [--state "Tamil Nadu"] [-k 8]
    python -m rag ask <scheme_id> "what documents do I need"
"""

import argparse


def main(argv=None):
    parser = argparse.ArgumentParser(prog="rag")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("build")

    s = sub.add_parser("search")
    s.add_argument("query")
    s.add_argument("--state", default=None)
    s.add_argument("-k", type=int, default=8)

    a = sub.add_parser("ask")
    a.add_argument("scheme_id")
    a.add_argument("query")
    a.add_argument("-k", type=int, default=4)

    args = parser.parse_args(argv)
    from . import index as index_mod

    if args.command == "build":
        index_mod.build()
        return 0

    idx = index_mod.Index()
    if args.command == "search":
        for hit in idx.search_schemes(args.query, state=args.state, k=args.k):
            state = hit["state"] or hit["level"]
            print(f"  {hit['score']:6.4f}  [{state}] {hit['name'][:70]}")
        return 0

    for hit in idx.search_passages(args.query, args.scheme_id, k=args.k):
        print(f"  {hit['score']:6.4f}  [{hit['field']}#{hit['seq']}] {hit['text'][:110]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
