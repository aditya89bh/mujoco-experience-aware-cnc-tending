"""The recovery execution coordinator, end to end on single failures."""

from failure_helpers import armed, enter, load

from cnc_tending.failures.detection import symptoms
from cnc_tending.failures.severity import Severity
from cnc_tending.failures.taxonomy import FailureId
from cnc_tending.recovery.actions import RecoveryAction as A
from cnc_tending.recovery.classification import Condition
from cnc_tending.recovery.escalation import EscalationReason, escalation_reason
from cnc_tending.recovery.execution import RecoveryCoordinator
from cnc_tending.recovery.lifecycle import RecoveryPhase as P
from cnc_tending.recovery.policy import NoRecoveryPolicy
from cnc_tending.recovery.reactive import ReactivePolicy
from cnc_tending.tending.cycle import Stage


def test_a_failed_grasp_is_recovered_and_the_task_can_resume() -> None:
    c, injector, hooks = armed(FailureId.F02, Severity.MEDIUM)
    enter(Stage.ACQUIRE_WORKPIECE, c, hooks)
    results = c.acquire()
    failed = next(r for r in results if not r.ok)
    coordinator = RecoveryCoordinator(ReactivePolicy())
    resume = coordinator.handle(c, "acquire_workpiece",
                                f"{failed.stage}: {failed.reason}",
                                tuple(symptoms(results)))
    assert resume == "verify_grasp"
    assert [e.proposal.action for e in coordinator.events] == [A.RETRY_GRASP]
    assert coordinator.lifecycles[0].phase is P.TASK_RESUMPTION
    assert coordinator.history.entries[0].verified
    injector.finish()


def test_a_persistent_fault_escalates_to_a_verified_safe_stop() -> None:
    c, injector, hooks = armed(FailureId.F11, Severity.MEDIUM)
    results = load(c, hooks)
    coordinator = RecoveryCoordinator(ReactivePolicy())
    resume = coordinator.handle(c, "clamp", results[-1].reason,
                                tuple(symptoms(results)))
    assert resume is None
    actions = [e.proposal.action for e in coordinator.events]
    assert actions == [A.RETRY_CLAMP, A.ESCALATE]
    stop = coordinator.events[-1].result
    assert stop is not None and stop.verified  # the stop itself was safe
    assert coordinator.lifecycles[0].phase is P.SAFE_TERMINATION
    injector.finish()


def test_the_fixed_controller_never_attempts_recovery() -> None:
    c, injector, hooks = armed(FailureId.F02, Severity.MEDIUM)
    results = c.acquire()
    coordinator = RecoveryCoordinator(NoRecoveryPolicy())
    assert coordinator.handle(c, "acquire_workpiece", "x",
                              tuple(symptoms(results))) is None
    assert [e.proposal.action for e in coordinator.events] == [A.SAFE_STOP]
    assert coordinator.attempts == 0
    injector.finish()


def test_escalations_record_their_category() -> None:
    c, injector, hooks = armed(FailureId.F11, Severity.MEDIUM)
    results = load(c, hooks)
    coordinator = RecoveryCoordinator(ReactivePolicy())
    coordinator.handle(c, "clamp", results[-1].reason, tuple(symptoms(results)))
    assert coordinator.events[-1].escalation == "insufficient_clamp_capability"
    injector.finish()


def test_escalation_reasons_prefer_budget_and_repetition_evidence() -> None:
    assert escalation_reason(Condition.FAILED_ACQUISITION,
                             ("retry_grasp budget exhausted (3 per episode)",)) \
        is EscalationReason.BUDGET_EXHAUSTED
    assert escalation_reason(Condition.INVALID_SEATING,
                             ("reseat failed twice identically: x",)) \
        is EscalationReason.REPEATED_FAILURE
    assert escalation_reason(Condition.PART_LOST, ()) is EscalationReason.PART_LOST
    assert escalation_reason(Condition.UNKNOWN, ()) is EscalationReason.NO_RECOVERY
    assert escalation_reason(Condition.UNKNOWN, (), "fixed") is \
        EscalationReason.NO_RECOVERY_CONTROLLER
