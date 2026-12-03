"""Phase 6B population: declared matrix -> paired schedule -> store.

Runs the scheduled paired branches (resumable JSON-lines checkpoint,
parallel workers), then writes a new store that holds population-1 plus
the new experiences, through the single-writer isolated ingest. The
original population-1 store is only read.
"""

from __future__ import annotations

import json
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from cnc_tending.analysis.memory_benchmark import ingest, load_records, source_commit
from cnc_tending.analysis.paired_exploration import run_planned
from cnc_tending.memory.adapter import ExternalMemoryAdapter
from cnc_tending.memory.contracts import EntryQuery
from cnc_tending.memory.stores import IsolatedStore
from cnc_tending.memory.v2.budget import Collector, ExplorationBudget
from cnc_tending.memory.v2.provenance import CALIBRATION_SPLITS
from cnc_tending.memory.v2.schedule import Planned, Target, schedule
from cnc_tending.recovery.policy import RecoveryPolicy
from cnc_tending.recovery.reactive import ReactivePolicy
from cnc_tending.recovery.v2.parameters import with_raise_grid


class GridReactive(ReactivePolicy):
    """Reactive order with the shared v2 parameter grid (the explorer base)."""

    def propose(self, context):  # type: ignore[no-untyped-def]
        return with_raise_grid(context, super().propose(context))


def load_matrix(path: Path) -> tuple[dict[str, Any], list[Planned]]:
    matrix = json.loads(path.read_text())
    targets = [Target(t["failure_id"], tuple(t["severities"]), tuple(t["parts"]),
                      tuple(t["options"]), t["configurations"])
               for t in matrix["targets"]]
    budget = matrix.get("budget", {})
    planned = schedule(targets, seed=matrix["seed"],
                       budget=budget.get("episodes", 220),
                       per_option_cap=budget.get("per_option", 60),
                       partition=matrix["partition"],
                       seeds_from=(CALIBRATION_SPLITS[matrix["split"]]
                                   if "split" in matrix else None))
    collector = Collector(ExplorationBudget(
        episodes=budget.get("episodes", 220),
        per_scenario=budget.get("per_scenario", 80),
        per_option=budget.get("per_option", 60), coverage_target=10**6))
    kept = []
    for item in planned:                 # budgets applied up front: deterministic
        if not collector.allows(item):
            collector.account(item, {"forced": ""})
            kept.append(item)
    return matrix, kept


def _run(args: tuple[Planned, str, str]) -> dict[str, Any]:
    item, run, commit = args
    base: RecoveryPolicy = GridReactive()
    return run_planned(item, run, commit, base=base)


def run_population(items: list[Planned], run: str, out: Path, workers: int = 4,
                   commit: str | None = None) -> list[dict[str, Any]]:
    commit = commit or source_commit()
    done = {r["key"] for r in load_records(out)}
    todo = [(i, run, commit) for i in items if f"{run}|{i.key}" not in done]
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("a") as stream, ProcessPoolExecutor(max_workers=workers) as pool:
        for future in as_completed([pool.submit(_run, a) for a in todo]):
            stream.write(json.dumps(future.result(), default=str) + "\n")
            stream.flush()
    records = load_records(out)
    keys = [r["key"] for r in records]
    if len(keys) != len(set(keys)):
        raise RuntimeError("duplicate episodes in the checkpoint file")
    missing = {f"{run}|{i.key}" for i in items} - set(keys)
    if missing:
        raise RuntimeError(f"{len(missing)} declared episodes missing")
    return records


def build_store(base: Path, records: list[dict[str, Any]],
                target: Path) -> dict[str, int]:
    """target = every entry of the base store + the new records' entries."""
    if target.exists():
        raise FileExistsError(f"{target} exists; stores are versioned, not rewritten")
    source = ExternalMemoryAdapter.open("sqlite", base, read_only=True)
    store = IsolatedStore(ExternalMemoryAdapter.open("sqlite", target), "population")
    copied = 0
    for entry in source.retrieve(EntryQuery()):
        store.record(entry)
        copied += 1
    store.close()
    totals = ingest(records, target)
    totals["copied_from_base"] = copied
    return totals
