"""Recovery action taxonomy.

Actions describe what the controller does, not which failure caused the
need: the same action serves any condition whose observations call for
it. Every action is executed with the nominal physical primitives (arm,
gripper and machine actuators); none edits simulator state.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class RecoveryAction(StrEnum):
    REOBSERVE = "reobserve"
    RECALCULATE_GRASP = "recalculate_grasp"
    REALIGN = "realign"
    RETRY_GRASP = "retry_grasp"
    STABILISE = "stabilise"
    REPLAN = "replan"
    RETRACT = "retract"
    RESEAT = "reseat"
    REGRASP = "regrasp"
    RETRY_CLAMP = "retry_clamp"
    RETRY_DOOR = "retry_door"
    WAIT_AND_REASSESS = "wait_and_reassess"
    RESUME_TASK = "resume_task"
    SAFE_STOP = "safe_stop"
    ESCALATE = "escalate"


class ActionKind(StrEnum):
    SENSING = "sensing"        # observes or computes; moves nothing
    MOTION = "motion"          # moves the arm or gripper
    MACHINE = "machine"        # commands the machine through its interface
    CONTROL = "control"        # changes the task flow (resume, stop, escalate)


@dataclass(frozen=True)
class ActionInfo:
    action: RecoveryAction
    kind: ActionKind
    description: str
    terminal: bool = False  # ends recovery for the episode


def _a(action: RecoveryAction, kind: ActionKind, description: str,
       terminal: bool = False) -> ActionInfo:
    return ActionInfo(action, kind, description, terminal)


A, K = RecoveryAction, ActionKind
ACTIONS: dict[RecoveryAction, ActionInfo] = {info.action: info for info in (
    _a(A.REOBSERVE, K.SENSING, "Measure the part, robot and machine state again"),
    _a(A.RECALCULATE_GRASP, K.SENSING,
       "Compute grasp candidates for the part's observed pose"),
    _a(A.REALIGN, K.MOTION, "Move back to a clear pose above the current target"),
    _a(A.RETRY_GRASP, K.MOTION, "Approach, align and close on a new grasp candidate"),
    _a(A.STABILISE, K.MOTION, "Stop the arm and hold the part still"),
    _a(A.REPLAN, K.SENSING, "Plan a new collision-free route from the current state"),
    _a(A.RETRACT, K.MOTION, "Withdraw the arm along a collision-checked path"),
    _a(A.RESEAT, K.MOTION, "Lift the part from the fixture and set it down again"),
    _a(A.REGRASP, K.MOTION, "Set the part on a support and grasp it again"),
    _a(A.RETRY_CLAMP, K.MACHINE, "Open the vise and clamp again"),
    _a(A.RETRY_DOOR, K.MACHINE, "Command the door operation again"),
    _a(A.WAIT_AND_REASSESS, K.SENSING, "Hold safely for a bounded time, then measure"),
    _a(A.RESUME_TASK, K.CONTROL, "Continue the cycle from a verified checkpoint"),
    _a(A.SAFE_STOP, K.CONTROL, "Bring the cell to a verified safe state",
       terminal=True),
    _a(A.ESCALATE, K.CONTROL, "Stop safely and hand over to an operator",
       terminal=True),
)}


def describe(action: RecoveryAction) -> ActionInfo:
    return ACTIONS[action]
