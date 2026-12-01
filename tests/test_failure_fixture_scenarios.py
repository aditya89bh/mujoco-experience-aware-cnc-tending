"""Fixture-side scenarios (F04, F08, F09, F10, F12) and their detection."""

import numpy as np
from failure_helpers import armed, cell

from cnc_tending.failures.severity import Severity
from cnc_tending.failures.taxonomy import FailureId


def test_f04_moves_the_whole_vise_but_not_its_calibration() -> None:
    nominal = cell()
    c, injector, _ = armed(FailureId.F04, Severity.HIGH, direction_deg=0.0)
    c.robot.arm.step()
    shift = np.array((0.015, 0.0, 0.0))
    for geom in ("fixture_base", "vise_fixed_jaw", "jaw"):
        index = c.model.geom(geom).id
        assert np.allclose(c.data.geom_xpos[index] - nominal.data.geom_xpos[index],
                           shift, atol=1e-6), geom
    # The robot's and the machine's calibration describe the designed vise.
    assert c.vise == nominal.vise
    assert c.machine._fixture == nominal.machine._fixture
    assert np.array_equal(c.robot.checker.model.geom_pos, nominal.model.geom_pos)
    injector.finish()
    assert np.array_equal(c.model.geom_pos, nominal.model.geom_pos)
    assert np.array_equal(c.model.body_pos, nominal.model.body_pos)
