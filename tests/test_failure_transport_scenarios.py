"""Transport-time scenarios (F06, F07, F14) and their detection."""

import math

import numpy as np
import pytest
from failure_helpers import armed, cell, enter

from cnc_tending.failures.configuration import FailureScenarioConfig
from cnc_tending.failures.engine import FailureInjector
from cnc_tending.failures.scenarios import plan
from cnc_tending.failures.scenarios.setup import handling_geoms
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


def test_f07_lowers_every_part_contact_friction_and_only_that() -> None:
    nominal = cell()
    c, injector, _ = armed(FailureId.F07, Severity.MEDIUM)
    assert injector.ctx is not None
    geoms = handling_geoms(injector.ctx)
    assert c.model.geom("workpiece").id in geoms and len(geoms) > 6
    assert np.all(c.model.geom_friction[geoms, 0] <= 0.3)
    assert np.array_equal(c.model.geom_friction[geoms, 1:],
                          nominal.model.geom_friction[geoms, 1:])
    others = np.setdiff1d(np.arange(c.model.ngeom), geoms)
    assert np.array_equal(c.model.geom_friction[others],
                          nominal.model.geom_friction[others])
    assert np.array_equal(c.model.geom_solref, nominal.model.geom_solref)
    injector.finish()
    assert np.array_equal(c.model.geom_friction, nominal.model.geom_friction)


@pytest.mark.parametrize("target", ["raw_workpiece", "hand"])
def test_f14_applies_a_bounded_force_to_the_chosen_body(target: str) -> None:
    c = cell()
    config = FailureScenarioConfig(FailureId.F14, Severity.MEDIUM,
                                   {"direction_deg": 90.0}, options={"target": target})
    injector = FailureInjector([plan(config, "billet")])
    hooks = injector.attach(c, "billet", 0)
    record = injector.log.injections[0]
    body = c.model.body(target).id
    seen = []
    c.robot.arm.step_hooks.append(
        lambda data: seen.append(float(np.linalg.norm(data.xfrc_applied[body]))))
    _carry(c, hooks)
    assert record.status == "completed"
    assert math.isclose(record.measurements["force_y_n"], 20.0)
    assert max(seen) == pytest.approx(20.0)
    assert not c.data.xfrc_applied.any()
    injector.finish()


def test_f14_rejects_an_unknown_target() -> None:
    config = FailureScenarioConfig(FailureId.F14, Severity.LOW,
                                   options={"target": "door"})
    with pytest.raises(ValueError, match="target"):
        plan(config, "billet")
