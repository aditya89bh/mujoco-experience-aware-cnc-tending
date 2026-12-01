"""Machine-side faults (F11, F13, F15, F16) and their detection."""

import numpy as np
import pytest
from failure_helpers import armed, cell, enter

from cnc_tending.failures.severity import SEVERITY_LEVELS, Severity
from cnc_tending.failures.taxonomy import FailureId
from cnc_tending.fixtures.vise import clamp_threshold_n, rated_clamp_force_n
from cnc_tending.machine.controller import MachineState
from cnc_tending.tending.cycle import Stage


def test_rated_clamp_force_comes_from_the_configuration() -> None:
    c = cell()
    assert rated_clamp_force_n(c.model) == 200.0
    assert c.machine.rated_clamp_force_n == 200.0


def test_f11_weakens_the_actuator_but_not_the_rating() -> None:
    c, injector, _ = armed(FailureId.F11, Severity.MEDIUM)
    jaw = c.model.actuator("jaw_position").id
    assert np.allclose(c.model.actuator_forcerange[jaw], (-100.0, 100.0))
    # The controller keeps judging the clamp against the vise's rating.
    assert c.machine.rated_clamp_force_n == 200.0
    assert clamp_threshold_n(c.model, c.machine.rated_clamp_force_n) == 100.0
    record = injector.log.injections[0]
    assert record.measurements["available_force_n"] == 100.0
    injector.finish()
    assert np.allclose(c.model.actuator_forcerange[jaw], (-200.0, 200.0))


@pytest.mark.parametrize("severity", [Severity.LOW, Severity.HIGH])
def test_f13_stops_the_door_where_the_block_sits(severity: Severity) -> None:
    c, injector, hooks = armed(FailureId.F13, severity)
    blocked_at = SEVERITY_LEVELS[FailureId.F13][severity]["blocked_at_m"]
    assert c.robot.checker.model.geom_pos[c.model.geom("fault_door_block").id][2] < 0
    enter(Stage.PREPARE_MACHINE, c, hooks)
    result = c.open_for_loading()
    assert not result.ok and "door did not reach" in result.reason
    assert c.machine.state is MachineState.FAULT
    assert abs(c.machine.door_position() - blocked_at) < 0.003
    injector.finish()


@pytest.mark.parametrize(("severity", "accepted"),
                         [(Severity.LOW, True), (Severity.MEDIUM, False)])
def test_f15_machine_refuses_to_load_until_ready(severity: Severity,
                                                 accepted: bool) -> None:
    c, injector, hooks = armed(FailureId.F15, severity)
    start = float(c.data.time)
    enter(Stage.PREPARE_MACHINE, c, hooks)
    assert c.machine.not_ready_reason == "air pressure low"
    result = c.open_for_loading()
    record = injector.log.injections[0]
    assert record.activation_time_s == start
    if accepted:  # the 0.5 s signal clears within the 2 s readiness wait
        assert result.ok and c.machine.state is MachineState.READY_FOR_LOADING
        assert record.status == "completed"
    else:
        assert not result.ok
        assert result.reason == ("interlock: open_door_for_loading rejected: "
                                 "machine not ready: air pressure low")
        assert c.machine.state is MachineState.IDLE and c.machine.door_closed()
    injector.finish()
    assert c.machine.not_ready_reason == ""


def test_readiness_signal_does_not_delay_a_ready_machine() -> None:
    c = cell()
    start = float(c.data.time)
    c.machine.open_door_for_loading()
    reference = cell()
    reference.machine.open_door_for_loading()
    assert c.data.time == reference.data.time > start
