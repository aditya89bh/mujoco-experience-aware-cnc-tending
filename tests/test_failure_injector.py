"""Failure injection interface and physics operations."""

import mujoco
import numpy as np
import pytest

from cnc_tending.environment.builder import build_model
from cnc_tending.environment.reset import reset
from cnc_tending.failures.injector import Injection
from cnc_tending.failures.physics import MuJoCoPhysics, PhysicsOps
from cnc_tending.failures.records import InjectionRecord


def _physics() -> MuJoCoPhysics:
    model = build_model()
    data = mujoco.MjData(model)
    reset(model, data)
    return MuJoCoPhysics(model, data)


def test_mujoco_physics_satisfies_the_interface_and_applies_real_forces() -> None:
    physics = _physics()
    ops: PhysicsOps = physics
    body = physics.body_id("raw_workpiece")
    start = physics.data.xpos[body].copy()
    ops.apply_wrench("raw_workpiece", (0.0, 0.0, 10.0))  # > weight: it lifts
    for _ in range(100):
        mujoco.mj_step(physics.model, physics.data)
    assert physics.data.xpos[body][2] > start[2] + 0.01
    ops.clear_wrench("raw_workpiece")
    assert not np.any(physics.data.xfrc_applied[body])
    assert ops.time_s == pytest.approx(0.2)


def test_invalid_wrenches_are_rejected() -> None:
    with pytest.raises(ValueError):
        _physics().apply_wrench("raw_workpiece", (0.0, float("nan"), 0.0))


def test_base_injection_requires_an_implementation() -> None:
    injection = Injection(InjectionRecord("F14", "low", {"force_n": 5.0}, {}))
    with pytest.raises(NotImplementedError):
        injection.activate(None)  # type: ignore[arg-type]
    assert injection.step(None)  # type: ignore[arg-type]  # one-shot by default


def test_overrides_are_restored_exactly_and_idempotently() -> None:
    physics = _physics()
    geom = physics.model.geom("workpiece").id
    friction = physics.model.geom_friction[geom].copy()
    forcerange = physics.model.actuator_forcerange[physics.model.actuator(
        "jaw_position").id].copy()
    physics.override("geom_friction", "workpiece", (0.1, 0.1, 0.01))
    physics.override("geom_friction", "workpiece", (0.05, 0.1, 0.01))
    physics.override("actuator_forcerange", "jaw_position", (-20.0, 20.0))
    physics.apply_wrench("raw_workpiece", (1.0, 0.0, 0.0))
    assert physics.model.geom_friction[geom][0] == 0.05
    physics.restore()
    physics.restore()
    assert np.array_equal(physics.model.geom_friction[geom], friction)
    assert np.array_equal(physics.model.actuator_forcerange[
        physics.model.actuator("jaw_position").id], forcerange)
    assert not np.any(physics.data.xfrc_applied)
    with pytest.raises(ValueError, match="may not be overridden"):
        physics.override("body_mass", "raw_workpiece", 10.0)


def test_timed_wrench_is_bounded_and_cleared() -> None:
    from cnc_tending.failures.injector import InjectionContext, TimedWrench
    from cnc_tending.failures.streams import RandomStreams

    class Push(TimedWrench):
        def wrench(self, ctx):  # type: ignore[no-untyped-def]
            return (3.0, 0.0, 0.0), (0.0, 0.0, 0.0)

    physics = _physics()
    ctx = InjectionContext(None, physics, RandomStreams(0), "billet")  # type: ignore[arg-type]
    push = Push(InjectionRecord("F14", "low", {}, {}), {"duration_s": 0.1})
    push.activate(ctx)
    steps = 0
    while not push.step(ctx):
        mujoco.mj_step(physics.model, physics.data)
        steps += 1
    assert steps == 50  # 0.1 s at 2 ms
    assert not np.any(physics.data.xfrc_applied)
    assert push.record.measurements["force_x_n"] == 3.0
