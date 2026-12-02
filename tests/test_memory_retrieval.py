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


def stored(action: Proposal = REROUTE, *, shape: str = "billet",
           stage: str = "align_with_fixture", verified: bool = True,
           index: int = 0, **obs: object):  # type: ignore[no-untyped-def]
    """A stored experience recorded in a context like ``context()``."""
    from memory_helpers import observation, safety

    from cnc_tending.memory.action import represent
    from cnc_tending.memory.experience import RecoveryExperience
    from cnc_tending.memory.identity import ExperienceIdentity
    from cnc_tending.memory.outcome import ActionLevel, ActionOutcome
    from cnc_tending.memory.snapshot import after_action, snapshot

    o = observation(part_shape=shape, **obs)
    before = snapshot(context(stage=stage, obs=o))
    level = ActionLevel.VERIFIED if verified else ActionLevel.COMPLETED
    outcome = ActionOutcome(level, verified, "seat_workpiece" if verified else "",
                            "ok" if verified else "blocked again", 7.0)
    return RecoveryExperience(
        ExperienceIdentity.create(f"ep-{index}", 0, "reactive-v1", "cfg", 1.0),
        before, represent(action), outcome, after_action(stage, o, safety(o)),
        {"partition": "population"})


def test_hard_compatibility() -> None:
    from dataclasses import replace

    from cnc_tending.memory.compatibility import compatibility
    from cnc_tending.memory.outcome import rejected

    query = query_from_context(context(), [REROUTE, Proposal(A.ESCALATE, "")])
    assert compatibility(query, stored()).ok
    cases = {
        "stage": stored(stage="transport_to_machine"),
        "part": stored(shape="cylinder"),
        "on offer": stored(Proposal(A.REGRASP, "")),
        "validated range": stored(Proposal(A.REPLAN, "", {"mode": "reroute",
                                                          "raise_m": 0.30})),
        "refused": replace(stored(), outcome=rejected(("budget",)), after=None),
    }
    for expected, experience in cases.items():
        verdict = compatibility(query, experience)
        assert not verdict.ok and any(expected in r for r in verdict.reasons), expected
    assert compatibility(query, cases["part"], allow_cross_shape=True).ok
