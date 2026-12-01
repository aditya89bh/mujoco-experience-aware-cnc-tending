"""Machine and door recovery."""

from failure_helpers import armed, cell, load

from cnc_tending.failures.severity import Severity
from cnc_tending.failures.taxonomy import FailureId
from cnc_tending.recovery.actions import RecoveryAction
from cnc_tending.recovery.context import EpisodeHistory, HistoryEntry, build_context
from cnc_tending.recovery.machine import ClampCondition, assess_clamp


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
