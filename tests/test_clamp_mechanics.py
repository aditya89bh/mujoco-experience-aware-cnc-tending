"""Clamp force fidelity: measured contact force, not commanded actuator force."""

from dataclasses import replace
from pathlib import Path

import mujoco
import numpy as np
import pytest

from cnc_tending.environment.builder import build_model
from cnc_tending.environment.configuration import FixtureConfig, WorkcellConfig
from cnc_tending.environment.io import load_config
from cnc_tending.environment.reset import reset
from cnc_tending.fixtures.vise import (
    ViseState,
    command_jaw,
    fixture_contact_forces,
    vise_state,
    workpiece_geoms,
)

CLOSE_STEPS = 2500  # 5 s: worst case travel is 35 mm at 20 mm/s


def seated(name: str, **fixture: float) -> WorkcellConfig:
    """Example configuration with the part resting between the open jaws."""
    config = load_config(Path("experiments") / f"{name}.json")
    dx, dy = config.fixture.offset_m
    half_height = config.workpiece.dimensions_m[2] / 2
    return replace(
        config,
        spawn_jitter_m=0.0,
        fixture=replace(config.fixture, **fixture),
        workpiece=replace(config.workpiece, initial_position_m=(
            0.3 + dx, 0.085 + dy, 0.51 + half_height + 0.001)),
    )


def clamp(config: WorkcellConfig) -> tuple[mujoco.MjModel, mujoco.MjData, float]:
    model = build_model(config)
    data = mujoco.MjData(model)
    reset(model, data, config)
    command_jaw(model, data, 0.06)
    dof = model.joint("jaw_slide").dofadr[0]
    peak_speed = 0.0
    for _ in range(CLOSE_STEPS):
        mujoco.mj_step(model, data)
        peak_speed = max(peak_speed, abs(float(data.qvel[dof])))
    return model, data, peak_speed


def deepest_penetration(model: mujoco.MjModel, data: mujoco.MjData) -> float:
    part = workpiece_geoms(model)
    depths = [-float(c.dist) for c in data.contact[:data.ncon]
              if int(c.geom1) in part or int(c.geom2) in part]
    return max(depths, default=0.0)


@pytest.mark.parametrize("force", [100.0, 200.0, 300.0])
@pytest.mark.parametrize("name", ["billet", "cylinder", "irregular"])
def test_measured_jaw_force_matches_configured_clamp(name: str, force: float) -> None:
    config = seated(name, clamp_force_n=force)
    model, data, peak_speed = clamp(config)
    forces = fixture_contact_forces(model, data)
    assert forces.movable_jaw == pytest.approx(force, rel=0.02)
    assert forces.fixed_jaw == pytest.approx(force, rel=0.02)
    assert vise_state(model, data) is ViseState.CLAMPED
    assert deepest_penetration(model, data) < 0.003
    assert peak_speed < 1.5 * config.fixture.jaw_closing_speed_m_s
    assert np.isfinite(data.qacc).all()


@pytest.mark.parametrize("friction", [0.5, 0.8, 1.0])
def test_clamp_force_is_independent_of_friction(friction: float) -> None:
    config = seated("billet", jaw_friction=friction)
    config = replace(config, workpiece=replace(config.workpiece, friction=friction))
    model, data, _ = clamp(config)
    forces = fixture_contact_forces(model, data)
    assert forces.movable_jaw == pytest.approx(200.0, rel=0.02)
    assert forces.fixed_jaw == pytest.approx(200.0, rel=0.02)


def test_builder_applies_force_limit_and_closing_damping() -> None:
    fixture = FixtureConfig(clamp_force_n=150.0, jaw_closing_speed_m_s=0.03)
    model = build_model(WorkcellConfig(fixture=fixture))
    actuator = model.actuator("jaw_position").id
    assert tuple(model.actuator_forcerange[actuator]) == (-150.0, 150.0)
    dof = model.joint("jaw_slide").dofadr[0]
    assert model.dof_damping[dof] == pytest.approx(150.0 / 0.03)


@pytest.mark.parametrize("bad", [
    {"clamp_force_n": 49.0}, {"clamp_force_n": 501.0},
    {"jaw_closing_speed_m_s": 0.001}, {"jaw_closing_speed_m_s": 0.2},
])
def test_clamp_settings_are_validated(bad: dict[str, float]) -> None:
    with pytest.raises(ValueError):
        FixtureConfig(**bad)
