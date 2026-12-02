"""Failure benchmark runner: one injected (or nominal control) episode per
matrix entry, run in parallel worker processes and scored by the evaluator.

Every episode builds its own model from the experiment configuration,
resets it with the episode seed, attaches the planned injection (none for
a nominal control), runs the unchanged tending cycle and evaluates the
result against ground truth. Every episode is recorded, whatever its
outcome.
"""

from __future__ import annotations

import json
import statistics
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass, replace
from itertools import product
from pathlib import Path
from typing import Any

import mujoco

from cnc_tending.environment.builder import build_model
from cnc_tending.environment.io import load_config
from cnc_tending.environment.reset import reset
from cnc_tending.failures.configuration import FailureScenarioConfig
from cnc_tending.failures.engine import FailureInjector, run_injected_cycle
from cnc_tending.failures.evaluation import evaluate
from cnc_tending.failures.scenarios import plan
from cnc_tending.failures.severity import Severity
from cnc_tending.failures.taxonomy import FailureId
from cnc_tending.recovery.controller import controller
from cnc_tending.recovery.stopping import terminal_verdict
from cnc_tending.tending.cycle import new_cell, run_cycle


@dataclass(frozen=True)
class FailureEpisodeSpec:
    """One benchmark episode. ``failure_id`` empty means a nominal control."""

    failure_id: str
    severity: str
    part: str
    seed: int
    machining_s: float = 5.0
    experiments: str = "experiments"
    options: tuple[tuple[str, str], ...] = ()
    controller: str = "fixed"   # "fixed" (no recovery) or "reactive"

    @property
    def nominal(self) -> bool:
        return not self.failure_id


def run_episode(spec: FailureEpisodeSpec) -> dict[str, Any]:
    """Run and score one episode; returns a JSON-ready record."""
    config = replace(load_config(Path(spec.experiments) / f"{spec.part}.json"),
                     seed=spec.seed)
    model = build_model(config)
    data = mujoco.MjData(model)
    reset(model, data)
    cell = new_cell(model, data, spec.machining_s)
    start = time.perf_counter()
    # Both controllers share the environment, scenarios, observations,
    # primitives, safety checks and success criteria; the fixed controller
    # has no recovery handler at all.
    recovery = controller(spec.controller)
    if spec.nominal:
        episode = run_cycle(cell, spec.part, spec.seed, recovery=recovery)
        evaluation: dict[str, Any] | None = None
    else:
        failure = FailureScenarioConfig(FailureId(spec.failure_id),
                                        Severity(spec.severity),
                                        options=dict(spec.options))
        injector = FailureInjector([plan(failure, spec.part)])
        episode, log = run_injected_cycle(cell, spec.part, spec.seed, injector,
                                          recovery)
        evaluation = evaluate(episode, log, terminal_verdict(cell, episode)).to_dict()
    return {"spec": asdict(spec), "wall_time_s": time.perf_counter() - start,
            "success": episode.success, "failed_stage": episode.failed_stage,
            "reason": episode.reason, "cycle_time_s": episode.cycle_time_s,
            "dropped": episode.dropped,
            "unintended_contacts": list(episode.unintended_contacts),
            "resumed_from": list(episode.resumed_from),
            "recovery_events": episode.recovery_events,
            "terminal": terminal_verdict(cell, episode).to_dict(),
            "evaluation": evaluation}


def run_matrix(specs: list[FailureEpisodeSpec], workers: int = 1
               ) -> list[dict[str, Any]]:
    if workers <= 1:
        return [run_episode(spec) for spec in specs]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(run_episode, specs))


def matrix_specs(matrix: dict[str, Any]) -> list[FailureEpisodeSpec]:
    """Expand a matrix: every scenario x severity x part x seed, then the
    nominal controls (part x control seed)."""
    machining_s = float(matrix.get("machining_s", 5.0))
    experiments = str(matrix.get("experiments", "experiments"))
    options = {k: tuple(sorted(v.items()))
               for k, v in matrix.get("options", {}).items()}
    specs = [FailureEpisodeSpec(FailureId(f).value, Severity(s).value, part, seed,
                                machining_s, experiments, options.get(f, ()))
             for f, s, part, seed in product(matrix["scenarios"],
                                             matrix["severities"], matrix["parts"],
                                             matrix["seeds"])]
    specs += [FailureEpisodeSpec("", "", part, seed, machining_s, experiments)
              for part, seed in product(matrix["parts"], matrix["control_seeds"])]
    return specs


