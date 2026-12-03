"""Shared extraction re-planning (recovery/v2, Phase 6B item 25).

An unknown object that blocked the way *into* the machine (F08) is still
there when the part is taken *out*: the nominal ``exit_machine`` move hits
it with the held part. Version 1 classifies that as ``unknown`` and can
only escalate. Version 2 adds, for every v2 controller alike:

- **classification**: during ``extract``, with the part held and the
  stage's reports showing unexpected contact, a planning failure or a
  tracking error, the condition is blocked motion;
- **candidates**: a raised exit, ``replan(mode=exit, raise_m=...)``, over
  the shared v2 re-entry heights, then escalation;
- **primitive** ``reroute_exit``: back along the path just travelled to
  above the seat (allowing only the existing contact while the part
  separates), up by ``raise_m``, and out to the raised door waypoint, each
  a straight, collision-checked, tracking- and contact-monitored move.
  Verified when the arm is out at the door with the part held securely and
  touching nothing; the task resumes at ``place_output``.

The obstacle is not moved, removed or made non-colliding, and the safety
supervisor checks the proposal like any other.
"""

from __future__ import annotations

from cnc_tending.failures.symptoms import SymptomKind as K
from cnc_tending.recovery.actions import RecoveryAction
from cnc_tending.recovery.actions import RecoveryAction as A
from cnc_tending.recovery.classification import Condition, classify
from cnc_tending.recovery.context import RecoveryContext
from cnc_tending.recovery.policy import Proposal
from cnc_tending.recovery.primitives import _part_touches_world, sync_grasp
from cnc_tending.recovery.results import ActionResult, ActionStatus
from cnc_tending.recovery.safety import SafetyContext
from cnc_tending.recovery.transport import GraspState, assess_slip
from cnc_tending.recovery.v2.parameters import RAISE_M_V2
from cnc_tending.robot.kinematics import Pose
from cnc_tending.tending.cnc import CncCell

EXTRACTION_STAGES = frozenset({"extract"})
BLOCKING = frozenset({K.UNEXPECTED_CONTACT, K.PLANNING_FAILED, K.TRACKING_ERROR})
EXIT_RESUME = "place_output"


def classify_v2(context: RecoveryContext, safety: SafetyContext) -> Condition:
    condition = classify(context, safety)
    if (condition is Condition.UNKNOWN and context.stage in EXTRACTION_STAGES
            and safety.holding and context.symptom_kinds & BLOCKING):
        return Condition.BLOCKED_MOTION
    return condition


def exit_candidates() -> list[Proposal]:
    return [Proposal(A.REPLAN, f"exit blocked: leave the machine {r * 100:.1f} cm "
                     "higher", {"mode": "exit", "raise_m": r}) for r in RAISE_M_V2] + [
        Proposal(A.ESCALATE, "no further recovery for blocked extraction")]


def reroute_exit(cell: CncCell, stage: str, raise_m: float) -> ActionResult:
    start = float(cell.data.time)
    robot = cell.robot
    robot.arm.hold()
    measurements = {"raise_m": raise_m}
    if not sync_grasp(cell):
        return ActionResult(RecoveryAction.REPLAN, stage, ActionStatus.ATTEMPTED,
                            "part not held", start_s=start,
                            end_s=float(cell.data.time), measurements=measurements)
    rotation = robot.tcp_pose().rotation
    above = cell.above_seat(rotation)
    via = cell.door_via(rotation)
    touching = _part_touches_world(cell)
    legs = ((above, "exit_back_off", touching),
            (Pose(above.position + (0, 0, raise_m), rotation), "exit_raise", ()),
            (Pose(via.position + (0, 0, raise_m), rotation), "exit_raised", ()))
    steps = []
    for pose, label, allowed in legs:
        steps.append(robot.move_linear(pose, label, allowed))
        if not steps[-1].ok:
            break
    end = float(cell.data.time)
    failed = next((s for s in steps if not s.ok), None)
    if failed is not None:
        robot.arm.hold()
        return ActionResult(RecoveryAction.REPLAN, stage, ActionStatus.COMPLETED,
                            f"{failed.stage}: {failed.reason}", start_s=start,
                            end_s=end, retry_eligible=True, measurements=measurements)
    if assess_slip(cell).state is not GraspState.SECURE:
        return ActionResult(RecoveryAction.REPLAN, stage, ActionStatus.COMPLETED,
                            "part no longer held securely", start_s=start, end_s=end,
                            measurements=measurements)
    return ActionResult(RecoveryAction.REPLAN, stage, ActionStatus.VERIFIED, "ok",
                        start_s=start, end_s=end, resume_stage=EXIT_RESUME,
                        measurements=measurements)
