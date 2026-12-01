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
