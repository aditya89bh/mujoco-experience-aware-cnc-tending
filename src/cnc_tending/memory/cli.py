"""cnc-memory: populate, inspect, snapshot and evaluate experience memory.

Populate a store from a declared population matrix (resumable):
  cnc-memory --populate experiments/memory_population.json --workers 4 \\
      --out results/memory/population-1.jsonl --store results/memory/population-1.sqlite
Inspect a store (counts, coverage, alternatives, conflicts, fingerprint):
  cnc-memory --inspect results/memory/population-1.sqlite
Freeze a read-only snapshot for experiments:
  cnc-memory --snapshot results/memory/population-1.sqlite \\
      results/memory/population-1-frozen.sqlite
Run a declared memory experiment (resumable) and report it:
  cnc-memory --experiment experiments/memory_validation.json --workers 4 \\
      --out results/memory/validation-1.jsonl
  cnc-memory --report results/memory/validation-1.jsonl
Export one episode's decision traces:
  cnc-memory --traces results/memory/validation-1.jsonl \\
      --key "V_observed|structured-memory|F08|high|billet|2001"

Single episodes with a memory controller run through cnc-failures:
  cnc-failures --scenario F08 --severity high --controller structured-memory \\
      --memory-store results/memory/population-1-frozen.sqlite
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from cnc_tending.analysis.memory_benchmark import (
    ingest,
    load_matrix,
    load_records,
    run_episodes,
)
from cnc_tending.analysis.memory_diagnostics import diagnose
from cnc_tending.analysis.memory_report import physical_report, retrieval_report
from cnc_tending.memory.adapter import ExternalMemoryAdapter
from cnc_tending.memory.stores import snapshot_store


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="cnc-memory", description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--populate", type=Path, help="population matrix (JSON)")
    action.add_argument("--inspect", type=Path, help="memory store to inspect")
    action.add_argument("--snapshot", type=Path, nargs=2,
                        metavar=("SOURCE", "DESTINATION"))
    action.add_argument("--experiment", type=Path, help="memory experiment matrix")
    action.add_argument("--report", type=Path, help="experiment JSON-lines records")
    action.add_argument("--traces", type=Path, help="experiment JSON-lines records")
    parser.add_argument("--store", type=Path, help="population store to write")
    parser.add_argument("--out", type=Path, help="JSON-lines checkpoint")
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--key", help="episode key for --traces")
    args = parser.parse_args(argv)
    result: Any
    if args.populate:
        if not (args.out and args.store):
            parser.error("--populate needs --out and --store")
        _, items = load_matrix(args.populate)
        records = run_episodes(items, args.out, args.workers)
        result = ingest(records, args.store)
    elif args.inspect:
        store = ExternalMemoryAdapter.open("sqlite", args.inspect, read_only=True)
        result = diagnose(store).to_dict()
    elif args.snapshot:
        source = ExternalMemoryAdapter.open("sqlite", args.snapshot[0], read_only=True)
        result = {"snapshot": str(args.snapshot[1]),
                  "fingerprint": snapshot_store(source, args.snapshot[1])}
    elif args.experiment:
        if not args.out:
            parser.error("--experiment needs --out")
        _, items = load_matrix(args.experiment)
        records = run_episodes(items, args.out, args.workers)
        result = {"episodes": len(records)}
    elif args.report:
        records = load_records(args.report)
        result = {"retrieval": retrieval_report(records),
                  "physical": physical_report(records)}
    else:
        records = [r for r in load_records(args.traces)
                   if args.key is None or r["key"] == args.key]
        result = {r["key"]: r.get("traces", []) for r in records}
    print(json.dumps(result, indent=1, default=str))
