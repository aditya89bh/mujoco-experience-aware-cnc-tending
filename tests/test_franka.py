"""Robot integration: structure, limits, actuation, reset and placement."""

import math
from importlib.resources import files

import mujoco
import numpy as np

from cnc_tending.environment.builder import build_model
from cnc_tending.environment.reset import ARM_HOME, reset
from cnc_tending.robot.franka import arm_state


def test_panda_joints_actuators_and_home() -> None:
    model = build_model()
    data = mujoco.MjData(model)
    reset(model, data)
    states = arm_state(model, data)
    assert len(states) == 7
    assert len({state.name for state in states}) == 7
    assert all(state.lower_limit <= state.position <= state.upper_limit
               for state in states)
    assert all(math.isclose(state.position, expected, abs_tol=1e-6)
               for state, expected in zip(states, ARM_HOME, strict=True))
    assert model.nu == 10  # 7 arm + 1 gripper + door + vise
    for index in range(1, 8):
        joint = model.joint(f"joint{index}")
        actuator = model.actuator(f"actuator{index}")
        assert actuator.trnid[0] == joint.id
        assert tuple(model.actuator_ctrlrange[actuator.id]) == tuple(
            model.jnt_range[joint.id]
        )
    assert tuple(model.actuator_ctrlrange[model.actuator("actuator8").id]) == (0, 255)
    assert all(math.isclose(data.qpos[model.joint(name).qposadr[0]], 0.04)
               for name in ("finger_joint1", "finger_joint2"))


def test_each_arm_actuator_moves_toward_target_and_reset_restores_home() -> None:
    model = build_model()
    data = mujoco.MjData(model)
    for index in range(1, 8):
        reset(model, data)
        joint = model.joint(f"joint{index}")
        actuator = model.actuator(f"actuator{index}")
        initial = float(data.qpos[joint.qposadr[0]])
        lower, upper = model.actuator_ctrlrange[actuator.id]
        target = min(upper - 0.1, max(lower + 0.1, initial + 0.15))
        data.ctrl[actuator.id] = target
        for _ in range(250):
            mujoco.mj_step(model, data)
        actual = float(data.qpos[joint.qposadr[0]])
        assert actual > initial + 0.08
        assert abs(actual - target) < 0.05
        reset(model, data)
        assert math.isclose(data.qpos[joint.qposadr[0]], initial, abs_tol=1e-9)
        assert data.time == 0


def test_gripper_closes_and_reopens() -> None:
    model = build_model()
    data = mujoco.MjData(model)
    reset(model, data)
    gripper = model.actuator("actuator8")
    data.ctrl[gripper.id] = 0
    for _ in range(500):
        mujoco.mj_step(model, data)
    assert all(data.qpos[model.joint(name).qposadr[0]] < 0.005
               for name in ("finger_joint1", "finger_joint2"))
    data.ctrl[gripper.id] = 255
    for _ in range(500):
        mujoco.mj_step(model, data)
    assert all(data.qpos[model.joint(name).qposadr[0]] > 0.035
               for name in ("finger_joint1", "finger_joint2"))


def test_standalone_panda_joint_limit_rejects_out_of_range_command() -> None:
    path = files("cnc_tending.models").joinpath("franka/panda.xml")
    model = mujoco.MjModel.from_xml_path(str(path))
    data = mujoco.MjData(model)
    mujoco.mj_resetDataKeyframe(model, data, 0)
    data.ctrl[model.actuator("actuator1").id] = 100.0
    for _ in range(1000):
        mujoco.mj_step(model, data)
    joint = model.joint("joint1")
    assert data.qpos[joint.qposadr[0]] <= model.jnt_range[joint.id, 1] + 1e-5


def test_initial_placement_and_reachable_fixture_pose() -> None:
    model = build_model()
    data = mujoco.MjData(model)
    reset(model, data)
    assert np.allclose(data.xpos[model.body("link0").id], (-0.25, -0.42, 0.41))
    robot_bodies = {model.body(name).id for name in (
        "link0", "link1", "link2", "link3", "link4", "link5", "link6",
        "link7", "hand", "left_finger", "right_finger")}
    assert not any(
        model.geom_bodyid[contact.geom1] in robot_bodies
        or model.geom_bodyid[contact.geom2] in robot_bodies
        for contact in data.contact
    )
    # Kinematically sampled pose near the fixture with the door open. This
    # validates one configuration, not a collision-checked trajectory.
    data.qpos[model.joint("door_slide").qposadr[0]] = 0.48
    fixture_pose = (-0.26180054, 1.73990699, 1.53828729, -1.65670943,
                    0.07014647, 2.85341584, 2.55149024)
    for index, position in enumerate(fixture_pose, 1):
        joint = model.joint(f"joint{index}")
        data.qpos[joint.qposadr[0]] = position
    mujoco.mj_forward(model, data)
    assert np.linalg.norm(data.xpos[model.body("hand").id]
                          - np.array((0.3, 0.07, 0.65))) < 0.015
    assert all(contact.dist >= -0.005 for contact in data.contact)
