"""Recovery policy interface."""

from collections.abc import Sequence

from failure_helpers import cell

from cnc_tending.recovery.actions import RecoveryAction
from cnc_tending.recovery.context import EpisodeHistory, RecoveryContext, build_context
from cnc_tending.recovery.policy import NoRecoveryPolicy, Proposal, RecoveryPolicy


class Scripted:
    """A stand-in for any future policy: it only has to propose."""

    name = "scripted"

    def propose(self, context: RecoveryContext) -> Sequence[Proposal]:
        return [Proposal(RecoveryAction.REOBSERVE, "look again"),
                Proposal(RecoveryAction.RETRY_GRASP, "try again", {"candidate": 1.0})]


def _context() -> RecoveryContext:
    return build_context(cell(), "acquire_workpiece", "finger width", (),
                         EpisodeHistory(), 3, 30.0)


def test_any_object_with_propose_is_a_policy() -> None:
    policies: list[RecoveryPolicy] = [NoRecoveryPolicy(), Scripted()]
    proposals = [p.propose(_context()) for p in policies]
    assert [p.action for p in proposals[1]] == [RecoveryAction.REOBSERVE,
                                                 RecoveryAction.RETRY_GRASP]


def test_the_fixed_controller_only_stops_safely() -> None:
    (proposal,) = NoRecoveryPolicy().propose(_context())
    assert proposal.action is RecoveryAction.SAFE_STOP
