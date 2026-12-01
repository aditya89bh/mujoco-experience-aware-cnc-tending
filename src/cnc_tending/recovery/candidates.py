"""Recovery candidates for an observed condition.

``candidates`` lists every recovery action that can plausibly address the
condition, with its parameters, from the current observations, the task
stage and this episode's action history only. It does not order them by
preference or check eligibility: the policy orders them and the safety
supervisor checks each one. The last candidate is always escalation.
"""

from __future__ import annotations

from cnc_tending.recovery.actions import RecoveryAction as A
from cnc_tending.recovery.classification import Condition
from cnc_tending.recovery.context import RecoveryContext
from cnc_tending.recovery.fixture import ENTRY_RAISES_M
from cnc_tending.recovery.policy import Proposal
from cnc_tending.recovery.safety import SafetyContext


def candidates(condition: Condition, context: RecoveryContext,
               safety: SafetyContext) -> list[Proposal]:
    found: list[Proposal] = []

    def add(action: A, rationale: str, **parameters: float | str) -> None:
        found.append(Proposal(action, rationale, dict(parameters)))

    if condition is Condition.FAILED_ACQUISITION:
        add(A.RETRY_GRASP, "part still on a support: grasp it again, turned to "
            "its observed pose")
    elif condition is Condition.UNSTABLE_GRASP:
        add(A.STABILISE, "stop and let the part settle in the hand")
        add(A.REPLAN, "part held after settling: carry again, slower",
            mode="transport")
        add(A.REGRASP, "part shifted or dropped onto a support: regrasp it")
    elif condition is Condition.BLOCKED_MOTION:
        for raise_m in ENTRY_RAISES_M:
            add(A.REPLAN, f"approach blocked: re-enter {raise_m * 100:.0f} cm "
                "higher", mode="reroute", raise_m=raise_m)
        add(A.REPLAN, "carry failed: plan it again from here", mode="transport")
    elif condition is Condition.INVALID_SEATING:
        add(A.REOBSERVE, "measure the fixture", target="fixture")
        if safety.vise_state == "open" and safety.machine_state != "fault":
            add(A.RESEAT, "lift and seat again", mode="open_vise")
        else:
            add(A.RESEAT, "grasp, have the machine release, seat again",
                mode="clamped")
    elif condition is Condition.INSUFFICIENT_CLAMP:
        add(A.RETRY_CLAMP, "release and clamp again")
    elif condition is Condition.DOOR_OBSTRUCTION:
        add(A.RETRY_DOOR, "close, acknowledge and open the door again",
            direction="open")
    elif condition is Condition.MACHINE_UNAVAILABLE:
        add(A.WAIT_AND_REASSESS, "wait for the machine to report ready",
            wait_for="readiness")
    elif condition is Condition.INTERRUPTED_MACHINING:
        add(A.WAIT_AND_REASSESS, "wait for the hold to clear and resume",
            wait_for="machining")
    add(A.ESCALATE, f"no further recovery for {condition.value}")
    return found
