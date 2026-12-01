"""Controller-observable failure symptoms.

A Symptom is something the cell can measure or report during nominal
operation (forces, separations, poses, tracking, contacts, door, vise and
machine state, timeouts). It names what was observed, never which failure
was injected: a symptom is evidence, not a diagnosis.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from enum import StrEnum


class SymptomKind(StrEnum):
    PART_NOT_FOUND = "part_not_found"
    GRASP_FORCE_LOW = "grasp_force_low"
    FINGER_CONTACT_MISSING = "finger_contact_missing"
    FINGER_SEPARATION_INVALID = "finger_separation_invalid"
    PART_PUSHED = "part_pushed"
    LIFT_FAILED = "lift_failed"
    IN_HAND_SLIP = "in_hand_slip"
    GRASP_LOST = "grasp_lost"
    POSE_ERROR = "pose_error"
    ORIENTATION_ERROR = "orientation_error"
    SUPPORT_MISSING = "support_missing"
    TRACKING_ERROR = "tracking_error"
    UNEXPECTED_CONTACT = "unexpected_contact"
    PLANNING_FAILED = "planning_failed"
    DOOR_OBSTRUCTED = "door_obstructed"
    DOOR_POSITION = "door_position"
    VISE_STATE = "vise_state"
    CLAMP_FORCE_LOW = "clamp_force_low"
    MACHINE_REJECTED = "machine_rejected"
    MACHINE_FAULT = "machine_fault"
    TIMEOUT = "timeout"


@dataclass(frozen=True)
class Symptom:
    kind: SymptomKind
    time_s: float
    source: str  # the stage or step that observed it
    message: str
    measurements: dict[str, float] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.kind, SymptomKind):
            raise ValueError("unknown symptom kind")
        if not math.isfinite(self.time_s) or self.time_s < 0:
            raise ValueError("symptom time must be finite and non-negative")
        if any(not math.isfinite(v) for v in self.measurements.values()):
            raise ValueError("symptom measurements must be finite")

    def to_dict(self) -> dict[str, object]:
        return {"kind": self.kind.value, "time_s": self.time_s, "source": self.source,
                "message": self.message, "measurements": dict(self.measurements)}

    @classmethod
    def from_dict(cls, raw: dict[str, object]) -> Symptom:
        allowed = {"kind", "time_s", "source", "message", "measurements"}
        if set(raw) - allowed:
            raise ValueError(f"unknown symptom fields {sorted(set(raw) - allowed)}")
        measurements = raw.get("measurements", {})
        time_s = raw["time_s"]
        if not isinstance(measurements, dict) or not isinstance(time_s, (int, float)):
            raise ValueError("invalid symptom record")
        return cls(SymptomKind(str(raw["kind"])), float(time_s), str(raw["source"]),
                   str(raw["message"]),
                   {str(k): float(v) for k, v in measurements.items()})
