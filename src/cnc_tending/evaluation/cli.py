"""``cnc-phase7``: run and check the Phase 7 evaluation.

``run`` executes a declared matrix (``experiments/phase7_group_a.json``
or ``phase7_group_b.json``) into a resumable JSONL file: re-running the
same command continues an interrupted run. ``check`` reports whether a
record file holds every declared episode exactly once.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from cnc_tending.evaluation import matrix, runner


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cnc-phase7", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    r = sub.add_parser("run", help="run (or resume) a declared evaluation matrix")
    r.add_argument("matrix", type=Path)
    r.add_argument("--out", type=Path, required=True)
    r.add_argument("--workers", type=int, default=4)
    r.add_argument("--dry-run", action="store_true",
                   help="list the declared episodes without running them")
    c = sub.add_parser("check", help="completeness of a record file")
    c.add_argument("matrix", type=Path)
    c.add_argument("records", type=Path)
    args = parser.parse_args(argv)

    _, configs, episodes = matrix.load(args.matrix)
    if args.command == "run" and args.dry_run:
        for episode in episodes:
            print(episode.key)
        print(f"{len(episodes)} episodes, {len(configs)} configurations")
        return 0
    if args.command == "run":
        report = runner.run(episodes, args.out, workers=args.workers)
    else:
        report = runner.completeness(episodes, runner.read_records(args.records))
    print(json.dumps({k: v if not isinstance(v, list) or len(v) < 20 else
                      f"{len(v)} items" for k, v in report.items()}, indent=1,
                     default=str))
    complete = not (report["missing"] or report["duplicates"] or report["undeclared"])
    return 0 if complete else 1


if __name__ == "__main__":
    raise SystemExit(main())
