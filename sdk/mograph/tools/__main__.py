"""python3 -m mograph.tools find "<query>" [--limit 5]"""
import argparse
import sys

from . import find


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python3 -m mograph.tools")
    sub = ap.add_subparsers(dest="cmd", required=True)
    pf = sub.add_parser("find", help="search TOOLS_INDEX.md (max 5 results)")
    pf.add_argument("query", nargs="+")
    pf.add_argument("--limit", type=int, default=5)
    args = ap.parse_args(argv)
    if args.cmd == "find":
        q = " ".join(args.query)
        hits = find(q, limit=min(5, max(1, args.limit)))
        if not hits:
            print(f"No matches for {q!r}")
            return 0
        for i, (_score, title, snippet) in enumerate(hits, 1):
            print(f"[{i}] {title}")
            if snippet:
                print(f"    {snippet}")
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
