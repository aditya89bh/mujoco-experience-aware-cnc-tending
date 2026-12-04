"""Item 44: re-execute recorded episodes and compare them with the records.

``check`` draws a fixed sample of a matrix's episodes (seeded, so the
sample does not depend on any outcome), runs each again with the frozen
code into a scratch file, and compares the fields that make up a result:
outcome, terminal verdict, failed stage, drop, cycle time, recovery
actions and every decision's choice. Wall-clock fields are not compared.
Degradation sequences are not sampled here (a cycle depends on the job's
earlier records); rerunning a job with ``cnc-phase8 sequences`` into an
empty directory reproduces it whole. Analysis only: records are read,
never rewritten.
"""

from __future__ import annotations

import random
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from cnc_tending.evaluation.runner import read_records
from cnc_tending.phase8 import matrix as matrices
from cnc_tending.phase8 import runner

FIELDS = ("success", "failed_stage", "reason", "dropped", "cycle_time_s",
          "recovery_attempts", "exception")


def signature(record: Mapping[str, Any]) -> dict[str, Any]:
    out = {k: record.get(k) for k in FIELDS}
    out["category"] = (record.get("terminal") or {}).get("category")
    out["decisions"] = [(d.get("choice"), (d.get("chosen") or {}).get("name"))
                        for d in record.get("decisions", [])]
    out["recovery"] = [(e.get("stage"), e.get("action"))
                       for e in record.get("recovery_events", [])]
    return out


def differences(a: Mapping[str, Any], b: Mapping[str, Any]) -> list[str]:
    sa, sb = signature(a), signature(b)
    return [f"{k}: {sa[k]!r} != {sb[k]!r}" for k in sa if sa[k] != sb[k]]


def check(matrix: Path, results: Path, sample: int, scratch: Path,
          seed: int = 20261204, workers: int = 4) -> dict[str, Any]:
    _, _, episodes = matrices.load(matrix)
    chosen = sorted(random.Random(seed).sample(range(len(episodes)),
                                               min(sample, len(episodes))))
    todo = [episodes[i] for i in chosen]
    if scratch.exists():
        scratch.unlink()
    runner.run(todo, scratch, workers)
    original = {r["key"]: r for r in read_records(results)}
    again = {r["key"]: r for r in read_records(scratch)}
    found = {e.key: differences(original[e.key], again[e.key]) for e in todo}
    return {"matrix": str(matrix), "sample": len(todo), "seed": seed,
            "identical": sum(1 for d in found.values() if not d),
            "differing": {k: d for k, d in found.items() if d}}
