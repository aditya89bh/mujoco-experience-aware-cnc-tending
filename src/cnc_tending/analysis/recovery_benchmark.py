"""Paired recovery benchmark: the fixed and the reactive controller on
identical episodes (pre-declared in ``experiments/benchmark_recovery.json``).
"""

from __future__ import annotations

import json
import math
import statistics
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import replace
from itertools import product
from pathlib import Path
from typing import Any

from cnc_tending.failures.benchmark import FailureEpisodeSpec, run_episode
from cnc_tending.failures.benchmark import load_matrix as load_failure_matrix
from cnc_tending.failures.severity import Severity
from cnc_tending.failures.taxonomy import FailureId


def set_specs(name: str, definition: dict[str, Any], matrix: dict[str, Any]
              ) -> list[tuple[str, FailureEpisodeSpec]]:
    """The conditions of one evaluation set (controller not yet chosen)."""
    if "matrix" in definition:
        _, historical = load_failure_matrix(Path(definition["matrix"]))
        return [(name, spec) for spec in historical]
    options = {k: tuple(sorted(v.items()))
               for k, v in matrix.get("options", {}).items()}
    machining_s = float(matrix.get("machining_s", 5.0))
    experiments = str(matrix.get("experiments", "experiments"))
    substitutions = definition.get("substitutions", {})
    specs: list[tuple[str, FailureEpisodeSpec]] = []
    for failure, severity, (seed, part) in product(
            definition["scenarios"], definition["severities"],
            definition["seed_parts"]):
        part = substitutions.get(part, {}).get(failure, part)
        specs.append((name, FailureEpisodeSpec(
            FailureId(failure).value, Severity(severity).value, part, int(seed),
            machining_s, experiments, options.get(failure, ()))))
    specs += [(name, FailureEpisodeSpec("", "", part, int(seed), machining_s,
                                        experiments))
              for seed, part in definition.get("controls", [])]
    return specs


def recovery_specs(matrix: dict[str, Any]) -> list[tuple[str, FailureEpisodeSpec]]:
    """Every (set, episode) of the matrix, once per controller."""
    conditions = [item for name, definition in matrix["sets"].items()
                  for item in set_specs(name, definition, matrix)]
    return [(name, replace(spec, controller=controller))
            for controller in matrix["controllers"] for name, spec in conditions]


def load_recovery_matrix(path: Path) -> tuple[dict[str, Any],
                                              list[tuple[str, FailureEpisodeSpec]]]:
    matrix = json.loads(path.read_text())
    return matrix, recovery_specs(matrix)


def episode_key(name: str, spec: FailureEpisodeSpec) -> str:
    return "|".join((name, spec.controller, spec.failure_id or "control",
                     spec.severity or "-", spec.part, str(spec.seed)))


def _run(item: tuple[str, FailureEpisodeSpec]) -> dict[str, Any]:
    name, spec = item
    record = run_episode(spec)
    return {"key": episode_key(name, spec), "set": name, **record}


