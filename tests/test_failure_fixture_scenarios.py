"""Fixture-side scenarios (F04, F08, F09, F10, F12) and their detection."""

import mujoco
import numpy as np
import pytest
from failure_helpers import armed, cell, load

from cnc_tending.failures.detection import symptoms
from cnc_tending.failures.physics import MuJoCoPhysics
from cnc_tending.failures.severity import SEVERITY_LEVELS, Severity
from cnc_tending.failures.symptoms import SymptomKind as K
from cnc_tending.failures.taxonomy import FailureId
from cnc_tending.manipulation.grasping import StageResult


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


def test_parked_props_touch_nothing_in_the_nominal_cell() -> None:
    c = cell()
    props = {c.model.geom(name).id for name in ("fault_obstacle", "fault_debris")}
    for _ in range(300):
        c.robot.arm.step()
    touching = {g for i in range(c.data.ncon)
                for g in (c.data.contact[i].geom1, c.data.contact[i].geom2)}
    assert not props & touching
    assert all(c.data.geom_xpos[g][2] < -0.5 for g in props)


def test_f08_places_an_obstacle_the_planner_does_not_know_about() -> None:
    c, injector, _ = armed(FailureId.F08, Severity.HIGH)
    geom = c.model.geom("fault_obstacle").id
    half = c.model.geom_size[geom][0]
    record = injector.log.injections[0]
    assert half == SEVERITY_LEVELS[FailureId.F08][Severity.HIGH]["half_size_m"]
    assert np.allclose(c.model.geom_size[geom], half)
    assert np.isclose(c.model.geom_rbound[geom],
                      np.linalg.norm(c.model.geom_size[geom]))
    assert np.allclose(c.model.geom_aabb[geom][3:], half)
    position = c.data.geom_xpos[geom]
    bed = c.model.geom("machine_base").id
    bed_top = c.data.geom_xpos[bed][2] + c.model.geom_size[bed][2]
    assert np.isclose(position[2] - half, bed_top)
    assert np.isclose(record.measurements["obstacle_top_z_m"], bed_top + 2 * half)
    # The planning model still has the prop parked below the floor.
    checker = c.robot.checker
    assert checker.model.geom_pos[geom][2] < -0.5
    injector.finish()
    mujoco.mj_kinematics(c.model, c.data)
    assert c.data.geom_xpos[geom][2] < -0.5


def test_f09_puts_debris_on_the_fixture_base_under_the_seat() -> None:
    c, injector, _ = armed(FailureId.F09, Severity.MEDIUM)
    geom = c.model.geom("fault_debris").id
    base = c.model.geom("fixture_base").id
    base_top = c.data.geom_xpos[base][2] + c.model.geom_size[base][2]
    top = c.data.geom_xpos[geom][2] + c.model.geom_size[geom][2]
    assert np.isclose(top - base_top, 0.003)
    seat = c.part_target(clamped=False)
    half = c.robot.part_extents()[:2] / 2
    assert np.all(np.abs(c.data.geom_xpos[geom][:2] - seat[:2]) < half)
    assert c.robot.checker.model.geom_pos[geom][2] < -0.5
    injector.finish()


def test_props_are_placed_only_at_episode_setup() -> None:
    c = cell()
    physics = MuJoCoPhysics(c.model, c.data)
    c.robot.arm.step()
    with pytest.raises(RuntimeError, match="setup"):
        physics.place_box("fault_obstacle", (0.3, -0.24, 0.5), (0.02, 0.02, 0.02))


def test_place_box_rejects_moving_bodies_and_bad_sizes() -> None:
    c = cell()
    physics = MuJoCoPhysics(c.model, c.data)
    with pytest.raises(ValueError, match="not static"):
        physics.place_box("jaw", (0.3, 0.0, 0.5), (0.01, 0.01, 0.01))
    with pytest.raises(ValueError, match="positive"):
        physics.place_box("fault_obstacle", (0.3, 0.0, 0.5), (0.01, 0.0, 0.01))


def test_f10_twists_the_held_part_during_insertion() -> None:
    c, injector, hooks = armed(FailureId.F10, Severity.LOW)
    record = injector.log.injections[0]
    results = load(c, hooks, "insert")
    insert = next(r for r in results if r.stage == "insert")
    assert record.status == "completed" and record.activation_time_s is not None
    assert insert.start_s <= record.activation_time_s <= insert.end_s
    assert abs(record.measurements["torque_z_nm"]) == 0.1
    assert record.measurements["sign"] in (-1.0, 1.0)
    injector.finish()


def test_f10_is_rejected_for_the_cylinder() -> None:
    with pytest.raises(ValueError, match="cylinder"):
        armed(FailureId.F10, Severity.LOW, "cylinder")


def test_f12_pushes_the_part_along_the_jaws_while_they_close() -> None:
    c, injector, hooks = armed(FailureId.F12, Severity.LOW)
    record = injector.log.injections[0]
    results = load(c, hooks, "clamp")
    clamp = next(r for r in results if r.stage == "clamp")
    assert record.status == "completed" and record.activation_time_s is not None
    assert clamp.start_s <= record.activation_time_s <= clamp.end_s
    assert abs(record.measurements["force_x_n"]) == 1.0
    assert record.measurements["force_y_n"] == record.measurements["force_z_n"] == 0
    injector.finish()


def test_fixture_failure_messages_map_to_observable_symptoms() -> None:
    def kinds(stage: str, reason: str) -> list[K]:
        return [s.kind for s in symptoms([StageResult(stage, False, reason, 0.0, 1.0)])]

    assert kinds("verify_seating", "part 3.10 mm from the seat") == [K.POSE_ERROR]
    assert kinds("verify_seating", "part 2.95 mm off the fixture base") == [
        K.POSE_ERROR]
    assert kinds("verify_seating", "part tilted 3.20 deg") == [K.ORIENTATION_ERROR]
    assert kinds("verify_seating", "part yawed 4.00 deg") == [K.ORIENTATION_ERROR]
    assert kinds("verify_contact", "part not touching the fixture base") == [
        K.SUPPORT_MISSING]
    assert kinds("clamp", "jaw forces 30/31 N below 90 % of 200 N") == [
        K.CLAMP_FORCE_LOW]
    assert kinds("clamp", "clamping moved the part 6.2 mm") == [K.POSE_ERROR]
    assert kinds("clamp", "machine fault: vise did not reach clamped within "
                 "6.0 s (now closing)") == [K.VISE_STATE, K.MACHINE_FAULT]
    assert kinds("clamp", "completion condition: vise is open") == [K.VISE_STATE]
