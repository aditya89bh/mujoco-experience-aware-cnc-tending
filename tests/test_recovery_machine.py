"""Machine and door recovery."""

import mujoco
import pytest
from failure_helpers import armed, cell, enter, load

from cnc_tending.failures.configuration import FailureScenarioConfig
from cnc_tending.failures.engine import FailureInjector
from cnc_tending.failures.scenarios import plan
from cnc_tending.failures.severity import Severity
from cnc_tending.failures.taxonomy import FailureId
from cnc_tending.machine.controller import InterlockError, MachineState
from cnc_tending.recovery.actions import RecoveryAction
from cnc_tending.recovery.context import EpisodeHistory, HistoryEntry, build_context
from cnc_tending.recovery.machine import (
    ClampCondition,
    assess_clamp,
    resume_interrupted_machining,
    retry_clamp,
    retry_door_opening,
    wait_for_readiness,
)
from cnc_tending.recovery.results import ActionStatus
from cnc_tending.tending.cnc import CncCell
from cnc_tending.tending.cycle import Stage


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


def test_a_persistent_door_obstruction_defeats_the_retry_safely() -> None:
    c, injector, hooks = armed(FailureId.F13, Severity.MEDIUM)
    enter(Stage.PREPARE_MACHINE, c, hooks)
    assert not c.open_for_loading().ok
    assert c.machine.state is MachineState.FAULT
    result = retry_door_opening(c, "prepare_machine")
    assert result.status is ActionStatus.COMPLETED  # the block is still there
    assert abs(result.measurements["door_after_m"] - 0.25) < 0.005
    geom = c.model.geom("fault_door_block").id
    assert c.data.geom_xpos[geom][2] > 0.4  # not removed
    injector.finish()


def test_a_door_stall_that_clears_is_recovered() -> None:
    # Controlled test setup: the door stalls on a block that is then gone
    # (as if an operator cleared it); the retry then opens the door.
    c, injector, hooks = armed(FailureId.F13, Severity.MEDIUM)
    enter(Stage.PREPARE_MACHINE, c, hooks)
    assert not c.open_for_loading().ok
    injector.finish()  # restores the model: the block is parked again
    mujoco.mj_forward(c.model, c.data)
    result = retry_door_opening(c, "prepare_machine")
    assert result.status is ActionStatus.VERIFIED, result.reason
    assert c.machine.state is MachineState.READY_FOR_LOADING


def test_waiting_for_readiness_recovers_a_temporary_fault() -> None:
    c, injector, hooks = armed(FailureId.F15, Severity.MEDIUM)
    enter(Stage.PREPARE_MACHINE, c, hooks)
    assert not c.open_for_loading().ok  # refused after the machine's 2 s wait
    result = wait_for_readiness(c, "prepare_machine")
    assert result.status is ActionStatus.VERIFIED, result.reason
    assert 2.5 < result.measurements["waited_s"] < 3.5  # the 5 s signal clears
    assert c.machine.state is MachineState.READY_FOR_LOADING
    injector.finish()


def test_a_machine_that_stays_unavailable_suspends_the_task_safely() -> None:
    c, injector, hooks = armed(FailureId.F15, Severity.HIGH)
    enter(Stage.PREPARE_MACHINE, c, hooks)
    assert not c.open_for_loading().ok
    result = wait_for_readiness(c, "prepare_machine")
    assert result.status is ActionStatus.COMPLETED
    assert "still not ready" in result.reason
    assert c.machine.state is MachineState.IDLE and c.machine.door_closed()
    assert c.machine.not_ready_reason  # never overridden
    injector.finish()


def _machining_interrupted(severity: Severity) -> tuple[CncCell, FailureInjector]:
    c = cell(machining_s=5.0)
    injector = FailureInjector([plan(FailureScenarioConfig(FailureId.F16, severity),
                                     "billet")])
    hooks = injector.attach(c, "billet", 0)
    assert all(r.ok for r in load(c, hooks))
    assert all(r.ok for r in c.withdraw())
    assert c._machine_op("close_door", "close_door").ok
    enter(Stage.MACHINING, c, hooks)
    assert c._machine_op("start_machining", "start_machining").ok
    assert not c._machine_op("run_machining", "run_machining").ok
    return c, injector


def test_a_held_cycle_resumes_for_the_missing_time_only() -> None:
    c, injector = _machining_interrupted(Severity.MEDIUM)  # 3 s hold, 2 s limit
    machine = c.machine
    assert machine.state is MachineState.FAULT
    assert 0.9 < machine.machined_s < 1.1  # 1 s machined before the hold
    result = resume_interrupted_machining(c, "machining")
    assert result.status is ActionStatus.VERIFIED, result.reason
    assert machine.state is MachineState.MACHINING_COMPLETE
    assert abs(machine.machined_s - 5.0) < 0.01
    assert result.resume_stage == "verify_machining"
    injector.finish()


def test_a_cycle_that_stays_on_hold_is_not_completed() -> None:
    c, injector = _machining_interrupted(Severity.HIGH)
    result = resume_interrupted_machining(c, "machining")
    assert result.status is ActionStatus.COMPLETED and "still on hold" in result.reason
    assert c.machine.state is MachineState.FAULT and c.machine.machined_s < 5.0
    assert c.machine.door_closed() and c.machine.vise().value == "clamped"
    injector.finish()


def test_a_door_or_clamp_loss_is_never_resumed() -> None:
    c = cell(machining_s=5.0)
    assert all(r.ok for r in load(c, ()))
    assert all(r.ok for r in c.withdraw())
    assert c._machine_op("close_door", "close_door").ok
    assert c._machine_op("start_machining", "start_machining").ok
    c.machine.stop_machining("operator stop")
    result = resume_interrupted_machining(c, "machining")
    assert result.status is ActionStatus.COMPLETED
    assert "not a resumable interruption" in result.reason
    with pytest.raises(InterlockError):
        c.machine.resume_machining()
