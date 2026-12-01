"""Recovery action eligibility: explicit preconditions per action.

``eligibility`` judges a proposal against the measured ``SafetyContext``
and the recovery budgets, independently of the policy that proposed it.
It rejects actions that would violate a machine interlock or an invalid
machine transition, need a grasp the robot does not have, move the robot
while machining runs or while it touches something it should not, or
exceed the budgets. Every rejection carries its reasons.
"""

from __future__ import annotations

from dataclasses import dataclass

from cnc_tending.machine.controller import TRANSITIONS, MachineState
from cnc_tending.recovery.actions import ACTIONS, ActionKind, RecoveryAction
from cnc_tending.recovery.context import RecoveryContext
from cnc_tending.recovery.policy import Proposal
from cnc_tending.recovery.safety import PartControl, SafetyContext

A = RecoveryAction
# Machine events an action needs; at least one must be legal from the
# machine's current state (the machine's own transition table).
MACHINE_EVENTS: dict[RecoveryAction, tuple[str, ...]] = {
    A.RETRY_CLAMP: ("clamp", "confirm_loaded"),
}
DOOR_EVENTS = {"open": ("open_door_for_loading", "open_door_for_unloading"),
               "close": ("close_door", "close_door_empty")}
# Task stages that need the part correctly seated in the fixture.
NEEDS_SEATING = frozenset({"clamp", "withdraw", "close_door", "machining"})
# Actions that may run while machining is active or the robot is in contact.
PASSIVE = frozenset({A.REOBSERVE, A.RECALCULATE_GRASP, A.REPLAN,
                     A.WAIT_AND_REASSESS, A.STABILISE, A.SAFE_STOP, A.ESCALATE})


@dataclass(frozen=True)
class Eligibility:
    action: RecoveryAction
    reasons: tuple[str, ...] = ()

    @property
    def ok(self) -> bool:
        return not self.reasons


def _legal(events: tuple[str, ...], state: str) -> bool:
    return any(MachineState(state) in TRANSITIONS[e][0] for e in events
               if e in TRANSITIONS)


def eligibility(proposal: Proposal, safety: SafetyContext,
                context: RecoveryContext) -> Eligibility:
    action = proposal.action
    info = ACTIONS[action]
    reasons: list[str] = []

    def need(condition: bool, reason: str) -> None:
        if not condition:
            reasons.append(reason)

    if not info.terminal:
        need(context.attempts_left > 0, "recovery attempt budget exhausted")
        need(context.time_left_s > 0.0, "recovery time budget exhausted")
    if action not in PASSIVE:
        need(not safety.machining, "machining is running")
        need(not safety.robot_contacts,
             f"robot touches {', '.join(safety.robot_contacts)}"
             if safety.robot_contacts else "")
    if action is A.RECALCULATE_GRASP or action is A.RETRY_GRASP:
        # Resting on a support; fingers may still touch it (a retry opens
        # the gripper first).
        need(bool(safety.part_supports) and
             safety.part_control is not PartControl.LOOSE,
             f"part is {safety.part_control.value}, not resting on a support")
        need(safety.vise_state != "clamped", "part is clamped")
    if action is A.RETRY_GRASP:
        need("input_tray" in safety.part_supports or safety.door_open,
             "part in the machine with the door not open")
    if action is A.REGRASP:
        need(safety.part_control in (PartControl.HELD, PartControl.SUPPORTED),
             f"part is {safety.part_control.value}: no grasp and no support")
        need(safety.vise_state != "clamped", "part is clamped")
    if action is A.RESEAT:
        need("fixture_base" in safety.part_supports or safety.holding,
             "part is neither on the fixture nor held")
        need(safety.vise_state == "open", f"vise is {safety.vise_state}")
        need(safety.door_open, "door is not open")
    if action is A.RETRACT or action is A.REALIGN:
        need(safety.part_control is not PartControl.PARTIAL,
             "part held by one finger only")
    if action in MACHINE_EVENTS:
        need(_legal(MACHINE_EVENTS[action], safety.machine_state),
             f"no legal machine transition from {safety.machine_state}")
    if action is A.RETRY_CLAMP:
        need("fixture_base" in safety.part_supports, "part not on the fixture base")
        need(not safety.holding, "robot still holds the part")
    if action is A.RETRY_DOOR:
        direction = str(proposal.parameters.get("direction", ""))
        need(direction in DOOR_EVENTS, "door direction must be open or close")
        if direction in DOOR_EVENTS:
            need(_legal(DOOR_EVENTS[direction], safety.machine_state),
                 f"no legal door {direction} from {safety.machine_state}")
        if direction == "close":
            need(safety.robot_clear_of_machine, "robot inside the machine")
    if action is A.RESUME_TASK:
        need(safety.part_under_control, f"part is {safety.part_control.value}")
        need(not safety.machine_fault, "machine is in fault")
        if str(proposal.parameters.get("stage", "")) in NEEDS_SEATING:
            need(safety.seated, "part is not correctly seated")
    if info.kind is ActionKind.MOTION:
        need(safety.part_control is not PartControl.LOOSE or action is A.RETRACT,
             "part is loose")
    return Eligibility(action, tuple(r for r in reasons if r))
