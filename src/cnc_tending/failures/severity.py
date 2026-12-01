"""Scenario severity as explicit physical parameters with units and bounds.

Severity levels are named per scenario but always resolve to concrete
physical quantities (metres, degrees, newtons, seconds, fractions). A
"high" displacement and a "high" force are not treated as equivalent; only
the per-scenario parameter values carry meaning.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType

from cnc_tending.failures.taxonomy import FailureId


class Severity(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


@dataclass(frozen=True)
class ParameterSpec:
    name: str
    unit: str
    lower: float
    upper: float
    description: str

    def validate(self, value: float) -> float:
        if isinstance(value, bool) or not isinstance(value, (int, float)) \
                or not math.isfinite(value):
            raise ValueError(f"{self.name} must be a finite number")
        if not self.lower <= value <= self.upper:
            raise ValueError(f"{self.name}={value} {self.unit} outside "
                             f"[{self.lower}, {self.upper}]")
        return float(value)


def _p(name: str, unit: str, lower: float, upper: float, text: str) -> ParameterSpec:
    return ParameterSpec(name, unit, lower, upper, text)


DIRECTION = _p("direction_deg", "deg", 0.0, 360.0, "horizontal direction, world frame")
DURATION = _p("duration_s", "s", 0.01, 5.0, "how long a force is applied")

PARAMETERS: Mapping[FailureId, tuple[ParameterSpec, ...]] = MappingProxyType({
    FailureId.F01: (_p("displacement_m", "m", 0.0, 0.05, "part offset on the tray"),
                    DIRECTION),
    FailureId.F02: (_p("yaw_deg", "deg", -90.0, 90.0, "part rotation about z"),),
    FailureId.F03: (_p("displacement_m", "m", 0.0, 0.08, "tray and part offset"),
                    DIRECTION),
    FailureId.F04: (_p("displacement_m", "m", 0.0, 0.03, "vise offset from the "
                       "position the controller expects"), DIRECTION),
    FailureId.F05: (_p("force_n", "N", 0.0, 100.0, "push on the part while the "
                       "gripper descends"), DIRECTION, DURATION),
    FailureId.F06: (_p("force_n", "N", 0.0, 150.0, "downward pull on the held part"),
                    DURATION),
    FailureId.F07: (_p("friction", "1", 0.05, 1.0, "sliding friction coefficient "
                       "of the part"),),
    FailureId.F08: (_p("half_size_m", "m", 0.005, 0.08, "obstacle half-width"),),
    FailureId.F09: (_p("debris_height_m", "m", 0.0005, 0.01, "debris thickness "
                       "on the fixture base"),),
    FailureId.F10: (_p("torque_nm", "N m", 0.0, 5.0, "twist about the vertical "
                       "axis on the held part"), DURATION),
    FailureId.F11: (_p("force_fraction", "1", 0.05, 1.0, "delivered / commanded "
                       "clamp force"),),
    FailureId.F12: (_p("force_n", "N", 0.0, 300.0, "lateral push along the jaws "
                       "while the vise closes"), DURATION),
    FailureId.F13: (_p("blocked_at_m", "m", 0.02, 0.46, "door travel at which an "
                       "object blocks it"),),
    FailureId.F14: (_p("force_n", "N", 0.0, 150.0, "external force magnitude"),
                    DIRECTION, DURATION),
    FailureId.F15: (_p("not_ready_s", "s", 0.0, 1000.0, "how long the readiness "
                       "fault persists"),),
    FailureId.F16: (_p("pause_s", "s", 0.0, 1000.0, "how long machining is "
                       "interrupted; beyond the stop limit it faults"),),
})

SEVERITY_LEVELS: Mapping[FailureId, Mapping[Severity, Mapping[str, float]]] = \
    MappingProxyType({
        FailureId.F01: {Severity.LOW: {"displacement_m": 0.005},
                        Severity.MEDIUM: {"displacement_m": 0.015},
                        Severity.HIGH: {"displacement_m": 0.03}},
        FailureId.F02: {Severity.LOW: {"yaw_deg": 5.0},
                        Severity.MEDIUM: {"yaw_deg": 15.0},
                        Severity.HIGH: {"yaw_deg": 45.0}},
        FailureId.F03: {Severity.LOW: {"displacement_m": 0.01},
                        Severity.MEDIUM: {"displacement_m": 0.03},
                        Severity.HIGH: {"displacement_m": 0.06}},
        FailureId.F04: {Severity.LOW: {"displacement_m": 0.002},
                        Severity.MEDIUM: {"displacement_m": 0.006},
                        Severity.HIGH: {"displacement_m": 0.015}},
        # Calibrated on the free part (0.25 kg, friction 0.8 on the tray):
        # a 0.1 s push moves the billet about 1, 14 and 33 mm and the
        # cylinder about 7, 24 and 114 mm. The first levels (3/10/30 N)
        # all threw the part off the tray (31-190 mm) and did not grade.
        FailureId.F05: {Severity.LOW: {"force_n": 2.0, "duration_s": 0.1},
                        Severity.MEDIUM: {"force_n": 2.5, "duration_s": 0.1},
                        Severity.HIGH: {"force_n": 3.0, "duration_s": 0.1}},
        FailureId.F06: {Severity.LOW: {"force_n": 10.0, "duration_s": 0.5},
                        Severity.MEDIUM: {"force_n": 30.0, "duration_s": 0.5},
                        Severity.HIGH: {"force_n": 60.0, "duration_s": 0.5}},
        FailureId.F07: {Severity.LOW: {"friction": 0.5},
                        Severity.MEDIUM: {"friction": 0.3},
                        Severity.HIGH: {"friction": 0.12}},
        # A cube on the machine bed under the entry path; the held part
        # passes about 0.13 m above the bed. The first levels (1, 3, 6 cm)
        # could not reach the path. Now: 5 cm clear, a 1 cm near miss, and
        # 3 cm into the path.
        FailureId.F08: {Severity.LOW: {"half_size_m": 0.04},
                        Severity.MEDIUM: {"half_size_m": 0.06},
                        Severity.HIGH: {"half_size_m": 0.08}},
        FailureId.F09: {Severity.LOW: {"debris_height_m": 0.001},
                        Severity.MEDIUM: {"debris_height_m": 0.003},
                        Severity.HIGH: {"debris_height_m": 0.006}},
        FailureId.F10: {Severity.LOW: {"torque_nm": 0.1, "duration_s": 0.2},
                        Severity.MEDIUM: {"torque_nm": 0.4, "duration_s": 0.2},
                        Severity.HIGH: {"torque_nm": 1.5, "duration_s": 0.2}},
        FailureId.F11: {Severity.LOW: {"force_fraction": 0.85},
                        Severity.MEDIUM: {"force_fraction": 0.5},
                        Severity.HIGH: {"force_fraction": 0.15}},
        # On the free part resting on the base, 1 N for 0.3 s is absorbed,
        # 2-40 N all slide it 5-6 mm before the jaw grips (the first levels,
        # 10 and 40 N, were indistinguishable) and 150 N throws it 32 mm.
        FailureId.F12: {Severity.LOW: {"force_n": 1.0, "duration_s": 0.3},
                        Severity.MEDIUM: {"force_n": 2.0, "duration_s": 0.3},
                        Severity.HIGH: {"force_n": 150.0, "duration_s": 0.3}},
        FailureId.F13: {Severity.LOW: {"blocked_at_m": 0.40},
                        Severity.MEDIUM: {"blocked_at_m": 0.25},
                        Severity.HIGH: {"blocked_at_m": 0.08}},
        FailureId.F14: {Severity.LOW: {"force_n": 5.0, "duration_s": 0.2},
                        Severity.MEDIUM: {"force_n": 20.0, "duration_s": 0.2},
                        Severity.HIGH: {"force_n": 60.0, "duration_s": 0.2}},
        FailureId.F15: {Severity.LOW: {"not_ready_s": 0.5},
                        Severity.MEDIUM: {"not_ready_s": 5.0},
                        Severity.HIGH: {"not_ready_s": 1000.0}},
        FailureId.F16: {Severity.LOW: {"pause_s": 0.5},
                        Severity.MEDIUM: {"pause_s": 3.0},
                        Severity.HIGH: {"pause_s": 1000.0}},
    })


def specs(fid: FailureId) -> dict[str, ParameterSpec]:
    return {spec.name: spec for spec in PARAMETERS[fid]}


def validate_parameters(fid: FailureId,
                        values: Mapping[str, float]) -> dict[str, float]:
    """Check names, units-by-name and bounds; missing optional values are absent.

    A parameter not listed for the scenario is rejected; every listed
    parameter except direction (sampled when absent) and duration (a
    scenario default) is required.
    """
    known = specs(fid)
    unknown = set(values) - set(known)
    if unknown:
        raise ValueError(f"{fid.value}: unknown parameters {sorted(unknown)}")
    required = {n for n in known if n not in ("direction_deg", "duration_s")}
    missing = required - set(values)
    if missing:
        raise ValueError(f"{fid.value}: missing parameters {sorted(missing)}")
    return {name: known[name].validate(value) for name, value in values.items()}


def severity_parameters(fid: FailureId, severity: Severity | str) -> dict[str, float]:
    return validate_parameters(fid, SEVERITY_LEVELS[fid][Severity(severity)])
