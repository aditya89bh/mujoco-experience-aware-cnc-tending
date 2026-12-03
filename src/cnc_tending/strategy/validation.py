"""Validation of options against the current physical state (item 04).

An option is valid only if every check passes; otherwise the reasons are
returned and the option is not offered to any selector:

- **declared limits** of every parameter (``Parameters.violations``);
- **grip**: the part's width across the closing direction fits the open
  gripper with a margin; for at least one closing direction a clear IK
  solution exists both above the grasp and at the grasp pose (joint
  limits and collisions, with the fingers open, as the real approach and
  alignment will check); and (validation/2) with the part held as that
  grasp would hold it, a clear loading route exists: a seat
  configuration, then straight lines to above the seat and out to the
  door waypoint, as ``CncCell.plan_branch`` plans it at transport time.
  The grip comparison (item 09) found grips that pick the part cleanly
  but leave no loading route; this is computed, not learned, so every
  controller gets it;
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

VALIDATION_VERSION = "validation/2"
ROUTE_SEEDS = 24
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
    from cnc_tending.manipulation.grasping import width_across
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
            width = width_across(robot.config.workpiece.shape.value, dims, closing)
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
            # The approach takes the first direction whose pick plans, so
            # the loading route must exist for that direction, not another.
            route = _loading_route(cell, rotation, grasp, width)
            return [route] if route else []
    finally:
        robot.grip = previous
    return ["no reachable clear grasp: " + "; ".join(failures)]


def _loading_route(cell: StrategyCell, rotation: np.ndarray, grasp: Pose,
                   width: float) -> str:
    """Empty if a loading route exists for the part held by ``grasp``."""
    from cnc_tending.manipulation.grasping import PART
    from cnc_tending.robot.collision import HeldObject
    from cnc_tending.tending.cnc import SEAT_PRESS_M, VISE_SUPPORTS

    robot, planner = cell.robot, cell.robot.planner
    part = robot.part_pose()
    in_hand = Pose(grasp.rotation.T @ (part.position - grasp.position),
                   grasp.rotation.T @ part.rotation)
    held = HeldObject(in_hand)
    target = cell.part_target(clamped=False) - (0, 0, SEAT_PRESS_M)
    seat = Pose(target - rotation @ in_hand.position, rotation)
    pairs = NEAR_PART_PAIRS
    seat_context = MotionContext(held=held, finger_opening_m=width / 2,
                                 allowed=AllowedPairs.of(*pairs, *(
                                     (PART, s) for s in VISE_SUPPORTS)),
                                 limits=robot.held_limits)
    free_context = MotionContext(held=held, finger_opening_m=width / 2,
                                 allowed=AllowedPairs.of(*pairs),
                                 limits=robot.held_limits)
    loading = cell._loading
    cell._loading = False            # validated nominal loading geometry
    # The route is used once the door is open for loading; plan it in that
    # scene (the door slide at its open position), never the closed door
    # of the moment of the grasp.
    scene = np.array(cell.data.qpos, dtype=float)
    door = cell.model.joint("door_slide").qposadr[0]
    scene[door] = max(float(scene[door]), cell.machine.settings.door_open_m)
    try:
        robot.checker.set_scene(scene)
        attempts = planner.solver.solve_all(seat, planner.solver.seeds(
            ROUTE_SEEDS, np.random.default_rng(planner.rng_seed)))
        last = "no clear seat configuration"
        for attempt in attempts:
            if not attempt.success or not planner._clear(attempt.q, seat_context):
                continue
            try:
                up = planner.linear_move(attempt.q, cell.above_seat(rotation),
                                         seat_context, "seat->above")
                planner.linear_move(up.q[-1], cell.door_via(rotation), free_context,
                                    "above->door")
            except MotionError as error:
                last = str(error)
                continue
            return ""
        return f"no loading route for this grasp: {last}"
    finally:
        cell._loading = loading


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
