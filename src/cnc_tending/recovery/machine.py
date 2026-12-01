"""Machine and door recovery.

Machine conditions are judged from the machine's own measurements and
status signals (jaw contact forces against the vise's rating, seating,
door position, readiness and hold signals), never from the actuator
limits or anything an injection set.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from cnc_tending.fixtures.vise import ViseState, fixture_contact_forces
from cnc_tending.machine.controller import MachineState
from cnc_tending.recovery.actions import RecoveryAction
from cnc_tending.recovery.context import RecoveryContext
from cnc_tending.tending.cnc import CncCell

REQUIRED_CLAMP_FRACTION = 0.9   # the robot's clamp check: 90 % of the rating


class ClampCondition(StrEnum):
    ADEQUATE = "adequate"            # both jaws at >= 90 % of the rating
    WEAK = "weak"                    # clamped, but below 90 % of the rating
    PERSISTENTLY_WEAK = "persistently_weak"  # still weak after a clamp retry
    NOT_CLAMPED = "not_clamped"      # the vise never reached clamped
    INVALID_SEATING = "invalid_seating"
    UNSAFE = "unsafe"                # a machine fault the clamp cannot explain


@dataclass(frozen=True)
class ClampAssessment:
    condition: ClampCondition
    min_jaw_force_n: float
    rated_force_n: float
    reason: str

    @property
    def fraction(self) -> float:
        return self.min_jaw_force_n / self.rated_force_n


def assess_clamp(cell: CncCell, context: RecoveryContext | None = None
                 ) -> ClampAssessment:
    machine = cell.machine
    forces = fixture_contact_forces(cell.model, cell.data)
    jaw = min(forces.movable_jaw, forces.fixed_jaw)
    rated = machine.rated_clamp_force_n
    seating = machine.seating_problem()
    vise = machine.vise()
    retried = context is not None and context.attempts(RecoveryAction.RETRY_CLAMP) > 0
    if seating is not None and seating != "part not resting on the fixture base":
        condition, reason = ClampCondition.INVALID_SEATING, seating
    elif vise is not ViseState.CLAMPED:
        fault = machine.state is MachineState.FAULT and "vise" not in \
            machine.fault_reason
        condition = ClampCondition.UNSAFE if fault else ClampCondition.NOT_CLAMPED
        reason = machine.fault_reason or f"vise is {vise.value}"
    elif jaw < REQUIRED_CLAMP_FRACTION * rated:
        condition = ClampCondition.PERSISTENTLY_WEAK if retried else \
            ClampCondition.WEAK
        reason = f"jaw force {jaw:.0f} N of {rated:.0f} N rated"
    else:
        condition, reason = ClampCondition.ADEQUATE, "ok"
    return ClampAssessment(condition, jaw, rated, reason)
