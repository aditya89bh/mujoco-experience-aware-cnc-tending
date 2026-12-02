"""Paired recovery benchmark: the fixed and the reactive controller on
identical episodes (pre-declared in ``experiments/benchmark_recovery.json``).
"""

from __future__ import annotations

import json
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
