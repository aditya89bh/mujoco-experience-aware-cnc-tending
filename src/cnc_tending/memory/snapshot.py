"""Observation snapshots recorded before and after a recovery action.

A snapshot is built only from the ``RecoveryContext`` the policy itself
receives (controller-visible observation, measured safety context,
observed symptoms, the failed stage and its report), so recording can
never store more than a policy may see. Injected objects carry
identifying geometry names in contact reports (``fault_obstacle`` ...);
these are replaced by ``unknown_object`` so text cannot reveal the
scenario.
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from typing import Any

from cnc_tending.recovery.classification import classify
from cnc_tending.recovery.context import RecoveryContext
from cnc_tending.recovery.safety import SafetyContext
from cnc_tending.tending.observations import Observation

_INJECTED_NAME = re.compile(r"fault_[a-z_]+")


def sanitise(text: str) -> str:
    return _INJECTED_NAME.sub("unknown_object", text)


@dataclass(frozen=True)
class SymptomRecord:
    kind: str
    source: str
    measurements: tuple[tuple[str, float], ...] = ()


@dataclass(frozen=True)
class ObservationSnapshot:
    # task
    stage: str
    failure_reason: str
    symptoms: tuple[SymptomRecord, ...]
    time_s: float
    # robot
    arm_q: tuple[float, ...]
    tcp_position_m: tuple[float, float, float]
    tcp_yaw_rad: float
    # workpiece
    part_shape: str
    part_extents_m: tuple[float, float, float]
    part_position_m: tuple[float, float, float]
    part_yaw_rad: float
    part_tilt_rad: float
    part_supports: tuple[str, ...]
    part_control: str
    # gripper and contacts
    finger_forces_n: tuple[float, float]
    finger_separation_m: float
    robot_contacts: int
    # fixture and machine
    jaw_forces_n: tuple[float, float]
    vise_state: str
    seated: bool
    part_on_fixture_base: bool
    door_position_m: float
    machine_state: str
    robot_in_machine: bool
    seating_error_m: float = 0.0
    machined_s: float = 0.0
    condition: str = ""             # the controller's own observed-condition class

    @property
    def symptom_kinds(self) -> tuple[str, ...]:
        return tuple(sorted({s.kind for s in self.symptoms}))

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> ObservationSnapshot:
        data = dict(raw)
        data["symptoms"] = tuple(
            SymptomRecord(str(s["kind"]), str(s["source"]),
                          tuple((str(k), float(v)) for k, v in s["measurements"]))
            for s in data["symptoms"])
        for name in ("arm_q", "tcp_position_m", "part_extents_m", "part_position_m",
                     "part_supports", "finger_forces_n", "jaw_forces_n"):
            data[name] = tuple(data[name])
        return cls(**data)


def snapshot(context: RecoveryContext) -> ObservationSnapshot:
    """The controller-visible state when recovery is about to decide."""
    obs: Observation = context.observation
    safety = context.safety
    symptoms = tuple(
        SymptomRecord(s.kind.value, sanitise(s.source),
                      tuple(sorted((k, round(float(v), 6))
                                   for k, v in s.measurements.items())))
        for s in context.symptoms)
    return ObservationSnapshot(
        stage=context.stage,
        failure_reason=sanitise(context.failure_reason),
        symptoms=symptoms,
        time_s=obs.time_s,
        arm_q=obs.arm_q,
        tcp_position_m=obs.tcp_position_m,
        tcp_yaw_rad=obs.tcp_yaw_rad,
        part_shape=obs.part_shape,
        part_extents_m=obs.part_extents_m,
        part_position_m=obs.part_position_m,
        part_yaw_rad=obs.part_yaw_rad,
        part_tilt_rad=obs.part_tilt_rad,
        part_supports=obs.part_supports,
        part_control="unknown" if safety is None else safety.part_control.value,
        finger_forces_n=obs.finger_forces_n,
        finger_separation_m=obs.finger_separation_m,
        robot_contacts=0 if safety is None else len(safety.robot_contacts),
        jaw_forces_n=obs.jaw_forces_n,
        vise_state=obs.vise_state,
        seated=False if safety is None else safety.seated,
        part_on_fixture_base=obs.part_on_fixture_base,
        door_position_m=obs.door_position_m,
        machine_state=obs.machine_state,
        robot_in_machine=False if safety is None else bool(safety.robot_in_machine),
        seating_error_m=obs.seating_error_m,
        machined_s=obs.machined_s,
        condition="" if safety is None or not context.stage else classify(
            context, safety).value,
    )


def after_action(stage: str, observation: Observation,
                 safety: SafetyContext) -> ObservationSnapshot:
    """The controller-visible state once a recovery action has finished."""
    return snapshot(RecoveryContext(stage, "", (), observation, (), 0, 0.0, safety))


def _wrap(angle: float) -> float:
    return math.atan2(math.sin(angle), math.cos(angle))


@dataclass(frozen=True)
class StateChange:
    """What a recovery action measurably changed."""

    part_moved_m: float
    part_turned_rad: float
    tcp_moved_m: float
    grip_force_change_n: float
    supports_gained: tuple[str, ...]
    supports_lost: tuple[str, ...]
    part_control: tuple[str, str]
    seated: tuple[bool, bool]
    machine_state: tuple[str, str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def compare(before: ObservationSnapshot, after: ObservationSnapshot) -> StateChange:
    return StateChange(
        part_moved_m=round(math.dist(before.part_position_m, after.part_position_m), 6),
        part_turned_rad=round(_wrap(after.part_yaw_rad - before.part_yaw_rad), 6),
        tcp_moved_m=round(math.dist(before.tcp_position_m, after.tcp_position_m), 6),
        grip_force_change_n=round(min(after.finger_forces_n)
                                  - min(before.finger_forces_n), 3),
        supports_gained=tuple(sorted(set(after.part_supports)
                                     - set(before.part_supports))),
        supports_lost=tuple(sorted(set(before.part_supports)
                                   - set(after.part_supports))),
        part_control=(before.part_control, after.part_control),
        seated=(before.seated, after.seated),
        machine_state=(before.machine_state, after.machine_state),
    )
