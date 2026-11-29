"""Physics integration checks for the foundation scene."""

import math

from cnc_tending.simulation import run


def test_workcell_steps_and_workpiece_stays_on_tray() -> None:
    result = run(500)
    assert result["sim_time_s"] == 1.0
    assert result["joints"] == 12
    assert result["actuators"] == 10
    x, y, z = result["workpiece_position_m"]
    assert math.isclose(x, -0.48, abs_tol=0.01)
    assert math.isclose(y, -0.18, abs_tol=0.01)
    assert 0.44 <= z <= 0.49


def test_zero_steps() -> None:
    assert run(0)["sim_time_s"] == 0.0
