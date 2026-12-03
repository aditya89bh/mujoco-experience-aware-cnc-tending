"""Retrieve strategy experience by the exact action parameters (item 25).

Evidence about an option is the set of earlier experiences at the same
choice point, for the same part shape, whose executed parameters equal the
option's parameters. Matching is by parameters, not by option name: a name
may be re-used for different parameters, and the same parameters may be
offered under another name.

Each experience is weighted by how similar its decision context is to the
current one. Only controller-visible measurements are compared; mass,
friction and centre of mass are never recorded or available. The features
compared at each choice point are those measured by then:

- grip: the part's measured extents and position, and the fixture position;
- carry and insertion: the same, plus the measured grasp (lift slip,
  finger force, in-hand position), the part's tilt from level and the
  number of grasp closures so far.

Each feature is divided by a fixed scale (about the measurement resolution
that matters for that feature), and the weight is ``exp(-d^2 / 2)``. An
experience farther than ``MAX_DISTANCE`` (weight below about 0.05) is not
evidence.

Outdated experience (item 27) is never evidence. Every experience carries
the versions of the cell, options, parameters and validation that executed
it. One recorded under any other version than the running one is set
aside and counted (``split_current``), because the same parameters may
have meant a different motion then. This is the Phase 6B lesson.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

from cnc_tending.memory.v3.experience import StrategyExperience
from cnc_tending.strategy.parameters import ActionOption

RETRIEVAL_VERSION = "strategy-retrieval/2"
VERSION_KEYS = ("cell", "options", "parameters", "validation")
MAX_DISTANCE = 2.45

COMMON_SCALES: dict[str, float] = {
    "extent_x_m": 0.003, "extent_y_m": 0.003, "extent_z_m": 0.003,
    "part_x_m": 0.01, "part_y_m": 0.01,
    "fixture_x_m": 0.005, "fixture_jaw_y_m": 0.005,
}
HELD_SCALES: dict[str, float] = {
    "lift_slip_m": 0.0005, "finger_force_n": 4.0,
    "in_hand_x_m": 0.004, "in_hand_z_m": 0.004,
    "part_tilt_rad": math.radians(1.0), "grasp_closures": 0.5,
}


def scales(choice: str) -> dict[str, float]:
    if choice == "grip":
        return dict(COMMON_SCALES)
    return {**COMMON_SCALES, **HELD_SCALES}


def is_current(e: StrategyExperience, current: dict[str, str]) -> bool:
    return all(e.versions.get(k) == current.get(k) for k in VERSION_KEYS)


def split_current(experiences: Iterable[StrategyExperience],
                  current: dict[str, str]
                  ) -> tuple[list[StrategyExperience], list[StrategyExperience]]:
    """(usable, outdated) for the running implementation ``current``."""
    usable: list[StrategyExperience] = []
    outdated: list[StrategyExperience] = []
    for e in experiences:
        (usable if is_current(e, current) else outdated).append(e)
    return usable, outdated


def parameter_key(option: ActionOption) -> tuple[tuple[str, float], ...]:
    """The option's exact parameters (rounded to 1e-9 against float noise)."""
    return tuple(sorted((k, round(float(v), 9))
                        for k, v in option.parameters.as_dict().items()))


def distance(choice: str, a: dict[str, Any], b: dict[str, Any]) -> float:
    """Scaled distance between two decision contexts; features missing
    from either side are skipped (and an empty comparison is infinite)."""
    total, used = 0.0, 0
    for key, scale in scales(choice).items():
        x, y = a.get(key), b.get(key)
        if x is None or y is None:
            continue
        x, y = float(x), float(y)
        if not (math.isfinite(x) and math.isfinite(y)):
            continue
        total += ((x - y) / scale) ** 2
        used += 1
    return math.sqrt(total) if used else math.inf


def weight(d: float) -> float:
    return math.exp(-0.5 * d * d) if d <= MAX_DISTANCE else 0.0


@dataclass(frozen=True)
class Neighbour:
    experience: StrategyExperience
    distance: float
    weight: float


def retrieve(experiences: Iterable[StrategyExperience], choice: str,
             option: ActionOption, context: dict[str, Any]
             ) -> list[Neighbour]:
    """Experiences of exactly ``option``'s parameters at ``choice`` for the
    same part shape, nearest first, each with its similarity weight."""
    key = parameter_key(option)
    shape = context.get("shape")
    found = []
    for e in experiences:
        if e.choice != choice or e.context.get("shape") != shape:
            continue
        if parameter_key(e.option) != key:
            continue
        d = distance(choice, context, e.context)
        w = weight(d)
        if w > 0.0:
            found.append(Neighbour(e, d, w))
    return sorted(found, key=lambda n: n.distance)


def retrieve_all(experiences: Sequence[StrategyExperience], choice: str,
                 offered: Sequence[ActionOption], context: dict[str, Any]
                 ) -> dict[str, list[Neighbour]]:
    """Evidence per offered option name."""
    return {o.name: retrieve(experiences, choice, o, context) for o in offered}
