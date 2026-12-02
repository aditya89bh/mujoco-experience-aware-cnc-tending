"""Retrieval queries, compatibility, similarity, ranking and abstention."""

from dataclasses import fields

from memory_helpers import context

from cnc_tending.memory.retrieval import RetrievalQuery, query_from_context
from cnc_tending.recovery.actions import RecoveryAction as A
from cnc_tending.recovery.policy import Proposal

REROUTE = Proposal(A.REPLAN, "", {"mode": "reroute", "raise_m": 0.05})


def test_query_from_context() -> None:
    query = query_from_context(context(), [REROUTE, Proposal(A.ESCALATE, "")])
    assert query.stage == "align_with_fixture"
    assert query.condition == "blocked_motion"          # the controller's own class
    assert query.symptom_kinds == ("unexpected_contact",)
    assert query.candidate_variants == ("replan(mode=reroute,raise_m=0.05)",
                                        "escalate()")
    assert query.normalised.values["grasp.left_force_n"] == 1.0


def test_query_has_no_ground_truth_fields() -> None:
    names = {f.name for f in fields(RetrievalQuery)}
    for word in ("scenario", "failure_id", "severity", "inject", "cause"):
        assert not any(word in name for name in names)
