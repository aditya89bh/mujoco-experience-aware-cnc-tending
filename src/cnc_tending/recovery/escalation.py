"""Why recovery escalated: explicit, categorised escalation reasons."""

from __future__ import annotations

from enum import StrEnum

from cnc_tending.recovery.classification import Condition


class EscalationReason(StrEnum):
    PART_LOST = "part_lost"                        # no grasp, no known support
    PERSISTENT_OBSTRUCTION = "persistent_obstruction"
    INSUFFICIENT_CLAMP_CAPABILITY = "insufficient_clamp_capability"
    MACHINE_UNAVAILABLE = "machine_unavailable"
    NO_SAFE_TRAJECTORY = "no_safe_trajectory"
    INVALID_SEATING = "seating_not_achievable"
    BUDGET_EXHAUSTED = "budget_exhausted"
    REPEATED_FAILURE = "repeated_failure"
    NO_RECOVERY = "no_recovery_for_condition"
    NO_RECOVERY_CONTROLLER = "no_recovery_controller"   # the fixed controller


BY_CONDITION = {
    Condition.PART_LOST: EscalationReason.PART_LOST,
    Condition.DOOR_OBSTRUCTION: EscalationReason.PERSISTENT_OBSTRUCTION,
    Condition.BLOCKED_MOTION: EscalationReason.NO_SAFE_TRAJECTORY,
    Condition.INSUFFICIENT_CLAMP: EscalationReason.INSUFFICIENT_CLAMP_CAPABILITY,
    Condition.MACHINE_UNAVAILABLE: EscalationReason.MACHINE_UNAVAILABLE,
    Condition.INTERRUPTED_MACHINING: EscalationReason.MACHINE_UNAVAILABLE,
    Condition.INVALID_SEATING: EscalationReason.INVALID_SEATING,
    Condition.FAILED_ACQUISITION: EscalationReason.NO_SAFE_TRAJECTORY,
    Condition.UNSTABLE_GRASP: EscalationReason.PART_LOST,
}


def escalation_reason(condition: Condition, refusals: tuple[str, ...],
                      controller: str = "reactive") -> EscalationReason:
    """Categorise an escalation from the observed condition and the reasons
    recorded for refusing the remaining proposals."""
    if controller == "fixed":
        return EscalationReason.NO_RECOVERY_CONTROLLER
    text = " ".join(refusals)
    if "budget exhausted" in text:
        return EscalationReason.BUDGET_EXHAUSTED
    if "failed twice identically" in text or "despite recovery" in text:
        return EscalationReason.REPEATED_FAILURE
    return BY_CONDITION.get(condition, EscalationReason.NO_RECOVERY)
