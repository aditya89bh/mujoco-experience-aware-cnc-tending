"""Action parameters: one representation for the ways of performing a step.

Three choice points, each with a parameter record and declared limits:

- ``GripParameters`` (acquisition): where and how the fingers take the
  part. ``offset_m`` moves the grasp centre along the part's horizontal
  axis perpendicular to the closing direction; ``depth_m`` is how far
  below the top face the fingertips engage; ``tilt_deg`` leans the wrist
  toward the machine door; ``closing`` orders the two mirrored closing
  directions (0 or +1: +x first, as today; -1: -x first). The approach
  takes the first direction that plans.
- ``CarryParameters`` (carrying a held part): TCP speed and acceleration
  limits for every held motion.
- ``InsertionParameters`` (machine loading): the height of the above-seat
  waypoint, the door waypoint's distance from the machine, the height at
  which the part is aligned over the jaws, and the speed limit of the
  final descent onto the fixture.

Defaults reproduce the validated Phase 3 cycle exactly. Limits bound what
may ever be proposed; whether a particular value is feasible for a
particular part and pose is checked separately (``strategy.validation``).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, fields
from typing import Any, ClassVar

from cnc_tending.manipulation.grasping import GraspSettings
from cnc_tending.manipulation.trajectory import HELD_LIMITS
from cnc_tending.tending.cnc import APPROACH_HEIGHT_M, DOOR_VIA_Y, GRASP_TILT_DEG

PARAMETERS_VERSION = "parameters/3"


@dataclass(frozen=True)
class Limit:
    low: float
    high: float
    unit: str

    def contains(self, value: float) -> bool:
        return self.low - 1e-12 <= value <= self.high + 1e-12


class Parameters:
    """Shared behaviour of the three parameter records."""

    choice: ClassVar[str]
    LIMITS: ClassVar[dict[str, Limit]]

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)  # type: ignore[call-overload,no-any-return]

    def violations(self) -> list[str]:
        out = []
        for name, limit in self.LIMITS.items():
            value = float(getattr(self, name))
            if not limit.contains(value):
                out.append(f"{name}={value:g} outside [{limit.low:g}, "
                           f"{limit.high:g}] {limit.unit}")
        return out

    def label(self) -> str:
        parts = [f"{f.name}={getattr(self, f.name):g}"
                 for f in fields(self)]  # type: ignore[arg-type]
        return f"{self.choice}(" + ",".join(parts) + ")"


@dataclass(frozen=True)
class GripParameters(Parameters):
    offset_m: float = 0.0
    depth_m: float = GraspSettings().engagement_m
    tilt_deg: float = GRASP_TILT_DEG
    closing: int = 0                 # -1 prefers the mirrored direction
    yaw_deg: float = 0.0             # grasp turned about the vertical

    choice: ClassVar[str] = "grip"
    # Offset: the 18 mm finger pads must stay on a face at least 50 mm
    # wide, so +-20 mm is the most any part allows. Depth: the pads are
    # about 18 mm tall; deeper than 25 mm the hand body reaches the top
    # face, shallower than 8 mm the pads barely overlap it. Tilt: the
    # reachability study found vise loading feasible near 30 degrees.
    LIMITS: ClassVar[dict[str, Limit]] = {
        "offset_m": Limit(-0.02, 0.02, "m"),
        "depth_m": Limit(0.008, 0.025, "m"),
        "tilt_deg": Limit(20.0, 40.0, "deg"),
        "closing": Limit(-1, 1, ""),
        # A turn of the grasp about the vertical, to close across the faces
        # of a part lying turned: the square billet repeats every 90
        # degrees, so 45 is the most any part needs.
        "yaw_deg": Limit(-45.0, 45.0, "deg"),
    }


@dataclass(frozen=True)
class CarryParameters(Parameters):
    speed_m_s: float = HELD_LIMITS.max_tcp_speed_m_s
    acceleration_m_s2: float = HELD_LIMITS.max_tcp_acceleration_m_s2

    choice: ClassVar[str] = "carry"
    # Never above the free-arm limits (0.5 m/s, 2 m/s^2); the lower bound
    # is the careful recovery carry (half the validated limits).
    LIMITS: ClassVar[dict[str, Limit]] = {
        "speed_m_s": Limit(0.075, 0.5, "m/s"),
        "acceleration_m_s2": Limit(0.25, 2.0, "m/s^2"),
    }


@dataclass(frozen=True)
class InsertionParameters(Parameters):
    approach_height_m: float = APPROACH_HEIGHT_M
    door_via_y_m: float = DOOR_VIA_Y
    align_height_m: float = 0.0     # 0: align at the entry height (as today)
    descent_speed_m_s: float = HELD_LIMITS.max_tcp_speed_m_s
    entry_lateral_m: float = 0.0    # door waypoint shifted along x (approach direction)
    descent_angle_deg: float = 0.0  # final descent tilted from vertical
    settle_s: float = 0.0           # staged descent: hold, re-measure, re-plan

    choice: ClassVar[str] = "insertion"
    # Approach height: the recovery re-entry study used 5-10 cm raises above
    # the 10 cm nominal; the roof bounds it. Door waypoint: inside the
    # robot's reach in front of the door opening, at most 6 cm either side
    # of the seat line (the opening is 30 cm wide and the arm and part need
    # clearance). Alignment height: 0 or 1-8 cm above the seated height.
    # Descent no faster than carrying, and tilted at most 25 degrees so the
    # fingers stay clear of the fixed jaw. A staged descent holds at most
    # 0.5 s before re-measuring.
    LIMITS: ClassVar[dict[str, Limit]] = {
        "approach_height_m": Limit(0.05, 0.20, "m"),
        "door_via_y_m": Limit(-0.50, -0.36, "m"),
        "align_height_m": Limit(0.0, 0.08, "m"),
        "descent_speed_m_s": Limit(0.02, 0.25, "m/s"),
        "entry_lateral_m": Limit(-0.06, 0.06, "m"),
        "descent_angle_deg": Limit(0.0, 25.0, "deg"),
        "settle_s": Limit(0.0, 0.5, "s"),
    }


ParameterSet = GripParameters | CarryParameters | InsertionParameters
NOMINAL: dict[str, ParameterSet] = {"grip": GripParameters(),
                                    "carry": CarryParameters(),
                                    "insertion": InsertionParameters()}
CHOICES = tuple(NOMINAL)
_CLASSES: dict[str, type[Any]] = {"grip": GripParameters, "carry": CarryParameters,
                                  "insertion": InsertionParameters}


def from_dict(choice: str, values: dict[str, Any]) -> ParameterSet:
    cls = _CLASSES[choice]
    names = {f.name for f in fields(cls)}
    unknown = set(values) - names
    if unknown:
        raise ValueError(f"unknown {choice} parameters: {sorted(unknown)}")
    result: ParameterSet = cls(**values)
    return result


@dataclass(frozen=True)
class ActionOption:
    """One way of performing a choice point, with a short stable name."""

    name: str
    parameters: ParameterSet

    @property
    def choice(self) -> str:
        return self.parameters.choice

    def to_dict(self) -> dict[str, Any]:
        return {"choice": self.choice, "name": self.name,
                "parameters": self.parameters.as_dict()}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ActionOption:
        return cls(data["name"], from_dict(data["choice"], dict(data["parameters"])))
