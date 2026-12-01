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
from cnc_tending.recovery.results import ActionResult, ActionStatus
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


def retry_clamp(cell: CncCell, stage: str) -> ActionResult:
    """Clamp again, safely.

    The robot grasps the part in the vise (turned to its observed yaw), the
    machine opens the vise only for that measured grasp, the part is set
    back on the base and the robot rises clear, the machine's seating
    measurement is checked, and the vise clamps again. Verified only when
    the measured jaw forces reach 90 % of the rating with valid seating;
    the task resumes with withdrawal. A clamp still weak after this is
    persistent: the caller must escalate, not retry indefinitely."""
    from cnc_tending.recovery.fixture import _grasp_on_fixture

    start = float(cell.data.time)
    robot = cell.robot
    steps = _grasp_on_fixture(cell)
    if all(s.ok for s in steps):
        steps.append(cell._machine_op("release_for_reseat", "release_for_reseat"))
    if all(s.ok for s in steps):
        steps.append(robot.release("fixture_base"))
    if all(s.ok for s in steps):
        steps.append(robot.retreat())
    failed = next((s for s in steps if not s.ok), None)
    if failed is not None:
        robot.arm.hold()
        return ActionResult(RecoveryAction.RETRY_CLAMP, stage, ActionStatus.COMPLETED,
                            f"{failed.stage}: {failed.reason}", start_s=start,
                            end_s=float(cell.data.time))
    if not cell.machine.correctly_seated():
        return ActionResult(RecoveryAction.RETRY_CLAMP, stage, ActionStatus.COMPLETED,
                            f"seating: {cell.machine.seating_problem()}",
                            start_s=start, end_s=float(cell.data.time))
    clamp = cell.clamp()
    assessment = assess_clamp(cell)
    end = float(cell.data.time)
    measurements = {"min_jaw_force_n": assessment.min_jaw_force_n,
                    "rated_force_n": assessment.rated_force_n}
    if clamp.ok and assessment.condition is ClampCondition.ADEQUATE:
        return ActionResult(RecoveryAction.RETRY_CLAMP, stage, ActionStatus.VERIFIED,
                            "ok", start_s=start, end_s=end, resume_stage="withdraw",
                            measurements=measurements)
    return ActionResult(RecoveryAction.RETRY_CLAMP, stage, ActionStatus.COMPLETED,
                        f"{assessment.condition.value}: {assessment.reason}",
                        start_s=start, end_s=end, measurements=measurements)


def retry_door_opening(cell: CncCell, stage: str) -> ActionResult:
    """Reopen the door for loading after it stalled.

    The machine closes the door and acknowledges the fault (it refuses with
    the robot inside or the door obstructed on the way back), then the
    opening is commanded once more. Verified when the machine reaches
    ready-for-loading with the door measured open. An obstruction that is
    still there stalls the door again: the result is not verified and the
    caller must escalate. Nothing here moves or removes the obstruction."""
    start = float(cell.data.time)
    machine = cell.machine
    cell.robot.arm.hold()
    measurements = {"door_before_m": machine.door_position()}
    if machine.state is MachineState.FAULT:
        back = cell._machine_op("close_door_after_fault", "close_door_after_fault")
        if not back.ok or machine.state.value != MachineState.IDLE.value:
            return ActionResult(RecoveryAction.RETRY_DOOR, stage,
                                ActionStatus.COMPLETED,
                                f"door could not be closed: {back.reason}",
                                start_s=start, end_s=float(cell.data.time),
                                measurements=measurements)
    opened = cell.open_for_loading()
    measurements["door_after_m"] = machine.door_position()
    end = float(cell.data.time)
    if opened.ok and machine.state is MachineState.READY_FOR_LOADING \
            and machine.door_open():
        return ActionResult(RecoveryAction.RETRY_DOOR, stage, ActionStatus.VERIFIED,
                            "ok", start_s=start, end_s=end,
                            resume_stage="transport_to_machine",
                            measurements=measurements)
    return ActionResult(RecoveryAction.RETRY_DOOR, stage, ActionStatus.COMPLETED,
                        opened.reason, start_s=start, end_s=end,
                        retry_eligible=True, measurements=measurements)


READINESS_WAIT_S = 10.0


