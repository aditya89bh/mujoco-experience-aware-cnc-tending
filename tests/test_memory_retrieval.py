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


def test_numerical_similarity() -> None:
    import math

    from memory_helpers import observation

    from cnc_tending.memory.features import extract
    from cnc_tending.memory.normalization import physical
    from cnc_tending.memory.similarity import physical_similarity
    from cnc_tending.memory.snapshot import snapshot

    def vec(**obs: object):  # type: ignore[no-untyped-def]
        return physical().normalise(extract(snapshot(context(obs=observation(**obs)))))

    base = vec()
    assert physical_similarity(base, base).similarity == 1.0
    near = physical_similarity(base, vec(part_position_m=(0.43, -0.1, 0.83)))
    far = physical_similarity(base, vec(part_position_m=(0.52, -0.1, 0.83)))
    assert 1.0 > near.similarity > far.similarity > 0.0
    assert near.coverage == 1.0 and not math.isinf(near.distance)
    # symmetry: a billet turned by 90 degrees is the same state
    turned = physical_similarity(vec(part_yaw_rad=0.1),
                                 vec(part_yaw_rad=0.1 + math.pi / 2))
    assert turned.similarity > 0.999
    # but a gripper turned by 90 degrees is a different robot state
    assert physical_similarity(vec(), vec(tcp_yaw_rad=0.1 + math.pi / 2)
                               ).similarity < 0.9


def test_categorical_similarity() -> None:
    from cnc_tending.memory.similarity import (
        categorical_similarity,
        contextual_similarity,
    )

    same = categorical_similarity(("unexpected_contact",), "none", "open", ("v1",),
                                  ("unexpected_contact",), "none", "open", "v1")
    assert same == 1.0
    other = categorical_similarity(("unexpected_contact",), "none", "open", ("v1",),
                                   ("tracking_error",), "jaw", "clamped", "v2")
    assert other == 0.0
    assert contextual_similarity(0.8, 1.0) == 0.8
    assert contextual_similarity(0.8, 0.0) == 0.4
    assert contextual_similarity(0.0, 1.0) == 0.0


def test_outcome_aware_ranking() -> None:
    from cnc_tending.memory.ranking import rank_actions, score_experiences

    high = Proposal(A.REPLAN, "", {"mode": "reroute", "raise_m": 0.1})
    query = query_from_context(context(), [REROUTE, high, Proposal(A.ESCALATE, "")])
    memory = [stored(REROUTE, verified=False, index=i) for i in range(3)] + [
        stored(high, verified=True, index=10 + i) for i in range(3)] + [
        stored(high, verified=True, index=20, shape="cylinder")]   # incompatible
    scored = score_experiences(query, memory, min_similarity=0.5)
    assert len(scored) == 6
    ranked = rank_actions(scored)
    assert [e.variant for e in ranked] == ["replan(mode=reroute,raise_m=0.1)",
                                           "replan(mode=reroute,raise_m=0.05)"]
    best, worst = ranked
    assert best.score > 0.5 > worst.score
    assert worst.failures == worst.support


def test_negative_experience_needs_enough_evidence() -> None:
    from cnc_tending.memory.ranking import (
        discouraged,
        rank_actions,
        score_experiences,
        split_by_evidence,
    )

    query = query_from_context(context(), [REROUTE, Proposal(A.ESCALATE, "")])
    one = rank_actions(score_experiences(query, [stored(verified=False)], 0.5))
    assert not discouraged(one[0], min_support=2)          # a single failure
    three = rank_actions(score_experiences(
        query, [stored(verified=False, index=i) for i in range(3)], 0.5))
    assert discouraged(three[0], min_support=2)
    mixed = rank_actions(score_experiences(
        query, [stored(verified=i % 2 == 0, index=i) for i in range(4)], 0.5))
    assert not discouraged(mixed[0], min_support=2)        # successes too
    usable, demoted = split_by_evidence(three, 2)
    assert usable == [] and demoted == three


def test_confidence_and_abstention() -> None:
    from cnc_tending.memory.confidence import Confidence, assess
    from cnc_tending.memory.ranking import rank_actions, score_experiences

    high = Proposal(A.REPLAN, "", {"mode": "reroute", "raise_m": 0.1})
    query = query_from_context(context(), [REROUTE, high, Proposal(A.ESCALATE, "")])

    def verdict(memory, **kw):  # type: ignore[no-untyped-def]
        return assess(rank_actions(score_experiences(query, memory, 0.5)), 2, **kw)

    assert verdict([]).confidence is Confidence.NONE
    assert verdict([stored(high, index=1)]).confidence is Confidence.INSUFFICIENT
    good = [stored(high, index=i) for i in range(3)]
    result = verdict(good)
    assert result.confidence is Confidence.RECOMMEND and not result.abstains
    assert result.recommended is not None and "0.1" in result.recommended.variant
    both = good + [stored(REROUTE, index=10 + i) for i in range(3)]
    assert verdict(both).confidence is Confidence.AMBIGUOUS
    bad = [stored(REROUTE, verified=False, index=i) for i in range(3)]
    assert verdict(bad).confidence is Confidence.DISCOURAGE
    assert verdict(both) == verdict(list(reversed(both)))     # deterministic
