"""Validation of options against the current physical state (item 04).

An option is valid only if every check passes; otherwise the reasons are
returned and the option is not offered to any selector:

- **declared limits** of every parameter (``Parameters.violations``);
- **grip**: the part's width across the closing direction fits the open
  gripper with a margin; for at least one closing direction a clear IK
  solution exists both above the grasp and at the grasp pose (joint
  limits and collisions, with the fingers open, as the real approach and
  alignment will check);
- **carry**: never above the free-arm limits of the validated planner;
- **insertion**: the machine is not in fault and its door is open, and a
  clear loading route exists for the held part: a seat configuration,
  straight lines seat -> above seat -> door waypoint with the part in
  hand (``CncCell.plan_branch``, the same planner the route will use).

Validation only plans; it never moves the robot or the part. Executed
motions are still checked again by the planners, the collision monitor,
the slip monitor and the machine interlocks.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np

from cnc_tending.manipulation.grasping import NEAR_PART_PAIRS
from cnc_tending.manipulation.planning import MotionContext, MotionError
from cnc_tending.manipulation.trajectory import MotionLimits
from cnc_tending.robot.collision import AllowedPairs
from cnc_tending.robot.kinematics import Pose
from cnc_tending.strategy.parameters import (
    ActionOption,
    CarryParameters,
    GripParameters,
    InsertionParameters,
)

if TYPE_CHECKING:
    from cnc_tending.strategy.cell import StrategyCell

VALIDATION_VERSION = "validation/1"
GRIPPER_OPEN_M = 0.08          # Franka Hand stroke
OPENING_MARGIN_M = 0.005


def validate(cell: StrategyCell, option: ActionOption) -> list[str]:
    p = option.parameters
    reasons = p.violations()
    if reasons:
        return reasons
    if isinstance(p, GripParameters):
        return _grip(cell, p)
    if isinstance(p, CarryParameters):
        return _carry(p)
    assert isinstance(p, InsertionParameters)
    return _insertion(cell, p)


def _carry(p: CarryParameters) -> list[str]:
    free = MotionLimits()
    out = []
    if p.speed_m_s > free.max_tcp_speed_m_s:
        out.append("faster than the free-arm limit")
    if p.acceleration_m_s2 > free.max_tcp_acceleration_m_s2:
        out.append("accelerates harder than the free-arm limit")
    return out


def _grip(cell: StrategyCell, p: GripParameters) -> list[str]:
    from cnc_tending.strategy.cell import grip_rotations

    robot = cell.manipulator
    part = robot.part_pose()
    dims = np.asarray(robot.config.workpiece.dimensions_m, dtype=float)
    previous = robot.grip
    robot.grip = p
    failures: list[str] = []
    try:
        robot.checker.set_scene(cell.data.qpos)
        free = MotionContext(finger_opening_m=0.04)
        near = MotionContext(finger_opening_m=0.04,
                             allowed=AllowedPairs.of(*NEAR_PART_PAIRS))
        for rotation in grip_rotations(p):
            closing = part.rotation.T @ rotation[:, 1]
            width = float(np.abs(closing) @ dims)
            if width > GRIPPER_OPEN_M - OPENING_MARGIN_M:
                failures.append(f"part {width * 1e3:.0f} mm wide across the fingers")
                continue
            grasp = robot._grasp_pose(part.position, rotation)
            above = Pose(grasp.position + (0, 0, robot.settings.approach_height_m),
                         rotation)
            try:
                q_above = robot.planner.configuration(above, robot.arm.q, free)
                robot.planner.configuration(grasp, q_above, near)
            except MotionError as error:
                failures.append(str(error))
                continue
            return []
    finally:
        robot.grip = previous
    return ["no reachable clear grasp: " + "; ".join(failures)]


def _insertion(cell: StrategyCell, p: InsertionParameters) -> list[str]:
    machine = cell.machine
    if machine.state.value == "fault":
        return ["machine in fault"]
    if not machine.door_open():
        return ["machine door not open"]
    if cell.robot.held is None:
        return ["no part held"]
    previous, loading = cell.insertion, cell._loading
    cell.insertion, cell._loading = p, True
    try:
        cell.plan_branch(cell.robot.tcp_pose().rotation, held=True)
    except MotionError as error:
        return [f"no clear loading route: {error}"]
    finally:
        cell.insertion, cell._loading = previous, loading
    return []
