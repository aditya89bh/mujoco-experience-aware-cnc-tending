"""``cnc-phase6c``: reproduce the Phase 6C runs and analyses.

Every run reads a declared matrix from ``experiments/`` (comparison,
engineering, population or pilot) and writes a resumable checkpoint:
re-running skips finished episodes. ``build-store`` writes a new strategy
store from run records and refuses to overwrite one; pilot, development
and reserved Phase 7 seeds are refused. Memory selectors open stores
read-only.
"""

from __future__ import annotations

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

from cnc_tending.analysis import strategy_compare, strategy_headroom, strategy_pilot
from cnc_tending.analysis.memory_benchmark import load_records


def _emit(data: object, out: Path | None) -> None:
    text = json.dumps(data, indent=1, default=str)
    if out is None:
        print(text)
        return
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text + "\n")
    print(f"wrote {out}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cnc-phase6c", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    r = sub.add_parser("run", help="run a declared Phase 6C matrix")
    r.add_argument("matrix", type=Path)
    r.add_argument("--out", type=Path, required=True)
    r.add_argument("--workers", type=int, default=4)
    r.add_argument("--dry-run", action="store_true",
                   help="list the declared episodes without running them")
    t = sub.add_parser("table", help="per-option results of a comparison run")
    t.add_argument("records", type=Path)
    t.add_argument("--out", type=Path)
    h = sub.add_parser("headroom", help="best option against the reactive-v3 pick")
    h.add_argument("records", type=Path)
    h.add_argument("--nominal", required=True,
                   help="the nominal option of the compared choice point")
    h.add_argument("--out", type=Path)
    s = sub.add_parser("build-store", help="new strategy store from run records")
    s.add_argument("--records", type=Path, required=True)
    s.add_argument("--target", type=Path, required=True)
    c = sub.add_parser("coverage", help="evidence per choice, shape and option")
    c.add_argument("store", type=Path)
    c.add_argument("--out", type=Path)
    p = sub.add_parser("pilot-report", help="paired analysis of pilot records")
    p.add_argument("records", type=Path)
    p.add_argument("--out", type=Path)
    q = sub.add_parser("reproduce",
                       help="re-run declared episodes and compare with their records")
    q.add_argument("matrix", type=Path)
    q.add_argument("records", type=Path)
    q.add_argument("--controllers", nargs="+", default=["tuned-v3", "memory-hybrid-v3"])
    q.add_argument("--workers", type=int, default=4)
    q.add_argument("--out", type=Path)
    args = parser.parse_args(argv)

    if args.command == "run":
        matrix, items = strategy_compare.load_matrix(args.matrix)
        if args.dry_run:
            for item in items:
                print(item.key)
            print(f"{len(items)} episodes declared in {matrix['run']}")
            return 0
        records = strategy_compare.run(items, args.out, workers=args.workers)
        print(f"{len(records)} episodes in {args.out}")
    elif args.command == "table":
        _emit(strategy_compare.table(load_records(args.records)), args.out)
    elif args.command == "headroom":
        _emit(strategy_headroom.matrix(load_records(args.records), args.nominal),
              args.out)
    elif args.command == "build-store":
        from cnc_tending.memory.v3 import store

        found = [store.from_payload(p) for r in load_records(args.records)
                 for p in r.get("experiences", [])]
        _emit(store.build(found, args.target).__dict__, None)
    elif args.command == "coverage":
        from cnc_tending.memory.v3 import coverage, store

        loaded = store.load(args.store)
        _emit({"store": store.report(args.store).__dict__,
               "cells": coverage.cells(loaded),
               "feature_ranges": coverage.feature_ranges(loaded)}, args.out)
    elif args.command == "pilot-report":
        records = load_records(args.records)
        _emit({"summary": strategy_pilot.summary(records),
               "paired_against_memory_disabled": strategy_pilot.paired(records),
               "paired_against_tuned": strategy_pilot.paired(records, "tuned-v3"),
               "decisions": strategy_pilot.decision_counts(records),
               "changed_decisions": strategy_pilot.changed_decisions(records)},
              args.out)
    elif args.command == "reproduce":
        _, items = strategy_compare.load_matrix(args.matrix)
        rows = reproduce(items, load_records(args.records), args.controllers,
                         args.workers)
        _emit({"identical": sum(r["identical"] for r in rows), "episodes": len(rows),
               "rows": rows}, args.out)
        return 0 if all(r["identical"] for r in rows) else 1
    return 0


def _essentials(record: dict[str, Any]) -> dict[str, Any]:
    return {"success": record.get("success"),
            "cycle_time_s": record.get("cycle_time_s"),
            "recovery_attempts": record.get("recovery_attempts"),
            "chosen": [[d["choice"], d["chosen"]["name"]]
                       for d in record.get("decisions", [])],
            "memory": [[e["choice"], e["chosen"], e["changed"]]
                       for e in record.get("memory", [])],
            "experiences": [p["experience_id"] for p in record.get("experiences", [])]}


def reproduce(items: list[strategy_compare.Item], records: list[dict[str, Any]],
              controllers: list[str], workers: int = 4) -> list[dict[str, Any]]:
    """Item 37: re-run the first configuration of each part for the named
    controllers and compare with the recorded episodes."""
    recorded = {r["key"]: r for r in records}
    first: dict[str, int] = {}
    for item in items:
        first.setdefault(item.part, item.seed)
    sample = [i for i in items if i.seed == first[i.part] and i.selector in controllers]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        again = list(pool.map(strategy_compare.run_item, sample))
    return [{"key": i.key,
             "identical": _essentials(a) == _essentials(recorded[i.key])}
            for i, a in zip(sample, again, strict=True)]


if __name__ == "__main__":
    raise SystemExit(main())
