"""Collision checker: agreement with MuJoCo, analytic clearance, allowed pairs."""

import mujoco
import numpy as np
import pytest

from cnc_tending.environment.builder import build_model
from cnc_tending.environment.reset import reset
from cnc_tending.fixtures.vise import fixture_geometry
from cnc_tending.robot.collision import (
    AllowedPairs,
    CollisionChecker,
    HeldObject,
    PairCategory,
)
from cnc_tending.robot.ik import IKSolver
from cnc_tending.robot.kinematics import ArmKinematics, Pose

DOWN = np.diag((1.0, -1.0, -1.0))  # TCP z along world -z, fingers close along x
Scene = tuple[mujoco.MjModel, mujoco.MjData, ArmKinematics]


@pytest.fixture(scope="module")
def scene() -> Scene:
    model = build_model()
    data = mujoco.MjData(model)
    reset(model, data)
    return model, data, ArmKinematics(model)


def _live_penetration(model: mujoco.MjModel, data: mujoco.MjData,
                      robot: frozenset[int]) -> bool:
    for contact in data.contact[:data.ncon]:
        b1 = int(model.geom_bodyid[contact.geom1])
        b2 = int(model.geom_bodyid[contact.geom2])
        names = {model.body(b1).name, model.body(b2).name}
        if (contact.dist < 0 and (b1 in robot or b2 in robot)
                and names != {"left_finger", "right_finger"}):
            return True
    return False


def test_penetration_agrees_with_live_model(scene: Scene) -> None:
    model, live, kin = scene
    checker = CollisionChecker(model)
    checker.set_scene(live.qpos)
    data = mujoco.MjData(model)
    data.qpos[:] = live.qpos
    rng = np.random.default_rng(0)
    categories = set()
    for _ in range(100):
        q = rng.uniform(kin.lower, kin.upper)
        report = checker.check(q)
        data.qpos[kin.qpos_indices] = q
        mujoco.mj_forward(model, data)
        assert (not report.collision_free) == _live_penetration(
            model, data, checker.robot_bodies)
        categories |= {p.category for p in report.pairs if p.distance_m < 0}
    assert {PairCategory.SELF, PairCategory.ENVIRONMENT} <= categories


def test_checker_does_not_mutate_live_model_or_data(scene: Scene) -> None:
    model, live, kin = scene
    margins = model.geom_margin.copy()
    qpos = live.qpos.copy()
    checker = CollisionChecker(model)
    checker.check(np.zeros(7))
    assert np.array_equal(model.geom_margin, margins)
    assert np.array_equal(live.qpos, qpos)


def _held_billet_pose(kin: ArmKinematics) -> np.ndarray:
    # Billet centre 15 mm from the fixed jaw face and 20 mm above the
    # fixture base top; the TCP grips 15 mm below the part's top face.
    vise = fixture_geometry(kin.model)
    target = Pose(np.array((vise.centre_x, vise.fixed_jaw_face_y - 0.035 - 0.015,
                            vise.base_top_z + 0.020 + 0.035 + 0.020)), DOWN)
    solver = IKSolver(kin)
    for result in solver.solve_all(target, solver.seeds(30, np.random.default_rng(1))):
        if result.success:
            return result.q
    raise AssertionError("no IK solution for the analytic clearance pose")


def test_held_object_clearance_matches_analytic_gaps(scene: Scene) -> None:
    model, live, kin = scene
    checker = CollisionChecker(model)
    checker.set_scene(live.qpos)
    held = HeldObject(Pose(np.array((0.0, 0.0, 0.02)), np.eye(3)))
    report = checker.check(_held_billet_pose(kin), held=held, finger_opening_m=0.035)
    held_pairs = {(p.first, p.second): p.distance_m for p in report.pairs
                  if p.category is PairCategory.HELD_OBJECT}
    distance = {frozenset(k): v for k, v in held_pairs.items()}
    assert distance[frozenset(("workpiece", "vise_fixed_jaw"))] == pytest.approx(
        0.015, abs=5e-4)
    assert distance[frozenset(("workpiece", "fixture_base"))] == pytest.approx(
        0.020, abs=5e-4)
    # Gripping fingers are part of the grasp, not a held-object collision.
    assert not any("finger" in p.first or "finger" in p.second
                   for p in report.pairs if p.category is PairCategory.HELD_OBJECT)

    allowed = AllowedPairs.of(("raw_workpiece", "vise_fixed_jaw"))
    filtered = checker.check(_held_billet_pose(kin), held=held,
                             finger_opening_m=0.035, allowed=allowed)
    assert not any({p.first, p.second} == {"workpiece", "vise_fixed_jaw"}
                   for p in filtered.pairs)


def test_unheld_workpiece_near_fingers_is_reported(scene: Scene) -> None:
    model, live, kin = scene
    checker = CollisionChecker(model)
    checker.set_scene(live.qpos)
    # Straddle the tray part with open fingers, TCP 15 mm below its top.
    target = Pose(np.array((-0.48, -0.18, 0.51 - 0.015)), DOWN)
    solver = IKSolver(kin)
    q = next(r.q for r in solver.solve_all(
        target, solver.seeds(30, np.random.default_rng(2))) if r.success)
    report = checker.check(q, finger_opening_m=0.04)
    near_part = [p for p in report.pairs if p.category is PairCategory.WORKPIECE]
    assert near_part
    assert all(p.distance_m > 0 for p in near_part)  # fingers straddle the part
