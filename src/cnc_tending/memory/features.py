"""Physical context features for similarity.

Features are extracted from an ``ObservationSnapshot`` only, so the
features of a stored experience and of the current query are computed
the same way from the same controller-visible quantities. Each feature
has SI units (metres, radians, newtons, seconds) and a validity flag: a
quantity that was not observed is marked invalid rather than imputed.
Categorical context (stage, part shape, machine state ...) is kept
apart from numerical features.

Deliberately not included: the full simulator state, velocities (not in
the observation; the direction of motion at the moment of failure is
therefore not available), and part mass (not measured by the cell).
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, field

from cnc_tending.memory.snapshot import ObservationSnapshot

FEATURE_VERSION = "features/1"


@dataclass(frozen=True)
class FeatureVector:
    values: Mapping[str, float]
    valid: Mapping[str, bool]
    categories: Mapping[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if set(self.values) != set(self.valid):
            raise ValueError("every feature needs a validity flag")
        if any(not math.isfinite(v) for v in self.values.values()):
            raise ValueError("feature values must be finite")

    def get(self, name: str) -> float | None:
        return self.values[name] if self.valid.get(name) else None


class _Builder:
    def __init__(self) -> None:
        self.values: dict[str, float] = {}
        self.valid: dict[str, bool] = {}
        self.categories: dict[str, str] = {}

    def add(self, name: str, value: float | None) -> None:
        ok = value is not None and math.isfinite(value)
        self.values[name] = round(float(value), 9) if ok and value is not None else 0.0
        self.valid[name] = ok

    def build(self) -> FeatureVector:
        return FeatureVector(dict(self.values), dict(self.valid), dict(self.categories))


def _symptom_max(snapshot: ObservationSnapshot, key: str) -> float | None:
    found = [value for s in snapshot.symptoms for k, value in s.measurements
             if k == key]
    return max(found) if found else None


def robot_features(snapshot: ObservationSnapshot, out: _Builder) -> None:
    """Arm joints, TCP position and heading, tracking error, task stage."""
    for i, q in enumerate(snapshot.arm_q):
        out.add(f"robot.q{i}_rad", q)
    for axis, value in zip("xyz", snapshot.tcp_position_m, strict=True):
        out.add(f"robot.tcp_{axis}_m", value)
    out.add("robot.tcp_yaw_sin", math.sin(snapshot.tcp_yaw_rad))
    out.add("robot.tcp_yaw_cos", math.cos(snapshot.tcp_yaw_rad))
    out.add("robot.tracking_error_m", _symptom_max(snapshot, "max_tracking_error_m"))
    out.categories["stage"] = snapshot.stage


def extract(snapshot: ObservationSnapshot) -> FeatureVector:
    out = _Builder()
    robot_features(snapshot, out)
    return out.build()
