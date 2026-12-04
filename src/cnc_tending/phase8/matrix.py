"""Phase 8 evaluation matrices.

A matrix (``experiments/phase8_*.json``) declares the configurations of one
experiment, the conditions every configuration is run under and the
controllers. Seeds are drawn without replacement from the experiment's
seed block, shuffled by the matrix seed, so the expansion is
deterministic and experiments never share a seed. Every condition of a
configuration uses the same seed and physical variation, so conditions
and controllers are both paired by configuration.

Fields:

- ``run``, ``seed``, ``partition`` and ``block`` (an evaluation block of
  ``phase8.partitions``, or "" for a development partition);
- ``parts`` and ``units_per_part``; ``vary_part`` and ``vary_fixture``;
- ``conditions``: a list of condition dictionaries, each with any of
  ``observation``, ``failures`` (a list of [id, severity, timing]),
  ``wear`` (a dictionary) and ``layout``;
- ``failure_sets`` (optional): per-unit failure plans cycled over the
  units of each part, for experiments whose units carry failures;
- ``controllers``.
"""

from __future__ import annotations

import json
import random
from dataclasses import replace
from pathlib import Path
from typing import Any

from cnc_tending.environment.io import load_config
from cnc_tending.phase8 import controllers as registry
from cnc_tending.phase8.partitions import require, seeds
from cnc_tending.phase8.runner import SUBSTITUTIONS, Configuration, Episode, part_path
from cnc_tending.strategy.variations import PhysicalVariation, sample, with_fixture

MATRIX_VERSION = "phase8-matrix/1"


def variation(part: str, seed: int, matrix: dict[str, Any]) -> PhysicalVariation:
    found = PhysicalVariation.none()
    if matrix.get("vary_part", True):
        dims = load_config(part_path(part)).workpiece.dimensions_m
        found = sample(seed, dims)
    if not matrix.get("vary_yaw", True):
        # the part lies square on the tray (item 19 supplementary grip
        # collection): every other sampled property is kept
        found = replace(found, yaw_deg=0.0)
    if matrix.get("vary_fixture", True):
        found = with_fixture(found, seed)
    return found


def _failures(value: Any) -> tuple[tuple[str, str, str], ...]:
    return tuple((str(f), str(s), str(t)) for f, s, t in (value or []))


def _condition_failures(condition: dict[str, Any],
                        unit: tuple[tuple[str, str, str], ...]
                        ) -> tuple[tuple[str, str, str], ...]:
    """A condition's failures: its own list, or taken from the unit's
    failure set (``"from_set": "all"`` for the whole set, or the index of
    one failure, which then runs alone at its default timing)."""
    if "failures" in condition:
        return _failures(condition["failures"])
    pick = condition.get("from_set", "all")
    if pick == "all":
        return unit
    f, s, _ = unit[int(pick)]
    return ((f, s, "default"),)


def configurations(matrix: dict[str, Any]) -> list[Configuration]:
    partition, block = matrix["partition"], matrix.get("block", "")
    pool = list(seeds(partition, block))
    random.Random(matrix["seed"]).shuffle(pool)
    draw = iter(pool[matrix.get("offset", 0):])
    sets = matrix.get("failure_sets", [[]])
    out = []
    index = 0
    for unit in range(matrix["units_per_part"]):
        for part in matrix["parts"]:
            seed = next(draw)
            require(seed, partition, block)
            unit_failures = _failures(sets[unit % len(sets)])
            used = part          # Phase 7's substitutions (runner.SUBSTITUTIONS)
            for f in unit_failures:
                used = SUBSTITUTIONS.get(part, {}).get(f[0], used)
            varied = variation(used, seed, matrix)
            for condition in matrix.get("conditions", [{}]):
                failures = _condition_failures(condition, unit_failures)
                out.append(Configuration(
                    matrix["run"], block or partition, index, used, seed, varied,
                    observation=condition.get("observation", "accurate"),
                    failures=failures,
                    wear=tuple(sorted((k, float(v)) for k, v in
                                      condition.get("wear", {}).items())),
                    layout=condition.get("layout", "standard")))
            index += 1
    return out


def load(path: Path) -> tuple[dict[str, Any], list[Configuration], list[Episode]]:
    matrix = json.loads(path.read_text())
    for name in matrix["controllers"]:
        registry.get(name)
    found = configurations(matrix)
    episodes = [Episode(c, name) for c in found for name in matrix["controllers"]]
    keys = [e.key for e in episodes]
    if len(keys) != len(set(keys)):
        raise ValueError(f"{path}: the matrix repeats an episode")
    return matrix, found, episodes
