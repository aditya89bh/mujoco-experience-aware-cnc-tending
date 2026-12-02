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
from cnc_tending.recovery.grasp import yaw_period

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


def symmetric_yaw(yaw_rad: float, shape: str) -> tuple[float, float] | None:
    """The yaw as a point on the unit circle after removing the part's
    symmetry: a billet turned 90 degrees looks the same, so its yaw is
    encoded at four times the angle; a cylinder has no observable yaw
    (None); the irregular part repeats only every full turn."""
    period = yaw_period(shape)
    if period is None:
        return None
    scale = 2 * math.pi / period
    return math.sin(scale * yaw_rad), math.cos(scale * yaw_rad)


def workpiece_features(snapshot: ObservationSnapshot, out: _Builder) -> None:
    """Part type, size, pose (symmetry-reduced yaw), and pose relative to
    the gripper; the part's relation to the fixture is in the fixture
    features."""
    shape = snapshot.part_shape
    for axis, value in zip("xyz", snapshot.part_extents_m, strict=True):
        out.add(f"part.extent_{axis}_m", value)
    for axis, value in zip("xyz", snapshot.part_position_m, strict=True):
        out.add(f"part.{axis}_m", value)
    yaw = symmetric_yaw(snapshot.part_yaw_rad, shape) if shape else None
    out.add("part.yaw_sin", None if yaw is None else yaw[0])
    out.add("part.yaw_cos", None if yaw is None else yaw[1])
    out.add("part.tilt_rad", snapshot.part_tilt_rad)
    for axis, part, tcp in zip("xyz", snapshot.part_position_m,
                               snapshot.tcp_position_m, strict=True):
        out.add(f"part.rel_tcp_{axis}_m", part - tcp)
    relative = symmetric_yaw(snapshot.part_yaw_rad - snapshot.tcp_yaw_rad,
                             shape) if shape else None
    out.add("part.rel_tcp_yaw_sin", None if relative is None else relative[0])
    out.add("part.rel_tcp_yaw_cos", None if relative is None else relative[1])
    out.add("part.on_fixture_base", float(snapshot.part_on_fixture_base))
    out.categories["part_shape"] = shape or "unknown"
    out.categories["part_control"] = snapshot.part_control
    out.categories["part_supports"] = ",".join(sorted(snapshot.part_supports)) or "none"


GRIPPER_FORCE_N = 20.0    # the validated gripper force


def contact_features(snapshot: ObservationSnapshot, out: _Builder) -> None:
    """Finger contact and forces, opening, measured slip and push, and a
    grasp-stability index (the weaker finger's force as a fraction of the
    commanded force)."""
    left, right = snapshot.finger_forces_n
    out.add("grasp.left_contact", float(left > 0.0))
    out.add("grasp.right_contact", float(right > 0.0))
    out.add("grasp.left_force_n", left)
    out.add("grasp.right_force_n", right)
    out.add("grasp.separation_m", snapshot.finger_separation_m)
    held = left > 0.0 and right > 0.0
    narrow = min(snapshot.part_extents_m[0], snapshot.part_extents_m[1])
    out.add("grasp.width_error_m",
            snapshot.finger_separation_m - narrow if held else None)
    out.add("grasp.stability", min(1.0, min(left, right) / GRIPPER_FORCE_N))
    out.add("grasp.slip_m", _symptom_max(snapshot, "slip_m"))
    out.add("grasp.pushed_m", _symptom_max(snapshot, "pushed_m"))
    out.add("contact.robot_contacts", float(snapshot.robot_contacts))
    out.add("contact.depth_m", _symptom_max(snapshot, "depth_m"))


VISE_RATED_N = 200.0      # the vise's rated force, not any actual capability


def machine_features(snapshot: ObservationSnapshot, out: _Builder) -> None:
    """Door, vise and jaw forces (relative to the rated force), the
    machine's seating measurement, readiness and machining progress."""
    movable, fixed = snapshot.jaw_forces_n
    out.add("machine.door_position_m", snapshot.door_position_m)
    out.add("fixture.movable_jaw_n", movable)
    out.add("fixture.fixed_jaw_n", fixed)
    out.add("fixture.clamp_fraction", min(movable, fixed) / VISE_RATED_N)
    out.add("fixture.seating_error_m", snapshot.seating_error_m)
    out.add("fixture.seated", float(snapshot.seated))
    out.add("machine.machined_s", snapshot.machined_s)
    out.add("machine.robot_inside", float(snapshot.robot_in_machine))
    out.categories["machine_state"] = snapshot.machine_state
    out.categories["vise_state"] = snapshot.vise_state


def extract(snapshot: ObservationSnapshot) -> FeatureVector:
    out = _Builder()
    robot_features(snapshot, out)
    workpiece_features(snapshot, out)
    contact_features(snapshot, out)
    machine_features(snapshot, out)
    return out.build()
