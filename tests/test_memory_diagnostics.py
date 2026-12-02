"""Memory store inspection and diagnostics."""

from dataclasses import replace

from test_memory_policy_integration import HIGH
from test_memory_retrieval import REROUTE, stored

from cnc_tending.analysis.memory_diagnostics import diagnose
from cnc_tending.memory.adapter import ExternalMemoryAdapter


def store_with(*experiences):  # type: ignore[no-untyped-def]
    store = ExternalMemoryAdapter.open("memory")
    for e in experiences:
        store.record(e.to_entry())
    return store


def test_alternatives_and_conflicts_are_found() -> None:
    corpus = [stored(HIGH, index=1), stored(HIGH, verified=False, index=2),
              stored(REROUTE, verified=False, index=3)]
    report = diagnose(store_with(*corpus)).to_dict()
    assert report["experiences"] == 3 and report["executed"] == 3
    assert report["groups_with_alternatives"] == 1
    key = "align_with_fixture|blocked_motion|billet"
    assert report["alternatives"][key] == sorted([
        "replan(mode=reroute,raise_m=0.05)", "replan(mode=reroute,raise_m=0.1)"])
    assert list(report["conflicting_groups"]) == [
        f"{key} :: replan(mode=reroute,raise_m=0.1)"]
    assert report["local_successes"] == 1 and report["partitions"] == {
        "population": 3}
    assert report["nearest_other_episode_similarity"]["n"] == 3


def test_single_action_corpus_has_no_alternatives() -> None:
    report = diagnose(store_with(*[stored(REROUTE, index=i) for i in range(4)])
                      ).to_dict()
    assert report["groups_with_alternatives"] == 0
    assert report["duplicate_attempts"] == 0
    missing = replace(stored(index=9), before=replace(stored(index=9).before,
                                                      condition=""))
    assert diagnose(store_with(missing)).to_dict()["missing_context"] == 1


def test_preparatory_steps_succeed_on_their_own_postcondition() -> None:
    from cnc_tending.memory.action import represent
    from cnc_tending.memory.outcome import ActionLevel, ActionOutcome
    from cnc_tending.memory.ranking import local_success
    from cnc_tending.recovery.actions import RecoveryAction as A
    from cnc_tending.recovery.policy import Proposal

    def measured(action: A, verified: bool):  # type: ignore[no-untyped-def]
        level = ActionLevel.VERIFIED if verified else ActionLevel.COMPLETED
        return replace(stored(index=1), action=represent(Proposal(action, "")),
                       outcome=ActionOutcome(level, False, "", "measured", 0.5))

    assert local_success(measured(A.REOBSERVE, True))
    assert local_success(measured(A.STABILISE, True))
    assert not local_success(measured(A.STABILISE, False))
    assert not local_success(measured(A.RESEAT, True))     # did not resume


def test_a_preparatory_step_is_credited_with_the_recovery_it_enabled() -> None:
    from cnc_tending.memory.action import represent
    from cnc_tending.memory.identity import ExperienceIdentity
    from cnc_tending.memory.outcome import ActionLevel, ActionOutcome
    from cnc_tending.memory.ranking import chain_success
    from cnc_tending.recovery.actions import RecoveryAction as A
    from cnc_tending.recovery.policy import Proposal

    def attempt(episode: str, index: int, action: A, ok: bool):  # type: ignore[no-untyped-def]
        level = ActionLevel.VERIFIED if ok else ActionLevel.COMPLETED
        return replace(stored(index=1),
                       identity=ExperienceIdentity.create(episode, index, "r", "c",
                                                          1.0),
                       action=represent(Proposal(action, "")),
                       outcome=ActionOutcome(level, ok, "x" if ok else "", "r", 1.0))

    settled = attempt("ep-a", 0, A.STABILISE, False)    # part slid onto the tray
    regrasp = attempt("ep-a", 1, A.REGRASP, True)       # ... and was then recovered
    lost = attempt("ep-b", 0, A.STABILISE, False)       # nothing worked afterwards
    result = chain_success([settled, regrasp, lost])
    assert result[settled.identity.experience_id] is True
    assert result[lost.identity.experience_id] is False
