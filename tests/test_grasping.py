"""Physical grasp, transport and release primitives, and failure detection.

Successful trials use only actuators and stepping. The failure tests change
simulator state between stages (test setup) or apply an external force, to
check that each verification detects the fault.
"""

from dataclasses import replace
from pathlib import Path

import mujoco
import numpy as np
import pytest

from cnc_tending.analysis.grasp_eval import run_trial
from cnc_tending.environment.builder import build_model
from cnc_tending.environment.io import load_config
from cnc_tending.environment.reset import reset
from cnc_tending.manipulation.grasping import Manipulator


@pytest.mark.parametrize("part", ["billet", "cylinder", "irregular"])
def test_grasp_hold_and_release_succeed_physically(part: str) -> None:
    trial = run_trial(part, seed=3)
    assert trial.success, f"{trial.failed_stage}: {trial.reason}"
    stages = {s.stage: s for s in trial.stages}
    verify = stages["close_and_verify"].metrics
    assert min(verify["left_force_n"], verify["right_force_n"]) >= 10.0
    assert trial.hold_slip_m < 0.003
    assert stages["lift"].metrics["slip_m"] < 0.003
    assert stages["lift"].metrics["max_tracking_error_m"] < 0.005
    assert stages["release"].metrics["finger_force_n"] == 0.0


def _ready(part: str = "billet") -> tuple[mujoco.MjModel, mujoco.MjData, Manipulator]:
    config = replace(load_config(Path("experiments") / f"{part}.json"), seed=0)
    model = build_model(config)
    data = mujoco.MjData(model)
    reset(model, data)
    robot = Manipulator(model, data)
    for stage in (robot.open_gripper, robot.approach):
        assert stage().ok
    return model, data, robot


def _move_part(model: mujoco.MjModel, data: mujoco.MjData, dx: float) -> None:
    adr = model.joint("workpiece_free").qposadr[0]
    data.qpos[adr] += dx
    mujoco.mj_forward(model, data)


def test_empty_grasp_is_detected() -> None:
    model, data, robot = _ready()
    assert robot.align().ok
    _move_part(model, data, 0.15)  # test setup: the part is no longer there
    result = robot.close_and_verify()
    assert not result.ok and "both fingers" in result.reason
    assert robot.held is None


def test_slip_during_lift_is_detected() -> None:
    model, data, robot = _ready()
    for stage in (robot.align, robot.close_and_verify):
        assert stage().ok
    # External disturbance well above the 2 x 20 N x 0.8 friction capacity.
    data.xfrc_applied[model.body("raw_workpiece").id, 2] = -60.0
    result = robot.lift()
    assert not result.ok
    assert "slipped" in result.reason or "lost two-finger contact" in result.reason


def test_fingers_pushing_the_part_are_detected() -> None:
    # Test setup: force a grasp across the irregular part's 80 mm side, which
    # the 80 mm open fingers cannot straddle. (align re-targets a part that
    # merely moved, so that case is not a fault.)
    _, _, robot = _ready("irregular")
    assert robot.grasp_rotation is not None
    extents = robot.part_extents()
    wide = 0 if extents[0] > extents[1] else 1
    closing = np.zeros(3)
    closing[wide] = 1.0
    z = np.array((0.0, 0.0, -1.0))
    robot.grasp_rotation = np.column_stack((np.cross(closing, z), closing, z))
    result = robot.align()
    assert not result.ok
    assert "pushed" in result.reason or "contact" in result.reason


def test_release_onto_the_wrong_support_is_detected() -> None:
    model, data, robot = _ready()
    for stage in (robot.align, robot.close_and_verify, robot.lift):
        assert stage().ok
    result = robot.release("output_tray")
    assert not result.ok and "not resting on output_tray" in result.reason
    assert np.isfinite(result.metrics["part_speed_m_s"])