def wait_for_readiness(cell: CncCell, stage: str,
                       max_wait_s: float = READINESS_WAIT_S) -> ActionResult:
    """Wait, holding safely, for the machine's own readiness signal to
    clear (bounded), then request loading again. Never overrides the
    signal. Verified when the machine is ready for loading with the door
    open; if readiness does not return in time the task stays suspended
    (arm holding, door closed) and the caller must escalate."""
    start = float(cell.data.time)
    machine, robot = cell.machine, cell.robot
    robot.arm.hold()
    while machine.not_ready_reason and cell.data.time - start < max_wait_s:
        robot.arm.step()
    waited = float(cell.data.time) - start
    if machine.not_ready_reason:
        return ActionResult(RecoveryAction.WAIT_AND_REASSESS, stage,
                            ActionStatus.COMPLETED,
                            f"machine still not ready after {waited:.1f} s: "
                            f"{machine.not_ready_reason}", start_s=start,
                            end_s=float(cell.data.time),
                            measurements={"waited_s": waited})
    opened = cell.open_for_loading()
    end = float(cell.data.time)
    if opened.ok and machine.state is MachineState.READY_FOR_LOADING:
        return ActionResult(RecoveryAction.WAIT_AND_REASSESS, stage,
                            ActionStatus.VERIFIED, "ok", start_s=start, end_s=end,
                            resume_stage="transport_to_machine",
                            measurements={"waited_s": waited})
    return ActionResult(RecoveryAction.WAIT_AND_REASSESS, stage, ActionStatus.COMPLETED,
                        opened.reason, start_s=start, end_s=end,
                        measurements={"waited_s": waited})


def resume_interrupted_machining(cell: CncCell, stage: str,
                                 max_wait_s: float = READINESS_WAIT_S
                                 ) -> ActionResult:
    """Assess an interrupted machining cycle and restart it only when that
    is physically and logically valid.

    Machining must be stopped with the door still closed and the part
    clamped; only an interruption by a machine hold is resumable (a door
    or clamp loss is not). The hold signal must clear within a bounded
    wait, then the machine resumes for the machining time still missing.
    Verified when the machine reports the cycle complete with the full
    programmed time machined; the task resumes with machining
    verification. Otherwise the part stays clamped behind the closed door
    and the caller escalates."""
    start = float(cell.data.time)
    machine, robot = cell.machine, cell.robot
    robot.arm.hold()
    measurements = {"machined_s": machine.machined_s}
    problems = [p for ok, p in (
        (machine.state is not MachineState.MACHINING, "machining still running"),
        (machine.door_closed(), "door is not closed"),
        (machine.vise() is ViseState.CLAMPED, "part not clamped"),
        (machine.fault_reason.startswith("machining held longer"),
         f"not a resumable interruption: {machine.fault_reason or machine.state}"),
    ) if not ok]
    if problems:
        return ActionResult(RecoveryAction.WAIT_AND_REASSESS, stage,
                            ActionStatus.COMPLETED, "; ".join(problems),
                            start_s=start, end_s=start, measurements=measurements)
    while machine.hold_reason and cell.data.time - start < max_wait_s:
        robot.arm.step()
    if machine.hold_reason:
        return ActionResult(RecoveryAction.WAIT_AND_REASSESS, stage,
                            ActionStatus.COMPLETED,
                            f"machine still on hold after {max_wait_s:.0f} s",
                            start_s=start, end_s=float(cell.data.time),
                            measurements=measurements)
    steps = [cell._machine_op("resume_machining", "resume_machining")]
    if steps[-1].ok:
        steps.append(cell._machine_op("run_machining", "run_machining"))
    end = float(cell.data.time)
    measurements["machined_s"] = machine.machined_s
    complete = (machine.state is MachineState.MACHINING_COMPLETE and
                machine.machined_s >= machine.settings.machining_duration_s - 1e-9)
    if all(s.ok for s in steps) and complete:
        return ActionResult(RecoveryAction.WAIT_AND_REASSESS, stage,
                            ActionStatus.VERIFIED, "machining completed",
                            start_s=start, end_s=end, resume_stage="verify_machining",
                            measurements=measurements)
    failed = next((s for s in steps if not s.ok), None)
    return ActionResult(RecoveryAction.WAIT_AND_REASSESS, stage, ActionStatus.COMPLETED,
                        failed.reason if failed else "machining not complete",
                        start_s=start, end_s=end, measurements=measurements)