def load_records(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def run_paired(specs: list[tuple[str, FailureEpisodeSpec]], out: Path,
               workers: int = 1) -> list[dict[str, Any]]:
    """Run every episode not already recorded in ``out`` (JSON lines,
    appended as each finishes, so an interrupted run resumes without
    duplicating or omitting episodes) and return all records."""
    done = {r["key"] for r in load_records(out)}
    todo = [item for item in specs if episode_key(*item) not in done]
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("a") as stream:
        if workers <= 1:
            for item in todo:
                stream.write(json.dumps(_run(item), default=str) + "\n")
                stream.flush()
        else:
            with ProcessPoolExecutor(max_workers=workers) as pool:
                for future in as_completed([pool.submit(_run, i) for i in todo]):
                    stream.write(json.dumps(future.result(), default=str) + "\n")
                    stream.flush()
    records = load_records(out)
    keys = [r["key"] for r in records]
    if len(keys) != len(set(keys)):
        raise RuntimeError("duplicate episodes in the checkpoint file")
    missing = {episode_key(*item) for item in specs} - set(keys)
    if missing:
        raise RuntimeError(f"{len(missing)} declared episodes missing")
    return records


def pair(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Fixed and reactive records of each condition side by side, with the
    exposure each controller actually got (activation is recorded, not
    assumed: a different trajectory can change whether or when a
    stage- or event-triggered disturbance fires)."""
    by_condition: dict[str, dict[str, dict[str, Any]]] = {}
    for record in records:
        parts = record["key"].split("|")
        condition = "|".join([parts[0]] + parts[2:])
        by_condition.setdefault(condition, {})[parts[1]] = record
    pairs = []
    for condition, sides in sorted(by_condition.items()):
        fixed, reactive = sides.get("fixed"), sides.get("reactive")
        if fixed is None or reactive is None:
            continue

        def activation(r: dict[str, Any]) -> float | None:
            evaluation = r.get("evaluation")
            return evaluation["injection"]["activation_time_s"] if evaluation else None

        a, b = activation(fixed), activation(reactive)
        pairs.append({"condition": condition, "fixed": fixed, "reactive": reactive,
                      "exposure_differs": (a is None) != (b is None) or (
                          a is not None and b is not None and abs(a - b) > 1e-6)})
    return pairs


# --- analysis -------------------------------------------------------------------
Z95 = 1.959963984540054


def wilson(k: int, n: int) -> dict[str, float]:
    """Proportion with its Wilson score 95 % interval."""
    if n == 0:
        return {"k": 0, "n": 0, "rate": float("nan"), "low": float("nan"),
                "high": float("nan")}
    p = k / n
    denominator = 1 + Z95 ** 2 / n
    centre = (p + Z95 ** 2 / (2 * n)) / denominator
    half = Z95 * math.sqrt(p * (1 - p) / n + Z95 ** 2 / (4 * n * n)) / denominator
    return {"k": k, "n": n, "rate": p, "low": max(0.0, centre - half),
            "high": min(1.0, centre + half)}


def mcnemar_exact(b: int, c: int) -> float:
    """Two-sided exact McNemar p-value for discordant pair counts b and c."""
    n = b + c
    if n == 0:
        return 1.0
    tail = float(sum(math.comb(n, i) for i in range(min(b, c) + 1))) / float(2 ** n)
    return min(1.0, 2 * tail)


def _injected(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [r for r in records if r.get("evaluation")]


def controller_summary(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Measures for one controller's records. Denominators are explicit:
    injected episodes unless stated otherwise."""
    injected = _injected(records)
    controls = [r for r in records if not r.get("evaluation")]
    n = len(injected)
    ev = [r["evaluation"] for r in injected]
    verdicts = Counter(e["verdict"] for e in ev)
    activated = sum(e["injection"]["activation_time_s"] is not None for e in ev)
    harmed = [e for e in ev if e["verdict"] in ("recovered", "detected", "missed")]
    attempted = [e for e in ev if e["recovery_actions"] > 0]
    completed = sum(r["terminal"]["category"] == "completed" for r in injected)
    escalated = [r for r in injected if r["evaluation"]["escalation"]]
    nominal = [r["cycle_time_s"] for r in controls if r["success"]]
    base = statistics.fmean(nominal) if nominal else float("nan")
    recovered_times = [r["cycle_time_s"] for r in injected
                       if r["evaluation"]["verdict"] == "recovered"]
    return {
        "episodes": n,
        "activated": activated,
        "verdicts": dict(verdicts),
        "manufacturing_completed": wilson(completed, n),
        "recovery_attempted": wilson(len(attempted), len(harmed)),  # of harmed
        "recovery_succeeded": wilson(verdicts["recovered"], len(attempted)),
        "safe_escalation": wilson(sum(r["terminal"]["category"] == "safe_stop"
                                      for r in escalated), n),
        "unsafe_termination": wilson(sum(r["terminal"]["category"] == "unsafe_stop"
                                         for r in injected), n),
        "escalation_categories": dict(Counter(r["evaluation"]["escalation"]
                                              for r in escalated)),
        "dropped_parts": sum(bool(r["dropped"]) for r in injected),
        "unintended_contact_episodes": sum(bool(r["unintended_contacts"])
                                           for r in injected),
        "interlock_refusals": sum("interlock:" in r["reason"] for r in injected),
        "false_alarms": sum(e["false_alarms"] for e in ev),
        "spurious_symptoms": sum(e["spurious_symptoms"] for e in ev),
        "recovery_actions": sum(e["recovery_actions"] for e in ev),
        "recovery_actions_verified": sum(e["recovery_verified"] for e in ev),
        "recovery_rejections": sum(e["recovery_rejected"] for e in ev),
        "detection_latency_s": _stats([e["detection_latency_s"] for e in ev
                                       if e["detection_latency_s"] is not None]),
        "nominal_controls": wilson(sum(r["success"] for r in controls), len(controls)),
        "nominal_cycle_s": base,
        "added_cycle_s_when_recovered": _stats([t - base for t in recovered_times]),
    }


def _stats(values: list[float]) -> dict[str, float]:
    if not values:
        return {}
    return {"mean": statistics.fmean(values), "min": min(values),
            "max": max(values), "n": float(len(values))}


def breakdown(records: list[dict[str, Any]], field: str) -> dict[str, Any]:
    groups: dict[str, list[dict[str, Any]]] = {}
    for r in _injected(records):
        groups.setdefault(str(r["spec"][field]), []).append(r)
    return {k: {"completed": wilson(sum(r["terminal"]["category"] == "completed"
                                        for r in v), len(v)),
                "verdicts": dict(Counter(r["evaluation"]["verdict"] for r in v))}
            for k, v in sorted(groups.items())}


def analyse(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Per set: each controller's measures, breakdowns, and the paired
    comparison of manufacturing completion."""
    result: dict[str, Any] = {}
    for name in sorted({r["set"] for r in records}):
        subset = [r for r in records if r["set"] == name]
        pairs = [p for p in pair(subset) if p["fixed"].get("evaluation")]
        done = [(p["fixed"]["terminal"]["category"] == "completed",
                 p["reactive"]["terminal"]["category"] == "completed") for p in pairs]
        b = sum(f and not r for f, r in done)
        c = sum(r and not f for f, r in done)
        result[name] = {
            "controllers": {
                mode: {"summary": controller_summary(
                           [r for r in subset if r["spec"]["controller"] == mode]),
                       "by_scenario": breakdown([r for r in subset if
                                                 r["spec"]["controller"] == mode],
                                                "failure_id"),
                       "by_severity": breakdown([r for r in subset if
                                                 r["spec"]["controller"] == mode],
                                                "severity"),
                       "by_part": breakdown([r for r in subset if
                                             r["spec"]["controller"] == mode], "part")}
                for mode in ("fixed", "reactive")},
            "paired_completion": {
                "pairs": len(done), "both": sum(f and r for f, r in done),
                "fixed_only": b, "reactive_only": c,
                "neither": sum(not f and not r for f, r in done),
                "mcnemar_exact_p": mcnemar_exact(b, c),
                "exposure_differs": sum(p["exposure_differs"] for p in pairs)},
        }
    return result
