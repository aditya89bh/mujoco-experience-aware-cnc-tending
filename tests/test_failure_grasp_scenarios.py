"""Disturbances during acquisition (F05) and their detection."""

import math

from failure_helpers import armed, enter

from cnc_tending.failures.severity import Severity
from cnc_tending.failures.taxonomy import FailureId
from cnc_tending.tending.cycle import Stage


def test_f05_pushes_the_part_during_grasp_descent_for_a_bounded_time() -> None:
    c, injector, hooks = armed(FailureId.F05, Severity.HIGH, direction_deg=0.0)
    record = injector.log.injections[0]
    assert not record.activated  # waits for the grasp descent event
    enter(Stage.INITIALISE, c, hooks)
    enter(Stage.ACQUIRE_WORKPIECE, c, hooks)
    results = c.acquire()
    align = next(r for r in results if r.stage == "align")
    assert record.activated and record.status == "completed"
    assert record.activation_time_s is not None
    assert align.start_s <= record.activation_time_s <= align.end_s
    assert record.completion_time_s is not None
    assert math.isclose(record.completion_time_s - record.activation_time_s, 0.1,
                        abs_tol=c.model.opt.timestep * 1.01)
    assert math.isclose(record.measurements["force_x_n"], 30.0)
    body = c.model.body("raw_workpiece").id
    assert not c.data.xfrc_applied[body].any()
    injector.finish()
