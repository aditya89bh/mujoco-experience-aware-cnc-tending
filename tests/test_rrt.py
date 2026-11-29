"""RRT-Connect routing and TCP-limited joint trajectories."""

import mujoco
import numpy as np
import pytest

from cnc_tending.environment.builder import build_model
from cnc_tending.environment.reset import reset
from cnc_tending.manipulation.planning import MotionContext, MotionError, MotionPlanner
from cnc_tending.manipulation.trajectory import MotionLimits, joint_trajectory
from cnc_tending.robot.collision import CollisionChecker
from cnc_tending.robot.franka import HOME_POSTURE
from cnc_tending.robot.ik import IKSolver
from cnc_tending.robot.kinematics import ArmKinematics, Pose
from cnc_tending.robot.rrt import RRTSettings, edge_valid, rrt_connect

LOWER = -np.ones(7)
UPPER = np.ones(7)


def _wall(q: np.ndarray) -> bool:
    """Synthetic obstacle: a slab in joint 0 except for a gap at joint 1 > 0.6."""
    return not (abs(q[0]) < 0.1 and q[1] < 0.6)


def test_rrt_routes_around_an_obstacle_deterministically() -> None:
    start, goal = np.full(7, -0.5) * [1, 0, 0, 0, 0, 0, 0], np.zeros(7)
    start[0], goal[0] = -0.5, 0.5
    assert not edge_valid(start, goal, _wall, 0.02)
    first = rrt_connect(start, goal, LOWER, UPPER, _wall, np.random.default_rng(3))
    second = rrt_connect(start, goal, LOWER, UPPER, _wall, np.random.default_rng(3))
    assert first is not None and second is not None
    assert all(np.array_equal(a, b) for a, b in zip(first, second, strict=True))
    assert np.allclose(first[0], start) and np.allclose(first[-1], goal)
    assert all(edge_valid(a, b, _wall, 0.02)
               for a, b in zip(first, first[1:], strict=False))


def test_rrt_reports_failure_for_invalid_endpoints() -> None:
    start = np.zeros(7)  # inside the slab
    assert rrt_connect(start, np.full(7, 0.5), LOWER, UPPER, _wall,
                       np.random.default_rng(0), RRTSettings(max_iterations=50)) is None


@pytest.fixture(scope="module")
def planner() -> MotionPlanner:
    model = build_model()
    data = mujoco.MjData(model)
    reset(model, data)
    checker = CollisionChecker(model)
    checker.set_scene(data.qpos)
    return MotionPlanner(IKSolver(ArmKinematics(model)), checker, MotionLimits(), 0.002)


def test_joint_moves_respect_tcp_speed_and_acceleration(planner: MotionPlanner) -> None:
    kin = planner.solver.kin
    slow = MotionLimits(max_tcp_speed_m_s=0.1, max_tcp_acceleration_m_s2=0.3)
    goal = np.array(HOME_POSTURE) + (1.2, 0.3, 0, 0.3, 0, 0, 0)
    trajectory = joint_trajectory([np.array(HOME_POSTURE), goal], slow, 0.002,
                                  kin=kin)
    tcp = np.array([kin.forward(q).position for q in trajectory.q])
    velocity = np.diff(tcp, axis=0) / np.diff(trajectory.times)[:, None]
    assert np.linalg.norm(velocity, axis=1).max() <= 0.1 * 1.02
    unlimited = joint_trajectory([np.array(HOME_POSTURE), goal], slow, 0.002)
    assert trajectory.duration > unlimited.duration


def test_joint_route_finds_a_detour_when_the_direct_move_collides(
        planner: MotionPlanner) -> None:
    # From above the input tray to the door-side pose used for vise loading:
    # the straight joint sweep passes through the machine (validated, so it
    # is rejected), and the route must go around.
    free = MotionContext(finger_opening_m=0.04)
    c, s30 = np.cos(np.radians(30.0)), np.sin(np.radians(30.0))
    down_x = np.array([[0.0, 1.0, 0.0], [1.0, 0.0, 0.0], [0.0, 0.0, -1.0]])
    tilted = np.array([[1.0, 0, 0], [0, c, -s30], [0, s30, c]]) @ down_x
    start = planner.configuration(Pose(np.array((-0.48, -0.18, 0.62)), tilted),
                                  np.array(HOME_POSTURE), free)
    goal = planner.configuration(Pose(np.array((0.30, -0.42, 0.66)), tilted),
                                 np.array(HOME_POSTURE), free)
    with pytest.raises(MotionError, match="collision|clearance"):
        planner.joint_move(start, goal, free)
    route = planner.joint_route(start, goal, free, "detour")
    assert np.allclose(route.q[0], start) and np.allclose(route.q[-1], goal)
    assert "detour[1]" in route.label  # at least one intermediate waypoint
