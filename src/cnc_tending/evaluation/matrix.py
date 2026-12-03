"""Phase 7 evaluation matrices (items 13-15).

A matrix expands into *configurations* (the independent units) and
*episodes* (one per configuration and controller). Seeds are drawn
without replacement from the group's reserved range, shuffled by the
matrix seed, so the expansion is deterministic and the two groups never
share a seed.
"""

from __future__ import annotations

import json
import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from cnc_tending.environment.io import load_config
from cnc_tending.evaluation.controllers import CONTROLLERS
from cnc_tending.evaluation.seeds import GROUP_SEEDS, PREFLIGHT_SEEDS
from cnc_tending.strategy.variations import PhysicalVariation, sample, with_fixture

MATRIX_VERSION = "phase7-matrix/1"


@dataclass(frozen=True)
class Configuration:
    run: str
    group: str
    index: int
    part: str
    seed: int
    variation: PhysicalVariation
    failure_id: str = ""
    severity: str = ""
    options: tuple[tuple[str, str], ...] = field(default=())

    @property
    def id(self) -> str:
        failure = f"{self.failure_id}-{self.severity}" if self.failure_id else "normal"
        return f"{self.group}{self.index:03d}|{self.part}|{self.seed}|{failure}"


@dataclass(frozen=True)
class Episode:
    configuration: Configuration
    controller: str

    @property
    def key(self) -> str:
        return f"{self.configuration.run}|{self.configuration.id}|{self.controller}"


def _variation(part: str, seed: int, matrix: dict[str, Any],
               experiments: Path) -> PhysicalVariation:
    variation = PhysicalVariation.none()
    if matrix.get("vary_part"):
        dims = load_config(experiments / f"{part}.json").workpiece.dimensions_m
        variation = sample(seed, dims)
    if matrix.get("vary_fixture"):
        variation = with_fixture(variation, seed)
    return variation


def configurations(matrix: dict[str, Any], experiments: Path = Path("experiments")
                   ) -> list[Configuration]:
    group = matrix["group"]
    low, high = matrix["seed_range"]
    allowed = PREFLIGHT_SEEDS if group == "P" else GROUP_SEEDS[group]
    seeds = list(range(low, high))
    if not set(seeds) <= set(allowed):
        raise ValueError(f"group {group} seeds must lie in {allowed}")
    random.Random(matrix["seed"]).shuffle(seeds)
    pool = iter(seeds)
    cells: list[tuple[str, str, str]] = []      # (part, failure, severity)
    if "scenarios" not in matrix:
        n = matrix["configurations_per_part"]
        cells = [(p, "", "") for _ in range(n) for p in matrix["parts"]]
    else:
        subs = matrix.get("substitutions", {})
        cells = [(subs.get(p, {}).get(f, p), f, s) for f in matrix["scenarios"]
                 for s in matrix["severities"] for p in matrix["parts"]]
    out = []
    for index, (part, failure, severity) in enumerate(cells):
        seed = next(pool)
        options = tuple(sorted(matrix.get("options", {}).get(failure, {}).items()))
        out.append(Configuration(matrix["run"], group, index, part, seed,
                                 _variation(part, seed, matrix, experiments),
                                 failure, severity, options))
    return out


def load(path: Path) -> tuple[dict[str, Any], list[Configuration], list[Episode]]:
    matrix = json.loads(path.read_text())
    unknown = set(matrix["controllers"]) - set(CONTROLLERS)
    if unknown:
        raise ValueError(f"unknown controllers {sorted(unknown)}")
    found = configurations(matrix)
    episodes = [Episode(c, name) for c in found for name in matrix["controllers"]]
    keys = [e.key for e in episodes]
    if len(keys) != len(set(keys)):
        raise ValueError("matrix repeats an episode")
    return matrix, found, episodes


def _spread(values: list[float]) -> dict[str, float]:
    ordered = sorted(values)
    n = len(ordered)
    return {"min": round(ordered[0], 5), "median": round(ordered[n // 2], 5),
            "max": round(ordered[-1], 5)}


def balance(configs: list[Configuration]) -> dict[str, Any]:
    """Item 15: how the configurations divide between workpieces, failure
    scenarios and severities, and the spread of each physical variation
    per workpiece. Descriptive only; nothing is re-drawn from it."""
    out: dict[str, Any] = {"configurations": len(configs), "parts": {},
                           "scenarios": {}, "severities": {}, "variation": {}}
    for c in configs:
        out["parts"][c.part] = out["parts"].get(c.part, 0) + 1
        if c.failure_id:
            row = out["scenarios"].setdefault(c.failure_id, {})
            row[c.part] = row.get(c.part, 0) + 1
            out["severities"][c.severity] = out["severities"].get(c.severity, 0) + 1
    for part in sorted(out["parts"]):
        found = [c.variation for c in configs if c.part == part]
        if all(v == PhysicalVariation.none() for v in found):
            out["variation"][part] = "nominal"
            continue
        out["variation"][part] = {
            "mass_kg": _spread([v.mass_kg or 0.0 for v in found]),
            "friction": _spread([v.friction or 0.0 for v in found]),
            "com_offset_norm_m": _spread([sum(x * x for x in v.com_offset_m) ** 0.5
                                          for v in found]),
            "yaw_deg": _spread([v.yaw_deg for v in found]),
            "fixture_offset_norm_m": _spread(
                [sum(x * x for x in v.fixture_offset_m) ** 0.5 for v in found]),
            "jaw_friction": _spread([v.jaw_friction or 0.0 for v in found])}
    return out
