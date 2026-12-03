"""``cnc-phase6b``: reproduce the Phase 6B runs and analyses.

Every run reads a declared matrix from ``experiments/`` and writes a
resumable checkpoint (re-running skips finished episodes). Memory stores
are opened read-only except by ``build-store``, which refuses to
overwrite an existing store.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from cnc_tending.analysis import calibration_v2, pilot_v2, population_v2
from cnc_tending.analysis.memory_benchmark import load_records


def _write(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1, default=str) + "\n")
    print(f"wrote {path}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cnc-phase6b", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("populate", help="run a declared population matrix")
    p.add_argument("matrix", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--workers", type=int, default=4)
    s = sub.add_parser("build-store", help="new store = base store + run records")
    s.add_argument("--base", type=Path, required=True)
    s.add_argument("--records", type=Path, required=True)
    s.add_argument("--target", type=Path, required=True)
    c = sub.add_parser("calibration-run", help="run a calibration split")
    c.add_argument("split", choices=("tuning", "held_out"))
    c.add_argument("--workers", type=int, default=4)
    a = sub.add_parser("calibrate", help="select retrieval on tuning, score held-out")
    a.add_argument("--store", type=Path,
                   default=Path("results/memory/population-2.sqlite"))
    a.add_argument("--population1", type=Path,
                   default=Path("results/memory/population-1-frozen.sqlite"))
    a.add_argument("--out-dir", type=Path, default=Path("results/memory"))
    r = sub.add_parser("pilot", help="run a declared pilot matrix")
    r.add_argument("matrix", type=Path)
    r.add_argument("--retrieval", type=Path,
                   default=Path("docs/data/phase6b_retrieval_v2.json"))
    r.add_argument("--out", type=Path, required=True)
    r.add_argument("--workers", type=int, default=4)
    q = sub.add_parser("pilot-report", help="paired analysis of pilot records")
    q.add_argument("records", type=Path)
    q.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)

    if args.command == "populate":
        matrix, items = population_v2.load_matrix(args.matrix)
        records = population_v2.run_population(items, matrix["run"], args.out,
                                               workers=args.workers)
        print(f"{len(records)} episodes in {args.out}")
    elif args.command == "build-store":
        totals = population_v2.build_store(args.base, load_records(args.records),
                                           args.target)
        print(json.dumps(totals))
    elif args.command == "calibration-run":
        records = calibration_v2.run(args.split, workers=args.workers)
        print(f"{len(records)} episodes")
    elif args.command == "calibrate":
        population1 = args.population1 if args.population1.exists() else None
        selected, report = calibration_v2.calibrate(args.store, population1,
                                                    args.out_dir)
        _write(args.out_dir / "phase6b_retrieval_v2.json", selected)
        _write(args.out_dir / "phase6b_calibration.json", report)
    elif args.command == "pilot":
        _, episodes = pilot_v2.load_matrix(args.matrix)
        calibrated = json.loads(args.retrieval.read_text())
        records = pilot_v2.run_pilot(episodes, calibrated, args.out,
                                     workers=args.workers)
        print(f"{len(records)} episodes in {args.out}")
    elif args.command == "pilot-report":
        _write(args.out, pilot_v2.report(load_records(args.records)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
