"""``cnc-phase8``: run and analyse the Phase 8 experiments.

    cnc-phase8 run MATRIX OUT [--workers N]     run (resumable) a matrix
    cnc-phase8 collect MATRIX OUT [--workers N] run an experience collection
    cnc-phase8 sequences MATRIX DIR [--workers N]  run degradation sequences
    cnc-phase8 plan MATRIX                      list its configurations
    cnc-phase8 analyse EXPERIMENT RESULTS OUT   the declared analysis (item 41)
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from cnc_tending.phase8 import matrix, runner


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cnc-phase8")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run")
    run.add_argument("matrix", type=Path)
    run.add_argument("out", type=Path)
    run.add_argument("--workers", type=int, default=4)
    collect = sub.add_parser("collect")
    collect.add_argument("matrix", type=Path)
    collect.add_argument("out", type=Path)
    collect.add_argument("--workers", type=int, default=4)
    seq = sub.add_parser("sequences")
    seq.add_argument("matrix", type=Path)
    seq.add_argument("out", type=Path)
    seq.add_argument("--workers", type=int, default=4)
    analyse = sub.add_parser("analyse")
    analyse.add_argument("experiment")
    analyse.add_argument("results", type=Path)
    analyse.add_argument("out", type=Path)
    again = sub.add_parser("reproduce")
    again.add_argument("matrix", type=Path)
    again.add_argument("results", type=Path)
    again.add_argument("scratch", type=Path)
    again.add_argument("--sample", type=int, default=4)
    execution = sub.add_parser("execution")
    execution.add_argument("out", type=Path)
    plan = sub.add_parser("plan")
    plan.add_argument("matrix", type=Path)
    args = parser.parse_args(argv)
    if args.command == "collect":
        from cnc_tending.phase8 import population

        _, todo = population.load(args.matrix)
        result = runner.run(todo, args.out, args.workers,
                            population.run_collection_episode)
        print(json.dumps(result, default=str)[:2000])
        return 0
    if args.command == "reproduce":
        from cnc_tending.phase8 import reproduce

        print(json.dumps(reproduce.check(args.matrix, args.results, args.sample,
                                         args.scratch), default=str))
        return 0
    if args.command == "execution":
        from cnc_tending.phase8 import execution as completeness

        found = completeness.summary()
        args.out.write_text(json.dumps(found, indent=1) + "\n")
        print(json.dumps({k: found[k] for k in ("episodes", "declared",
                                                 "all_complete")}))
        return 0
    if args.command == "analyse":
        from cnc_tending.evaluation.runner import read_records
        from cnc_tending.phase8 import report, sequences

        records = (sequences.records(args.results) if args.results.is_dir()
                   else read_records(args.results))
        found = report.EXPERIMENTS[args.experiment](records)
        args.out.write_text(json.dumps(found, indent=1, default=str) + "\n")
        print(json.dumps(found["check"]))
        return 0
    if args.command == "sequences":
        from cnc_tending.phase8 import adaptive, sequences  # noqa: F401  (registers)

        declared, specs = sequences.load(args.matrix)
        print(json.dumps(sequences.run(specs, declared["controllers"], args.out,
                                       args.workers)))
        return 0
    _, configs, episodes = matrix.load(args.matrix)
    if args.command == "plan":
        print(json.dumps({"configurations": len(configs), "episodes": len(episodes),
                          "first": configs[0].id if configs else None}))
        return 0
    print(json.dumps(runner.run(episodes, args.out, args.workers), default=str)[:2000])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
