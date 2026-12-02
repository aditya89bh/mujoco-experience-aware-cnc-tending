"""Experience outcome levels."""

import pytest

from cnc_tending.memory.outcome import (
    ActionLevel,
    ActionOutcome,
    EpisodeLevel,
    EpisodeOutcome,
    from_result,
    rejected,
)
from cnc_tending.recovery.actions import RecoveryAction as A
from cnc_tending.recovery.results import ActionResult, ActionStatus


def result(status: ActionStatus, resume: str = "") -> ActionResult:
    return ActionResult(A.RETRY_GRASP, "acquire_workpiece", status,
                        "fault_obstacle hit",
                        ("part not on a support",) if status is ActionStatus.REJECTED
                        else (), 1.0, 3.5, resume_stage=resume)


def test_attempted_is_not_success() -> None:
    for status in (ActionStatus.ATTEMPTED, ActionStatus.COMPLETED):
        outcome = from_result(result(status))
        assert not outcome.verified and not outcome.resumed
    verified = from_result(result(ActionStatus.VERIFIED, "verify_grasp"))
    assert verified.verified and verified.resumed and verified.duration_s == 2.5
    assert "fault_" not in verified.reason


def test_rejections_keep_their_reasons() -> None:
    outcome = from_result(result(ActionStatus.REJECTED))
    assert outcome.level is ActionLevel.REJECTED
    assert outcome.rejection_reasons == ("part not on a support",)
    assert rejected(("budget exhausted",)).rejection_reasons == ("budget exhausted",)
    with pytest.raises(ValueError):
        ActionOutcome(ActionLevel.REJECTED, False, "", "x", 0.0)
    with pytest.raises(ValueError):
        ActionOutcome(ActionLevel.COMPLETED, True, "seat", "x", 1.0)


def test_episode_levels_follow_the_terminal_verdict() -> None:
    assert EpisodeOutcome.from_terminal("ep", "completed", 1, 120).level is \
        EpisodeLevel.MANUFACTURING_COMPLETED
    assert EpisodeOutcome.from_terminal("ep", "safe_stop", 2, 50, "part_lost").level \
        is EpisodeLevel.SAFE_ESCALATION
    unsafe = EpisodeOutcome.from_terminal("ep", "unsafe_stop", 0, 30)
    assert EpisodeOutcome.from_dict(unsafe.to_dict()) == unsafe
    with pytest.raises(ValueError):
        EpisodeOutcome("ep", EpisodeLevel.MANUFACTURING_COMPLETED, "unsafe_stop", 0, 1)
