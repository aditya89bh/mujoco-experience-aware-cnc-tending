"""Paired recovery benchmark: the fixed and the reactive controller on
identical episodes (pre-declared in ``experiments/benchmark_recovery.json``).
"""

from __future__ import annotations

import json
from dataclasses import replace
from itertools import product
from pathlib import Path
from typing import Any

from cnc_tending.failures.benchmark import FailureEpisodeSpec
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
