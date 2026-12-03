"""Relative physical-state representation (representation/2).

Applied after the stage selection of ``memory.v2.features``:

- **Seating relative to its tolerance.** The machine's seating error is
  replaced by ``fixture.seating_excess = log1p(error / tolerance)`` with
  the machine's own position tolerance (``SeatingTolerance.position_m``,
  2 mm). An error within tolerance stays below log 2 = 0.69; a part
  centimetres away saturates (1 cm -> 1.8, 5 cm -> 3.3) instead of
  dominating every distance, as the linear 2 mm scale did (item 04:
  spread 40 scales, 60 % of all distance).
- **Redundant and never-observed features removed.** The individual jaw
  forces repeat the clamp fraction; contact depth was never observed in
  the population corpus.
- Absolute part and arm coordinates are already excluded by the stage
  selection; only poses relative to the gripper remain.

Scales are fixed and physical, as in version 1; this module uses no data.
"""

from __future__ import annotations

import math

from cnc_tending.memory.features import FeatureVector, extract
from cnc_tending.memory.normalization import NormalisedVector, physical_scale
from cnc_tending.memory.snapshot import ObservationSnapshot
from cnc_tending.memory.v2.features import select
from cnc_tending.tending.cnc import SeatingTolerance

REPRESENTATION_VERSION = "representation/2"
SEATING_TOLERANCE_M = SeatingTolerance().position_m
DROPPED = frozenset({"contact.depth_m", "fixture.movable_jaw_n", "fixture.fixed_jaw_n"})
SCALES_V2 = {"fixture.seating_excess": 1.0}


def seating_excess(error_m: float) -> float:
    return math.log1p(max(error_m, 0.0) / SEATING_TOLERANCE_M)


def relative(features: FeatureVector) -> FeatureVector:
    values, valid = {}, {}
    for name, value in features.values.items():
        if name in DROPPED:
            continue
        if name == "fixture.seating_error_m":
            values["fixture.seating_excess"] = round(seating_excess(value), 9)
            valid["fixture.seating_excess"] = features.valid[name]
            continue
        values[name], valid[name] = value, features.valid[name]
    return FeatureVector(values, valid, dict(features.categories))


def represent(snapshot: ObservationSnapshot) -> FeatureVector:
    return relative(select(extract(snapshot), snapshot.stage))


def scale_v2(name: str) -> float:
    return SCALES_V2.get(name) or physical_scale(name)


def normalise_v2(features: FeatureVector,
                 scales: dict[str, float] | None = None) -> NormalisedVector:
    chosen = scales or {}
    return NormalisedVector(
        {n: v / (chosen.get(n) or scale_v2(n)) for n, v in features.values.items()},
        dict(features.valid), dict(features.categories))
