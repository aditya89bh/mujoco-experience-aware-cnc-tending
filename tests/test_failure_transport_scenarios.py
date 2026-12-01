"""Transport-time scenarios (F06) and their detection."""

import math

from failure_helpers import armed, enter

from cnc_tending.failures.severity import Severity
from cnc_tending.failures.taxonomy import FailureId
from cnc_tending.tending.cnc import CncCell
from cnc_tending.tending.cycle import Stage, StageHook


def _carry(c: CncCell, hooks: tuple[StageHook, ...]) -> float:
    """Acquire, then transport; returns the time the transport stage began."""
    enter(Stage.PREPARE_MACHINE, c, hooks)
    assert c.open_for_loading().ok
    enter(Stage.ACQUIRE_WORKPIECE, c, hooks)
    assert all(r.ok for r in c.acquire())
    start = float(c.data.time)
    enter(Stage.TRANSPORT_TO_MACHINE, c, hooks)
    c.enter_machine()
    return start


def test_f06_pulls_the_held_part_down_once_transport_starts() -> None:
    c, injector, hooks = armed(FailureId.F06, Severity.LOW)
    record = injector.log.injections[0]
    transport_start = _carry(c, hooks)
    assert record.activated and record.status == "completed"
    # The vertical lift off the tray is not transport; the load comes after.
    assert record.activation_time_s is not None
    assert record.activation_time_s > transport_start
    assert record.measurements["force_z_n"] == -10.0
    assert record.completion_time_s is not None and record.activation_time_s is not None
    assert math.isclose(record.completion_time_s - record.activation_time_s, 0.5,
                        abs_tol=1.01 * c.model.opt.timestep)
    injector.finish()