def load_matrix(path: Path) -> tuple[dict[str, Any], list[FailureEpisodeSpec]]:
    matrix = json.loads(path.read_text())
    return matrix, matrix_specs(matrix)


def _stats(values: list[float]) -> dict[str, float]:
    if not values:
        return {}
    return {"mean": statistics.fmean(values), "min": min(values),
            "max": max(values), "n": float(len(values))}


def summarise(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Benchmark metrics over episode records (see ``run_episode``)."""
    controls = [r for r in records if not r["spec"]["failure_id"]]
    injected = [r for r in records if r["spec"]["failure_id"]]
    cells: dict[str, dict[str, Any]] = {}
    for r in injected:
        key = f"{r['spec']['failure_id']}/{r['spec']['severity']}"
        cells.setdefault(key, {"episodes": 0, "verdicts": Counter(),
                               "latencies": [], "first_symptoms": Counter(),
                               "failed_stages": Counter(), "activated": 0,
                               "false_alarms": 0, "unsafe": 0})
        cell = cells[key]
        evaluation = r["evaluation"]
        cell["episodes"] += 1
        cell["verdicts"][evaluation["verdict"]] += 1
        cell["activated"] += evaluation["injection"]["activation_time_s"] is not None
        cell["false_alarms"] += evaluation["false_alarms"]
        cell["unsafe"] += not evaluation["safe_termination"]
        if evaluation["detection_latency_s"] is not None:
            cell["latencies"].append(evaluation["detection_latency_s"])
        if evaluation["detection"]["first_kind"]:
            cell["first_symptoms"][evaluation["detection"]["first_kind"]] += 1
        if r["failed_stage"]:
            cell["failed_stages"][r["failed_stage"]] += 1
    by_cell = {key: {"episodes": c["episodes"], "activated": c["activated"],
                     "verdicts": dict(c["verdicts"]),
                     "detection_latency_s": _stats(c["latencies"]),
                     "first_symptoms": dict(c["first_symptoms"]),
                     "failed_stages": dict(c["failed_stages"]),
                     "false_alarms": c["false_alarms"], "unsafe": c["unsafe"]}
               for key, c in sorted(cells.items())}
    verdicts = Counter(r["evaluation"]["verdict"] for r in injected)
    stopped = verdicts["detected"] + verdicts["missed"]
    latencies = [r["evaluation"]["detection_latency_s"] for r in injected
                 if r["evaluation"]["detection_latency_s"] is not None]
    return {
        "episodes": len(records),
        "injected": len(injected),
        "activated": sum(r["evaluation"]["injection"]["activation_time_s"]
                         is not None for r in injected),
        "verdicts": dict(verdicts),
        "detection_rate_of_harmful": (verdicts["detected"] / stopped
                                      if stopped else None),
        "detection_latency_s": _stats(latencies),
        "false_alarms": sum(r["evaluation"]["false_alarms"] for r in injected),
        # Symptoms in an episode that succeeded are spurious evidence too,
        # even after activation.
        "tolerated_with_symptoms": sum(
            r["evaluation"]["verdict"] == "tolerated"
            and bool(r["evaluation"]["detection"].get("symptoms"))
            for r in injected),
        "unsafe_terminations": sum(not r["evaluation"]["safe_termination"]
                                   for r in injected),
        "nominal_controls": {"episodes": len(controls),
                             "succeeded": sum(r["success"] for r in controls)},
        "by_scenario_severity": by_cell,
        "wall_time_s": _stats([r["wall_time_s"] for r in records]),
    }


def write_results(path: Path, matrix: dict[str, Any],
                  records: list[dict[str, Any]]) -> dict[str, Any]:
    summary = summarise(records)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"matrix": matrix,
                                "mujoco_version": mujoco.__version__,
                                "summary": summary, "episodes": records},
                               indent=1, default=str))
    return summary
