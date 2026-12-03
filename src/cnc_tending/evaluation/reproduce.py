"""Item 59: re-run a sample fixed in the protocol (section 8) and compare.

The sample was chosen before any result: the first configuration of each
workpiece in Group A and the first configuration of each severity in
Group B, for all five controllers (30 episodes). It is not chosen by
outcome. The re-runs go to their own file; the original records are
never touched.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from cnc_tending.evaluation import runner
from cnc_tending.evaluation.matrix import Episode


def sample(episodes: Sequence[Episode]) -> list[Episode]:
    first: dict[tuple[str, str], int] = {}
    for e in episodes:
        c = e.configuration
        key = (c.group, c.part if c.group == "A" else c.severity)
        first[key] = min(first.get(key, c.index), c.index)
    chosen = {(g, i) for (g, _), i in first.items()}
    return [e for e in episodes if (e.configuration.group, e.configuration.index)
            in chosen]


def essentials(r: Mapping[str, Any]) -> dict[str, Any]:
    """What must be identical: outcome, timing, recovery, starting state,
    decisions, memory choices and failure activation (wall time and the
    selector's wall time are not expected to repeat)."""
    return {"exception": r.get("exception"), "success": r.get("success"),
            "failed_stage": r.get("failed_stage"),
            "cycle_time_s": r.get("cycle_time_s"),
            "recovery_attempts": r.get("recovery_attempts"),
            "recovery": [(e.get("stage"), e.get("variant"),
                          (e.get("result") or {}).get("status"))
                         for e in r.get("recovery_events", [])],
            "initial_state": r.get("initial_state"),
            "decisions": [(d.get("choice"), d.get("chosen", {}).get("name"))
                          for d in r.get("decisions", [])],
            "memory": [(e.get("choice"), e.get("chosen"), e.get("changed"))
                       for e in r.get("memory", [])],
            "activation": r.get("activation"), "dropped": r.get("dropped"),
            "terminal": (r.get("terminal") or {}).get("category")}


def compare(originals: Sequence[Mapping[str, Any]],
            again: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    recorded = {r["key"]: r for r in originals}
    rows = []
    for r in again:
        a, b = essentials(recorded[r["key"]]), essentials(r)
        rows.append({"key": r["key"], "identical": a == b,
                     "differences": sorted(k for k in a if a[k] != b[k])})
    return {"episodes": len(rows), "identical": sum(r["identical"] for r in rows),
            "rows": rows}


def reproduce(episodes: Sequence[Episode], originals: Path, out: Path,
              workers: int = 4) -> dict[str, Any]:
    chosen = sample(episodes)
    if out.resolve() == originals.resolve():
        raise ValueError("re-runs must not be written over the original records")
    runner.run(chosen, out, workers=workers)
    return compare(runner.read_records(originals), runner.read_records(out))
