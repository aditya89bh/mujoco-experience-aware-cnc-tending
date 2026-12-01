"""The reactive recovery policy: deterministic rules, no memory.

Rules, applied in order:

1. Safety first. A part the robot no longer controls (no grasp and no
   known support) is not chased: escalate.
2. Classify the condition from observations (``classify``) and take its
   candidates (``candidates``) in their listed order: cheap sensing
   before motion, the least invasive motion first.
3. An unstable grasp is first stabilised. If the part is then held, the
   carry is replanned (slower); if not, it is regrasped.
4. Never repeat a failed variant beyond its limit within the same task
   stage (``REPEAT_LIMITS``; a variant is an action with its parameters,
   so the 5 cm and 10 cm re-entries are different variants). A verified
   sensing step is not repeated either.
5. Escalation is always the final proposal.

Ties do not arise: proposals are returned in this fixed order and the
coordinator takes the first eligible one. The only state used is the
current episode's history, which is discarded with the episode.
"""

from __future__ import annotations

from collections.abc import Sequence

from cnc_tending.recovery.actions import ActionKind, describe
from cnc_tending.recovery.actions import RecoveryAction as A
from cnc_tending.recovery.candidates import candidates
from cnc_tending.recovery.classification import Condition, classify
from cnc_tending.recovery.context import RecoveryContext
from cnc_tending.recovery.policy import Proposal
from cnc_tending.recovery.safety import PartControl

REPEAT_LIMITS: dict[A, int] = {
    A.RETRY_GRASP: 2, A.RESEAT: 2, A.REPLAN: 1, A.REGRASP: 1, A.STABILISE: 1,
    A.RETRY_CLAMP: 1, A.RETRY_DOOR: 1, A.WAIT_AND_REASSESS: 1, A.REOBSERVE: 1,
}


def variant(proposal: Proposal) -> str:
    parameters = ",".join(f"{k}={v}" for k, v in sorted(proposal.parameters.items()))
    return f"{proposal.action.value}({parameters})"


class ReactivePolicy:
    name = "reactive"

    def propose(self, context: RecoveryContext) -> Sequence[Proposal]:
        safety = context.safety
        if safety is None:
            return [Proposal(A.ESCALATE, "no measured state")]
        if safety.part_control is PartControl.LOOSE:
            return [Proposal(A.ESCALATE, "part out of control: not chased")]
        condition = classify(context, safety)
        options = candidates(condition, context, safety)
        if condition is Condition.UNSTABLE_GRASP:
            stabilised = any(e.action is A.STABILISE and e.stage == context.stage
                             for e in context.history)
            if not stabilised:
                options = [p for p in options if p.action is A.STABILISE] + [
                    p for p in options if p.action is A.ESCALATE]
            else:
                keep = A.REPLAN if safety.holding else A.REGRASP
                options = [p for p in options if p.action in (keep, A.ESCALATE)]
        return [p for p in options if p.action is A.ESCALATE or self._allowed(
            p, context)]

    @staticmethod
    def _allowed(proposal: Proposal, context: RecoveryContext) -> bool:
        key = variant(proposal)
        tried = [e for e in context.history
                 if e.key == key and e.stage == context.stage]
        if describe(proposal.action).kind is ActionKind.SENSING and any(
                e.verified for e in tried):
            return proposal.action is not A.REOBSERVE
        failures = sum(not e.verified for e in tried)
        return failures < REPEAT_LIMITS.get(proposal.action, 1)
