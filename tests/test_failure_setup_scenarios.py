"""Setup-time environmental variation scenarios (F01-F03)."""

import math

import numpy as np
import pytest
from failure_helpers import armed, cell, enter

from cnc_tending.failures.physics import MuJoCoPhysics
from cnc_tending.failures.severity import SEVERITY_LEVELS, Severity
from cnc_tending.failures.taxonomy import FailureId
from cnc_tending.tending.cycle import Stage


def _part_xy(c: object) -> np.ndarray:
    return np.asarray(c.data.body("raw_workpiece").xpos[:2]).copy()  # type: ignore[attr-defined]


def test_setup_pose_changes_are_refused_once_the_episode_runs() -> None:
    c = cell()
    physics = MuJoCoPhysics(c.model, c.data)
    c.robot.arm.step()
    with pytest.raises(RuntimeError, match="episode setup"):
        physics.place_free_body("workpiece_free", (0, 0, 1), (1, 0, 0, 0))


@pytest.mark.parametrize("severity", list(Severity))
def test_f01_displaces_the_part_by_the_severity_distance(severity: Severity) -> None:
    nominal = _part_xy(cell())
    c, injector, _ = armed(FailureId.F01, severity, direction_deg=90.0)
    record = injector.log.injections[0]
    assert record.activated and record.activation_time_s == 0.0
    distance = SEVERITY_LEVELS[FailureId.F01][severity]["displacement_m"]
    assert np.allclose(_part_xy(c) - nominal, (0.0, distance), atol=1e-9)
    assert math.isclose(record.measurements["shift_y_m"], distance)


def test_f01_direction_comes_from_the_failure_stream_deterministically() -> None:
    first = armed(FailureId.F01, Severity.LOW, seed=7)
    second = armed(FailureId.F01, Severity.LOW, seed=7)
    other = armed(FailureId.F01, Severity.LOW, seed=8)
    angle = [run[1].log.injections[0].measurements["direction_deg"]
             for run in (first, second, other)]
    assert angle[0] == angle[1] != angle[2]


def test_f01_part_rests_on_the_tray_and_the_controller_acquires_it() -> None:
    c, injector, hooks = armed(FailureId.F01, Severity.MEDIUM, direction_deg=0.0)
    enter(Stage.INITIALISE, c, hooks)
    results = c.acquire()
    assert all(r.ok for r in results), [r.reason for r in results if not r.ok]
    log = injector.finish()
    assert log.injections[0].status == "completed"


@pytest.mark.parametrize("part", ["billet", "irregular"])
def test_f02_rotates_the_part_about_z_in_place(part: str) -> None:
    nominal = cell(part)
    c, injector, _ = armed(FailureId.F02, Severity.MEDIUM, part)
    record = injector.log.injections[0]
    turned = record.measurements["yaw_deg"] - record.measurements["nominal_yaw_deg"]
    assert math.isclose(turned, 15.0, abs_tol=1e-6)
    assert np.allclose(_part_xy(c), _part_xy(nominal), atol=1e-12)


def test_f02_is_rejected_for_the_rotationally_symmetric_cylinder() -> None:
    with pytest.raises(ValueError, match="cylinder"):
        armed(FailureId.F02, Severity.LOW, "cylinder")


def test_f03_moves_tray_and_part_together_and_restores_the_tray() -> None:
    nominal = cell()
    tray = nominal.model.geom("input_tray").id
    c, injector, _ = armed(FailureId.F03, Severity.MEDIUM, direction_deg=180.0)
    expected = np.array((-0.03, 0.0))
    assert np.allclose(c.data.geom_xpos[tray][:2] - nominal.data.geom_xpos[tray][:2],
                       expected, atol=1e-9)
    assert np.allclose(_part_xy(c) - _part_xy(nominal), expected, atol=1e-9)
    for _ in range(200):  # the part rests on the moved tray
        c.robot.arm.step()
    assert np.allclose(_part_xy(c) - _part_xy(nominal), expected, atol=1e-4)
    assert c.robot.touching("input_tray")
    # The controller's planning model keeps the designed tray position.
    assert np.allclose(c.robot.checker.model.geom_pos[tray],
                       nominal.model.geom_pos[tray])
    injector.finish()
    assert np.array_equal(c.model.geom_pos[tray], nominal.model.geom_pos[tray])
