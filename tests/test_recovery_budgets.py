"""Recovery budgets bound every recovery."""

import pytest
from failure_helpers import armed, enter

from cnc_tending.failures.detection import symptoms
from cnc_tending.failures.severity import Severity
from cnc_tending.failures.taxonomy import FailureId
from cnc_tending.recovery.actions import RecoveryAction as A
from cnc_tending.recovery.budgets import BudgetUse, RecoveryBudget
from cnc_tending.recovery.context import HistoryEntry
from cnc_tending.recovery.execution import RecoveryCoordinator
from cnc_tending.recovery.reactive import ReactivePolicy
from cnc_tending.recovery.repetition import StageLoopDetector, identical_repeat
from cnc_tending.tending.cycle import Stage


def test_budget_use_counts_and_refuses_in_explicit_units() -> None:
    use = BudgetUse(RecoveryBudget(total_attempts=3, stage_attempts=2,
                                   action_attempts=1, planning_attempts=1,
                                   time_s=10.0))
    use.record("clamp", A.RETRY_CLAMP, 4.0)
    assert use.attempts_left("clamp") == 1 and use.attempts_left("seat") == 2
    assert use.time_left_s() == 6.0
    assert any("retry_clamp budget" in r for r in use.allows(A.RETRY_CLAMP))
    assert any("planning budget" in r for r in use.allows(A.RESEAT))
    assert use.allows(A.WAIT_AND_REASSESS) == ()
    with pytest.raises(ValueError):
        RecoveryBudget(time_s=-1.0)


def test_a_zero_budget_escalates_immediately() -> None:
    c, injector, hooks = armed(FailureId.F02, Severity.MEDIUM)
    enter(Stage.ACQUIRE_WORKPIECE, c, hooks)
    results = c.acquire()
    coordinator = RecoveryCoordinator(ReactivePolicy(), RecoveryBudget(
        total_attempts=0))
    assert coordinator.handle(c, "acquire_workpiece", "x",
                              tuple(symptoms(results))) is None
    first = coordinator.events[0]
    assert first.proposal.action is A.RETRY_GRASP
    assert "recovery attempt budget exhausted" in first.rejected
    assert coordinator.events[-1].proposal.action is A.ESCALATE
    assert coordinator.attempts == 0
    injector.finish()


def test_identical_repeated_failures_and_recover_fail_loops_are_detected() -> None:
    entry = HistoryEntry(A.RESEAT, "seat_workpiece", False, "machine: 2.8 mm",
                         "reseat(mode=open_vise)")
    assert identical_repeat((entry,), entry.key) is None
    assert "failed twice identically" in (identical_repeat((entry, entry),
                                                           entry.key) or "")
    different = HistoryEntry(A.RESEAT, "seat_workpiece", False, "machine: 2.5 mm",
                             entry.key)
    assert identical_repeat((entry, different), entry.key) is None
    loops = StageLoopDetector(limit=2)
    assert loops.failed("clamp") is None and loops.failed("clamp") is None
    assert "failed 3 times despite recovery" in (loops.failed("clamp") or "")


def test_a_stage_that_keeps_failing_after_recovery_escalates() -> None:
    c, injector, hooks = armed(FailureId.F02, Severity.MEDIUM)
    results = c.acquire()
    coordinator = RecoveryCoordinator(ReactivePolicy())
    for _ in range(2):
        coordinator.loops.failed("acquire_workpiece")  # two earlier recoveries
    assert coordinator.handle(c, "acquire_workpiece", "x",
                              tuple(symptoms(results))) is None
    assert any("despite recovery" in r for e in coordinator.events
               for r in e.rejected)
    injector.finish()
