"""State-dependent safe stopping with a verified terminal state.

``safe_stop`` brings the cell to rest from whatever state it is in: it
stops a running machining cycle through the machine's own stop (FAULT,
door closed, part clamped), holds the arm where it is so a held part
stays held, lets the door and jaw come to rest where they are, and then
measures the result. A stop is only classified safe when everything has
come to rest, machining is not running, the robot touches nothing but
the part, and the part is under control (held, clamped or on a support).
A dropped part, a part held by one finger, or a robot left pressing on
something is a stop, not a safe one.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from cnc_tending.machine.controller import MachineState
from cnc_tending.recovery.actions import RecoveryAction
from cnc_tending.recovery.results import ActionResult, ActionStatus
from cnc_tending.recovery.safety import SafetyContext, safety_context
from cnc_tending.tending.cnc import CncCell
from cnc_tending.tending.cycle import CycleEpisode

SETTLE_S = 0.2
REST_SPEED = 1e-2  # rad/s or m/s


@dataclass(frozen=True)
class SafeStopReport:
    safe: bool
    problems: tuple[str, ...]
    safety: SafetyContext
    arm_speed: float
    door_speed: float
    jaw_speed: float

    def to_dict(self) -> dict[str, object]:
        return {"safe": self.safe, "problems": list(self.problems),
                "part_control": self.safety.part_control.value,
                "machine_state": self.safety.machine_state,
                "door_position_m": self.safety.door_position_m,
                "vise_state": self.safety.vise_state,
                "robot_in_machine": list(self.safety.robot_in_machine),
                "arm_speed": self.arm_speed, "door_speed": self.door_speed,
                "jaw_speed": self.jaw_speed}


def verify_terminal(cell: CncCell) -> SafeStopReport:
    """Measure whether the cell is at rest in a safe state (no actuation)."""
    model, data = cell.model, cell.data
    safety = safety_context(cell)
    arm = float(np.max(np.abs(data.qvel[cell.robot.arm._dof])))
    door = abs(float(data.qvel[model.joint("door_slide").dofadr[0]]))
    jaw = abs(float(data.qvel[model.joint("jaw_slide").dofadr[0]]))
    problems = [p for ok, p in (
        (not safety.machining, "machining is running"),
        (arm < REST_SPEED, f"arm moving at {arm:.3f} rad/s"),
        (door < REST_SPEED, f"door moving at {door:.3f} m/s"),
        (jaw < REST_SPEED, f"jaw moving at {jaw:.3f} m/s"),
        (not safety.robot_contacts,
         f"robot touches {', '.join(safety.robot_contacts)}"),
        (safety.part_under_control, f"part is {safety.part_control.value}"),
    ) if not ok]
    return SafeStopReport(not problems, tuple(problems), safety, arm, door, jaw)


def safe_stop(cell: CncCell, stage: str, reason: str = "",
              action: RecoveryAction = RecoveryAction.SAFE_STOP) -> ActionResult:
    """Stop and verify. Escalation uses the same stop with its own action."""
    start = float(cell.data.time)
    cell.robot.arm.hold()
    if cell.machine.state is MachineState.MACHINING:
        cell.machine.stop_machining(reason or f"recovery stop in {stage}")
    machine = cell.machine
    machine.data.ctrl[machine._door_actuator] = machine.door_position()
    steps = int(round(SETTLE_S / cell.model.opt.timestep))
    for _ in range(steps):
        cell.robot.arm.step()
    report = verify_terminal(cell)
    status = ActionStatus.VERIFIED if report.safe else ActionStatus.COMPLETED
    return ActionResult(action, stage, status,
                        reason if report.safe else "; ".join(report.problems),
                        start_s=start, end_s=float(cell.data.time),
                        measurements={"arm_speed": report.arm_speed,
                                      "door_speed": report.door_speed,
                                      "jaw_speed": report.jaw_speed})


@dataclass(frozen=True)
class TerminalVerdict:
    """How an episode ended, measured after the cell settled."""

    manufacturing_completed: bool   # part delivered, machine idle and closed
    safe: bool                      # at rest in a safe state (see verify_terminal)
    category: str                   # completed / safe_stop / unsafe_stop
    problems: tuple[str, ...]
    dropped: bool                   # the evaluator saw the part fall freely

    def to_dict(self) -> dict[str, object]:
        return {"manufacturing_completed": self.manufacturing_completed,
                "safe": self.safe, "category": self.category,
                "problems": list(self.problems), "dropped": self.dropped}


def terminal_verdict(cell: CncCell, episode: CycleEpisode) -> TerminalVerdict:
    """Verify the final physical state after any episode (success, failed
    recovery, escalation, timeout or an exception). Safe termination is
    not manufacturing success: completion also needs the task's own final
    verification, the part delivered to the output tray, and the machine
    idle with its door closed."""
    report = verify_terminal(cell)
    s = report.safety
    completed = (episode.success and "output_tray" in s.part_supports
                 and s.machine_state == MachineState.IDLE.value and s.door_closed)
    problems = report.problems + (("part was dropped",) if episode.dropped else ())
    if completed and report.safe:
        category = "completed"
    elif report.safe and not episode.dropped:
        category = "safe_stop"
    else:
        category = "unsafe_stop"
    return TerminalVerdict(completed and report.safe, report.safe and
                           not episode.dropped, category, problems, episode.dropped)
