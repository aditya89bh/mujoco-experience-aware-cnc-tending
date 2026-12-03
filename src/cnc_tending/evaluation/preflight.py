"""Item 54: preflight checks on Phase 6 development seeds.

Runs before the evaluation, on ``experiments/phase7_preflight/*.json``
(never on evaluation seeds), and checks that

- every controller ran, with the frozen code fingerprint;
- the memory controllers consulted the frozen store, the others did not,
  and the store was unchanged before and after;
- every record follows the schema;
- an interrupted run resumed without losing or repeating an episode;
- every measure in ``evaluation.metrics`` computes on real records, and
  the paired outcome ordering agrees with the Phase 6C implementation.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

from cnc_tending.evaluation import metrics, runner
from cnc_tending.evaluation.controllers import CONTROLLERS
from cnc_tending.evaluation.fingerprints import controller_fingerprint
from cnc_tending.evaluation.matrix import load
from cnc_tending.evaluation.schema import validate

MEASURES = (metrics.completion_metrics, metrics.time_metrics,
            metrics.recovery_time_metrics, metrics.attempt_metrics,
            metrics.grip_metrics, metrics.transport_metrics,
            metrics.insertion_metrics, metrics.safety_metrics,
            metrics.memory_metrics, metrics.overhead_metrics)


def check(runs: Sequence[tuple[Path, Path]], interrupted_at: int | None = None
          ) -> dict[str, Any]:
    """``runs``: (matrix, records) pairs. ``interrupted_at``: how many
    records the first run held when it was killed."""
    from cnc_tending.analysis.strategy_pilot import compare_outcomes

    problems: list[str] = []
    records: list[dict[str, Any]] = []
    for matrix_path, out in runs:
        _, _, episodes = load(matrix_path)
        found = runner.read_records(out)
        state = runner.completeness(episodes, found)
        for key in ("missing", "duplicates", "undeclared"):
            if state[key]:
                problems.append(f"{out.name}: {len(state[key])} {key}")
        records += found
    names = {r["controller"] for r in records}
    if names != set(CONTROLLERS):
        problems.append(f"controllers run: {sorted(names)}")
    for r in records:
        if validate(r):
            problems.append(f"{r['key']}: {validate(r)}")
        if r["controller_fingerprint"] != controller_fingerprint(r["controller"]):
            problems.append(f"{r['key']}: fingerprint")
        uses_memory = bool(CONTROLLERS[r["controller"]].store)
        if not r.get("exception") and uses_memory != any(
                metrics.decision_kind(e["reason"]) != "no memory"
                for e in r.get("memory", [])):
            problems.append(f"{r['key']}: store use does not match the controller")
        for measure in MEASURES:
            measure(r)
        a = metrics.attempt_metrics(r)
        if a["attempts"] != runner.recovery_attempts(r.get("recovery_events", [])):
            problems.append(f"{r['key']}: attempt count")
    by: dict[str, dict[str, dict[str, Any]]] = {}
    for r in records:
        by.setdefault(r["configuration"], {})[r["controller"]] = r
    pairs = 0
    for group in by.values():
        hybrid, tuned = group.get("memory-hybrid-v3"), group.get("tuned-v3")
        if hybrid and tuned:
            pairs += 1
            assert compare_outcomes(hybrid, tuned)
    store = runner.check_store("preflight")
    return {"records": len(records), "controllers": sorted(names), "pairs": pairs,
            "interrupted_at": interrupted_at, "store": store["fingerprint"],
            "summary": metrics.summarise(records, metrics.completion_metrics),
            "problems": problems, "passed": not problems}
