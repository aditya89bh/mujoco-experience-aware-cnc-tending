"""Recovery-relevant conditions from observations.

``classify`` maps the failed task stage, the symptoms its reports and
observations evidence, and the measured physical state to the condition
recovery has to deal with. It sees only what the controller sees: it has
no notion of which failure, if any, was injected.
"""

from __future__ import annotations

from enum import StrEnum

from cnc_tending.failures.symptoms import SymptomKind as K
from cnc_tending.recovery.context import RecoveryContext
from cnc_tending.recovery.safety import PartControl, SafetyContext


class Condition(StrEnum):
    FAILED_ACQUISITION = "failed_acquisition"
    UNSTABLE_GRASP = "unstable_grasp"
    BLOCKED_MOTION = "blocked_motion"
    INVALID_SEATING = "invalid_seating"
    INSUFFICIENT_CLAMP = "insufficient_clamp"
    DOOR_OBSTRUCTION = "door_obstruction"
    MACHINE_UNAVAILABLE = "machine_unavailable"
    INTERRUPTED_MACHINING = "interrupted_machining"
    PART_LOST = "part_lost"
    UNKNOWN = "unknown"


ACQUISITION = frozenset({"initialise", "acquire_workpiece", "verify_grasp"})
CARRYING = frozenset({"transport_to_machine", "align_with_fixture"})
SEATING = frozenset({"seat_workpiece"})
BLOCKING = frozenset({K.UNEXPECTED_CONTACT, K.PLANNING_FAILED, K.TRACKING_ERROR})
GRASP_LOSS = frozenset({K.IN_HAND_SLIP, K.GRASP_LOST})
SEATING_EVIDENCE = frozenset({K.POSE_ERROR, K.ORIENTATION_ERROR, K.SUPPORT_MISSING,
                              K.UNEXPECTED_CONTACT, K.IN_HAND_SLIP})


def classify(context: RecoveryContext, safety: SafetyContext) -> Condition:
    stage, kinds = context.stage, context.symptom_kinds
    reason = context.failure_reason
    if safety.part_control is PartControl.LOOSE:
        return Condition.PART_LOST
    if stage == "machining" or (safety.machine_fault and "machining" in reason):
        return Condition.INTERRUPTED_MACHINING
    if "not ready" in reason or (K.MACHINE_REJECTED in kinds and "ready" in reason):
        return Condition.MACHINE_UNAVAILABLE
    if kinds & {K.DOOR_OBSTRUCTED, K.DOOR_POSITION} and stage in (
            "prepare_machine", "close_door", "open_door"):
        return Condition.DOOR_OBSTRUCTION
    if stage in ACQUISITION:
        # A grasp that failed verification is a failed acquisition, even
        # with the fingers still closed on the part.
        return Condition.FAILED_ACQUISITION
    if stage in CARRYING:
        if kinds & GRASP_LOSS or not safety.holding:
            return Condition.UNSTABLE_GRASP
        if kinds & BLOCKING:
            return Condition.BLOCKED_MOTION
    if stage in SEATING and kinds & SEATING_EVIDENCE:
        return Condition.INVALID_SEATING
    if stage == "clamp":
        if kinds & {K.CLAMP_FORCE_LOW, K.VISE_STATE}:
            return Condition.INSUFFICIENT_CLAMP
        if kinds & {K.POSE_ERROR, K.ORIENTATION_ERROR, K.SUPPORT_MISSING}:
            return Condition.INVALID_SEATING
    return Condition.UNKNOWN
