"""Memory proposals pass the same independent safety supervision.

A memory policy only orders proposals; the coordinator's eligibility
checks, machine interlocks, budgets and repetition limits decide what
may run, and every executed action is verified. Here memory strongly
recommends actions that are unsafe or not allowed in the current state.
"""

from collections.abc import Sequence

from failure_helpers import cell

from cnc_tending.failures.symptoms import Symptom, SymptomKind
from cnc_tending.memory.action import represent
from cnc_tending.memory.ranking import ActionEvidence
from cnc_tending.memory.structured_policy import StructuredMemoryPolicy
from cnc_tending.memory.translation import translate
from cnc_tending.recovery.actions import RecoveryAction as A
from cnc_tending.recovery.budgets import RecoveryBudget
from cnc_tending.recovery.context import RecoveryContext
from cnc_tending.recovery.execution import RecoveryCoordinator
from cnc_tending.recovery.policy import Proposal

CLAMP = [Proposal(A.RETRY_CLAMP, "release and clamp again"),
         Proposal(A.ESCALATE, "no further recovery")]


class Offers:
    """Stands in for the reactive candidates of a clamp failure."""

    name = "reactive"

    def propose(self, context: RecoveryContext) -> Sequence[Proposal]:
        return CLAMP


def coordinated(budget: RecoveryBudget) -> tuple[RecoveryCoordinator, object]:
    c = cell("billet")
    policy = StructuredMemoryPolicy([], fallback=Offers())
    symptom = Symptom(SymptomKind.CLAMP_FORCE_LOW, 0.0, "clamp/clamp", "low force")
    coordinator = RecoveryCoordinator(policy, budget)
    resume = coordinator.handle(c, "clamp", "jaw forces low", (symptom,))
    return coordinator, resume


def test_interlocks_refuse_what_memory_would_prefer() -> None:
    # The part is still on the input tray: the vise cannot clamp it, so the
    # machine's transition rules refuse the retry whatever memory says.
    coordinator, resume = coordinated(RecoveryBudget())
    refused = [e for e in coordinator.events if e.rejected]
    assert refused and refused[0].proposal.action is A.RETRY_CLAMP
    assert resume is None
    stop = coordinator.events[-1]
    assert stop.proposal.action is A.ESCALATE and stop.result is not None
    assert stop.result.verified                       # a verified safe stop


def test_budgets_bind_memory_policies_too() -> None:
    coordinator, resume = coordinated(RecoveryBudget(total_attempts=0))
    assert resume is None
    assert all(e.result is None or e.proposal.action is A.ESCALATE
               for e in coordinator.events)


def test_unsafe_remembered_parameters_are_never_promoted() -> None:
    unsafe = Proposal(A.REPLAN, "", {"mode": "reroute", "raise_m": 0.3})
    evidence = ActionEvidence("replan(mode=reroute,raise_m=0.3)", represent(unsafe),
                              10.0, 10.0, ("x",))
    assert translate(evidence, [unsafe]) is None
