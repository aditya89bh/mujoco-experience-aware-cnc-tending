"""Machine and door recovery."""

from failure_helpers import armed, cell, load

from cnc_tending.failures.severity import Severity
from cnc_tending.failures.taxonomy import FailureId
from cnc_tending.machine.controller import MachineState
from cnc_tending.recovery.actions import RecoveryAction
from cnc_tending.recovery.context import EpisodeHistory, HistoryEntry, build_context
from cnc_tending.recovery.machine import ClampCondition, assess_clamp, retry_clamp
from cnc_tending.recovery.results import ActionStatus


def test_a_nominal_clamp_is_adequate() -> None:
    c = cell()
    assert all(r.ok for r in load(c, ()))
    assessment = assess_clamp(c)
    assert assessment.condition is ClampCondition.ADEQUATE
    assert assessment.fraction > 0.9 and assessment.rated_force_n == 200.0


def test_clamp_weakness_is_measured_and_becomes_persistent_after_a_retry() -> None:
    c, injector, hooks = armed(FailureId.F11, Severity.MEDIUM)
    results = load(c, hooks)
    assert results[-1].stage == "clamp" and not results[-1].ok
    weak = assess_clamp(c)
    assert weak.condition is ClampCondition.WEAK and 0.45 < weak.fraction < 0.55
    history = EpisodeHistory()
    history.record(HistoryEntry(RecoveryAction.RETRY_CLAMP, "clamp", False))
    context = build_context(c, "clamp", "", (), history, 3, 30.0)
    assert assess_clamp(c, context).condition is ClampCondition.PERSISTENTLY_WEAK
    injector.finish()


def test_a_vise_that_never_clamps_is_not_clamped() -> None:
    c, injector, hooks = armed(FailureId.F11, Severity.HIGH)
    load(c, hooks)
    assert assess_clamp(c).condition is ClampCondition.NOT_CLAMPED
    injector.finish()


def test_a_clamp_retry_on_an_adequate_vise_is_verified() -> None:
    c = cell()
    assert all(r.ok for r in load(c, ()))
    result = retry_clamp(c, "clamp")
    assert result.status is ActionStatus.VERIFIED, result.reason
    assert result.resume_stage == "withdraw"
    assert c.machine.state is MachineState.CLAMPED


def test_a_persistently_weak_clamp_is_not_verified_by_retrying() -> None:
    c, injector, hooks = armed(FailureId.F11, Severity.MEDIUM)
    assert not load(c, hooks)[-1].ok
    result = retry_clamp(c, "clamp")
    # Half the rated force again: just under the machine's own clamped
    # threshold this time (about 99 of 100 N), so the vise is not even
    # classified clamped. Either way the retry is not verified.
    assert result.status is ActionStatus.COMPLETED
    assert result.reason.startswith(("weak", "not_clamped"))
    assert result.measurements["min_jaw_force_n"] < 0.9 * 200.0
    injector.finish()
