"""CNC machine controller: transitions, physical interlocks, door safety, timing.

Tests place the part directly on the fixture (test setup only); the robot
stays at its home posture, outside the machine. Robot-driven loading and
unloading are covered by the tending tests.
"""

from collections.abc import Callable

import mujoco
import numpy as np
import pytest

from cnc_tending.environment.builder import build_model
from cnc_tending.environment.reset import reset
from cnc_tending.fixtures.vise import (
    ViseState,
    fixture_contact_forces,
    fixture_geometry,
)
from cnc_tending.machine.controller import (
    InterlockError,
    MachineController,
    MachineSettings,
    MachineState,
)
from cnc_tending.robot.franka import HOME_POSTURE
from cnc_tending.robot.ik import IKSolver
from cnc_tending.robot.kinematics import ArmKinematics, Pose


def _machine(**settings: float) -> MachineController:
    model = build_model()
    data = mujoco.MjData(model)
    reset(model, data)

    def step() -> None:
        mujoco.mj_step(model, data)

    return MachineController(model, data, step, MachineSettings(**settings))


def _seat_part(machine: MachineController) -> None:
    """Test setup: put the billet on the fixture base against the fixed jaw."""
    model, data = machine.model, machine.data
    vise = fixture_geometry(model)
    adr = model.joint("workpiece_free").qposadr[0]
    data.qpos[adr:adr + 3] = (vise.centre_x, vise.fixed_jaw_face_y - 0.036,
                              vise.base_top_z + 0.0355)
    data.qvel[:] = 0.0
    for _ in range(100):
        machine.step()


def _loaded(**settings: float) -> MachineController:
    machine = _machine(**settings)
    machine.open_door_for_loading()
    _seat_part(machine)
    machine.confirm_loaded()
    return machine


def _expect_rejected(machine: MachineController, action: Callable[[], None],
                     match: str) -> None:
    before = machine.state
    with pytest.raises(InterlockError, match=match):
        action()
    assert machine.state is before


def test_full_legal_sequence_is_physically_verified() -> None:
    machine = _loaded(machining_duration_s=0.5)
    assert machine.door_open() and machine.vise() is ViseState.OPEN
    machine.clamp()
    assert machine.state is MachineState.CLAMPED
    forces = fixture_contact_forces(machine.model, machine.data)
    assert min(forces.movable_jaw, forces.fixed_jaw) > 100.0
    machine.close_door()
    assert machine.state is MachineState.DOOR_CLOSED and machine.door_closed()
    machine.start_machining()
    start = machine.data.time
    machine.run_machining()
    assert machine.state is MachineState.MACHINING_COMPLETE
    assert machine.data.time - start == pytest.approx(0.5, abs=0.003)
    machine.open_door_for_unloading()
    assert machine.state is MachineState.READY_FOR_UNLOADING and machine.door_open()
    assert machine.vise() is ViseState.CLAMPED
    assert [t.event for t in machine.history] == [
        "open_door_for_loading", "confirm_loaded", "clamp", "close_door",
        "start_machining", "complete_machining", "open_door_for_unloading"]


def test_empty_door_cycle_returns_to_idle() -> None:
    machine = _machine()
    machine.open_door_for_loading()
    machine.close_door_empty()
    assert machine.state is MachineState.IDLE and machine.door_closed()


def test_illegal_transitions_are_rejected_without_state_change() -> None:
    machine = _machine()
    for action in (machine.confirm_loaded, machine.clamp, machine.close_door,
                   machine.start_machining, machine.open_door_for_unloading,
                   machine.unclamp, machine.confirm_unloaded, machine.run_machining,
                   machine.acknowledge_fault):
        _expect_rejected(machine, action, "not allowed|not running|no fault")
    assert machine.door_closed() and not machine.history


def test_door_stays_closed_during_machining_and_stop_is_safe() -> None:
    machine = _loaded(machining_duration_s=0.2)
    machine.clamp()
    machine.close_door()
    machine.start_machining()
    _expect_rejected(machine, machine.open_door_for_unloading, "not allowed")
    machine.stop_machining("operator stop")
    assert machine.state is MachineState.FAULT and machine.door_closed()
    _expect_rejected(machine, machine.open_door_for_unloading, "not allowed")


