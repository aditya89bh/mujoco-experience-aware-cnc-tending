import numpy as np
import pytest

from cnc_tending.phase8.observation import ACCURATE, Observer, observed_cell
from cnc_tending.strategy.cell import StrategyCell
from cnc_tending.strategy.variations import PhysicalVariation, build_part


def _cell(observer: Observer) -> StrategyCell:
    model, data = build_part("billet", 7001, PhysicalVariation(yaw_deg=3.0))
    return observed_cell(model, data, 5.0, None, observer)


def test_accurate_observation_equals_the_simulator() -> None:
    cell = _cell(Observer(ACCURATE, 7001))
    assert ACCURATE.exact
    assert cell.context() == cell.true_context()
    view, true = cell.part_view(), cell.true_part_view()
    assert view.xy_m == true.xy_m and view.yaw_offset_deg == true.yaw_offset_deg


def test_observing_never_changes_the_simulation() -> None:
    cell = _cell(Observer(ACCURATE, 7001))
    before = (cell.data.qpos.copy(), cell.data.qvel.copy(), cell.data.time)
    for key in ("grip", "carry", "insertion"):
        cell.observation_key = key
        cell.context()
        cell.part_view()
    assert np.array_equal(before[0], cell.data.qpos)
    assert np.array_equal(before[1], cell.data.qvel) and before[2] == cell.data.time


def test_draws_depend_only_on_seed_and_key() -> None:
    a, b = Observer(ACCURATE, 7001), Observer(ACCURATE, 7001)
    for name, values in a.draw("grip").values.items():
        assert np.array_equal(values, b.draw("grip").values[name])
    if a.draw("grip").values:
        first = next(iter(a.draw("grip").values))
        assert not np.array_equal(a.draw("grip")[first], a.draw("carry")[first])
    with pytest.raises(KeyError):
        a.draw("grip")["no-such-channel"]


def test_position_errors_follow_the_draw() -> None:
    from cnc_tending.phase8.observation import ObservationModel

    model = ObservationModel("p", part_position_m=0.002, fixture_position_m=0.003,
                             tcp_position_m=0.001, extent_m=0.001)
    cell = _cell(Observer(model, 7001))
    cell.observation_key = "grip"
    seen, true = cell.context(), cell.true_context()
    z = cell.observer.draw("grip")["position"]
    assert seen["part_x_m"] - true["part_x_m"] == pytest.approx(0.002 * z[0])
    assert seen["fixture_jaw_y_m"] - true["fixture_jaw_y_m"] == pytest.approx(
        0.003 * z[3])
    assert seen["extent_z_m"] - true["extent_z_m"] == pytest.approx(0.001 * z[9])
    assert cell.part_view().xy_m[1] == pytest.approx(seen["part_y_m"])
    assert seen["shape"] == true["shape"] and not model.exact


def test_orientation_errors_give_valid_rotations_and_angles() -> None:
    import math

    from cnc_tending.phase8.observation import ObservationModel, rotation, tilt_of

    r = rotation(np.array([0.02, -0.01, 0.03]))
    assert np.allclose(r @ r.T, np.eye(3)) and np.linalg.det(r) == pytest.approx(1.0)
    assert tilt_of(rotation(np.array([0.05, 0.0, 0.0]))) == pytest.approx(0.05)
    model = ObservationModel("o", orientation_rad=math.radians(2.0))
    cell = _cell(Observer(model, 7001))
    cell.observation_key = "grip"
    seen, true = cell.context(), cell.true_context()
    view, true_view = cell.part_view(), cell.true_part_view()
    assert np.allclose(view.rotation @ view.rotation.T, np.eye(3))
    turn = seen["part_yaw_rad"] - true["part_yaw_rad"]
    assert view.yaw_offset_deg - true_view.yaw_offset_deg == pytest.approx(
        math.degrees(turn), abs=1e-9)
    assert seen["part_tilt_rad"] >= 0.0
    assert seen["part_tilt_rad"] != true["part_tilt_rad"]


def test_force_errors_apply_only_to_held_readings() -> None:
    from cnc_tending.phase8.observation import Draw, ObservationModel, _force

    model = ObservationModel("f", force_fraction=0.1, force_bias=-0.05, slip_m=0.0005)
    draw = Draw(7001, "carry")
    z = draw["force"]
    held = {"held": True, "finger_force_n": 40.0, "lift_slip_m": 0.001}
    _force(held, {}, draw, model)
    assert held["finger_force_n"] == pytest.approx(40.0 * (0.95 + 0.1 * z[0]))
    assert held["lift_slip_m"] == pytest.approx(max(0.0, 0.001 + 0.0005 * z[1]))
    free = {"held": False}
    _force(free, {}, draw, model)
    assert free == {"held": False}
    unmeasured = {"held": True, "finger_force_n": 0.0, "lift_slip_m": float("nan")}
    _force(unmeasured, {}, draw, model)
    assert unmeasured["finger_force_n"] == 0.0
    assert unmeasured["lift_slip_m"] != unmeasured["lift_slip_m"]


def test_delayed_observation_uses_measurements_that_old() -> None:
    from cnc_tending.phase8.observation import SAMPLE_STEPS, ObservationModel

    model = ObservationModel("d", delay_s=0.1)
    cell = _cell(Observer(model, 7001))
    cell.observation_key = "grip"
    assert cell.context() == cell.true_context()       # nothing that old yet
    assert cell.observer.delayed_from_s is None
    for _ in range(200):
        cell.robot.arm.step()
    cell.context()
    now, when = float(cell.data.time), cell.observer.delayed_from_s
    assert when is not None
    window = SAMPLE_STEPS * float(cell.model.opt.timestep)
    assert now - 0.1 - window - 1e-9 <= when <= now - 0.1 + 1e-9
