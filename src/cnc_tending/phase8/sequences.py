"""Item 32: reproducible sequences of cycles as equipment degrades.

A sequence matrix (``experiments/phase8_degradation*.json``) declares, per
degradation condition, ``sequences_per_condition`` sequences of
``degradation.CYCLES`` cycles. A sequence makes one workpiece type (the
types are cycled over the sequences). Each cycle has its own seed and
physical variation, drawn from the degradation block, and the wear of its
step in the condition's schedule. The schedule, parts and seeds are the
same for every controller.

A *job* is one controller running one sequence, cycle after cycle, in
order. Controllers that learn from earlier cycles (item 33's online
conventional controller and item 34's updating memory) are built for each
cycle from the records of the *completed earlier* cycles of the same job
only. A cycle's decisions are made before its outcome exists, and no
controller ever sees a later cycle or another controller's cycles. Jobs
are independent and run in parallel; a job resumes after its last
finished cycle.
"""

from __future__ import annotations

import json
import random
from collections.abc import Callable, Sequence
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from cnc_tending.evaluation.runner import read_records
from cnc_tending.phase8 import controllers as registry
from cnc_tending.phase8 import degradation, runner
from cnc_tending.phase8.matrix import variation
from cnc_tending.phase8.partitions import require, seeds
from cnc_tending.phase8.runner import Configuration, Episode
from cnc_tending.strategy.cell import Selector

SEQUENCE_VERSION = "phase8-sequences/1"
# Builds a cycle's selector from the records of the job's earlier cycles.
HistorySelector = Callable[[list[dict[str, Any]]], Selector]
HISTORY_SELECTORS: dict[str, HistorySelector] = {}


@dataclass(frozen=True)
class SequenceSpec:
    id: str
    condition: str
    part: str
    cycles: tuple[Configuration, ...]


def load(path: Path) -> tuple[dict[str, Any], list[SequenceSpec]]:
    matrix = json.loads(path.read_text())
    partition, block = matrix["partition"], matrix.get("block", "")
    pool = list(seeds(partition, block))
    random.Random(matrix["seed"]).shuffle(pool)
    draw = iter(pool)
    out = []
    cycles = int(matrix.get("cycles", degradation.CYCLES))
    for condition in matrix["conditions"]:
        steps = degradation.schedule(condition, cycles)
        for n in range(matrix["sequences_per_condition"]):
            part = matrix["parts"][n % len(matrix["parts"])]
            sid = f"{matrix['run']}|{condition}|s{n:02d}|{part}"
            configs = []
            for k, wear in enumerate(steps):
                seed = next(draw)
                require(seed, partition, block)
                configs.append(Configuration(
                    matrix["run"], block or partition, k, part, seed,
                    variation(part, seed, matrix),
                    wear=tuple(sorted(wear.items())), sequence=sid, cycle=k))
            out.append(SequenceSpec(sid, condition, part, tuple(configs)))
    for name in matrix["controllers"]:
        registry.get(name)
    return matrix, out


def _collect(record: dict[str, Any], found: Any, cell: Any, terminal: Any) -> None:
    from cnc_tending.phase8.population import _collect as collect

    collect(record, found, cell, terminal)


def run_job(spec: SequenceSpec, controller: str, out: Path) -> list[dict[str, Any]]:
    """Run one sequence with one controller, resuming after the last
    finished cycle; one JSON-lines file per job."""
    registry.get(controller)
    done = [r for r in read_records(out) if r["controller"] == controller]
    done.sort(key=lambda r: r["cycle"])
    with out.open("a") as stream:
        for c in spec.cycles[len(done):]:
            build = HISTORY_SELECTORS.get(controller)
            selector = build(list(done)) if build is not None else None
            record, _ = runner.execute(Episode(c, controller), selector,
                                       finish=_collect)
            record["condition"] = spec.condition
            done.append(record)
            stream.write(json.dumps(record, default=str) + "\n")
            stream.flush()
    return done


def job_path(root: Path, spec: SequenceSpec, controller: str) -> Path:
    safe = spec.id.replace("|", "_")
    return root / f"{safe}__{controller}.jsonl"


def _run(args: tuple[SequenceSpec, str, Path]) -> int:
    spec, controller, out = args
    registry.get(controller)            # registers history-based controllers
    return len(run_job(spec, controller, out))


def run(specs: Sequence[SequenceSpec], controllers: Sequence[str], root: Path,
        workers: int = 4) -> dict[str, Any]:
    root.mkdir(parents=True, exist_ok=True)
    jobs = [(s, c, job_path(root, s, c)) for s in specs for c in controllers]
    finished = 0
    failed: list[dict[str, str]] = []
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(_run, j): j for j in jobs}
        for future in as_completed(futures):
            try:
                finished += future.result()
            except Exception as error:   # reported; the job resumes on a rerun
                spec, controller, _ = futures[future]
                failed.append({"sequence": spec.id, "controller": controller,
                               "error": f"{type(error).__name__}: {error}"})
    return {"jobs": len(jobs), "cycles": finished, "failed_jobs": failed,
            "declared_cycles": sum(len(s.cycles) for s in specs) * len(controllers)}


def records(root: Path) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for path in sorted(root.glob("*.jsonl")):
        out.extend(read_records(path))
    return out