def test_loading_interlocks_check_physical_conditions() -> None:
    machine = _machine()
    machine.open_door_for_loading()
    _expect_rejected(machine, machine.confirm_loaded, "no part resting")
    _seat_part(machine)
    machine.confirm_loaded()
    machine.clamp()
    # Test setup: the arm is moved into the machine before the door closes.
    kin = ArmKinematics(machine.model)
    vise = fixture_geometry(machine.model)
    inside = IKSolver(kin).solve_from(
        Pose(np.array((vise.centre_x, -0.15, 0.75)), np.diag((1.0, -1.0, -1.0))),
        np.array(HOME_POSTURE))
    assert inside.success
    machine.data.qpos[kin.qpos_indices] = inside.q
    mujoco.mj_forward(machine.model, machine.data)
    _expect_rejected(machine, machine.close_door, "robot or loose part")


def test_fixture_contact_does_not_mask_bad_seating() -> None:
    machine = _machine()
    machine.open_door_for_loading()
    _seat_part(machine)
    adr = machine.model.joint("workpiece_free").qposadr[0]
    machine.data.qpos[adr] += 0.01  # test setup: 10 mm lateral placement error
    mujoco.mj_forward(machine.model, machine.data)
    assert machine.part_on_fixture()
    error, tilt = machine.seating()
    assert error > 0.002 and tilt < machine.settings.max_tilt_rad
    _expect_rejected(machine, machine.confirm_loaded, "not seated")


def test_occupied_fixture_and_open_door_block_unsafe_requests() -> None:
    machine = _machine()
    _seat_part(machine)
    _expect_rejected(machine, machine.open_door_for_loading, "fixture is not empty")
    machine = _loaded()
    machine.clamp()
    machine.close_door()
    machine.data.qpos[machine.model.joint("door_slide").qposadr[0]] = 0.1  # setup
    mujoco.mj_forward(machine.model, machine.data)
    _expect_rejected(machine, machine.start_machining, "door is not closed")


def test_unclamp_requires_a_verified_robot_grasp() -> None:
    machine = _loaded(machining_duration_s=0.1)
    machine.clamp()
    machine.close_door()
    machine.start_machining()
    machine.run_machining()
    machine.open_door_for_unloading()
    _expect_rejected(machine, machine.unclamp, "grasp on the part is not verified")
    assert machine.vise() is ViseState.CLAMPED


def test_door_obstruction_stops_the_door() -> None:
    machine = _machine()
    machine.open_door_for_loading()
    # Test setup: the arm holds its TCP in the door's closing plane. The
    # interlock rejects closing first; the door's own obstruction detection
    # is then checked directly as a second, independent layer.
    kin = ArmKinematics(machine.model)
    reach = IKSolver(kin).solve_from(
        Pose(np.array((0.12, -0.335, 0.75)), np.diag((1.0, -1.0, -1.0))),
        np.array(HOME_POSTURE))
    assert reach.success
    machine.data.qpos[kin.qpos_indices] = reach.q
    for index in range(7):
        machine.data.ctrl[machine.model.actuator(f"actuator{index + 1}").id] = \
            reach.q[index]
    mujoco.mj_forward(machine.model, machine.data)
    _expect_rejected(machine, machine.close_door_empty, "robot")
    failure = machine._move_door(0.0)
    assert failure is not None and "obstructed by" in failure
    stopped = machine.door_position()
    for _ in range(250):
        machine.step()
    assert stopped > 0.05 and abs(machine.door_position() - stopped) < 0.01


def test_door_timeout_faults() -> None:
    machine = _machine(door_timeout_s=0.2)
    machine.open_door_for_loading()
    assert machine.state is MachineState.FAULT
    assert "did not reach" in machine.fault_reason


def test_door_or_clamp_lost_during_machining_faults() -> None:
    machine = _loaded(machining_duration_s=1.0)
    machine.clamp()
    machine.close_door()
    machine.start_machining()
    original = machine.step

    def tamper() -> None:  # test setup: the door is commanded open mid-cycle
        machine.data.ctrl[machine.model.actuator("door_position").id] = 0.48
        original()

    machine.step = tamper
    machine.run_machining()
    assert machine.state is MachineState.FAULT
    assert "door left the closed position" in machine.fault_reason


def test_transitions_are_deterministic() -> None:
    times = []
    for _ in range(2):
        machine = _loaded(machining_duration_s=0.3)
        machine.clamp()
        machine.close_door()
        machine.start_machining()
        machine.run_machining()
        times.append([t.time_s for t in machine.history])
    assert times[0] == times[1]


def test_machining_duration_is_validated() -> None:
    with pytest.raises(ValueError):
        MachineSettings(machining_duration_s=0.0)
