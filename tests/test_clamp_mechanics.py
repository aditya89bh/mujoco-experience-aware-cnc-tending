"""Clamp force fidelity: measured contact force, not commanded actuator force."""

from dataclasses import replace
from pathlib import Path

import mujoco
import numpy as np
import pytest

from cnc_tending.environment.builder import build_model
from cnc_tending.environment.configuration import (
    FixtureConfig,
    Solver,
    WorkcellConfig,
)
from cnc_tending.environment.io import load_config
from cnc_tending.environment.reset import reset
from cnc_tending.fixtures.vise import (
    ViseState,
    command_jaw,
    fixture_contact_forces,
    fixture_geometry,
    vise_state,
    workpiece_geoms,
)

VISE = fixture_geometry(build_model())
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
            VISE.centre_x + dx, VISE.fixed_jaw_face_y - 0.05 + dy,
            VISE.base_top_z + half_height + 0.001)),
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
    # The fixed jaw reacts the movable jaw's force less whatever friction the
    # base carries (static indeterminacy). With torsional friction on the
    # cylinder's line contacts the base carries up to about 3.4 N at 100 N.
    base_friction = config.workpiece.friction * forces.base
    assert abs(forces.fixed_jaw - forces.movable_jaw) <= base_friction + 0.02 * force
    assert vise_state(model, data) is ViseState.CLAMPED
    # Contact stiffness is bounded by the timestep (solref 0.004 = 2 dt). The
    # cylinder's line contact at 300 N is the worst case; see docs/PHYSICS.md.
    assert deepest_penetration(model, data) < (0.003 if force <= 200 else 0.0045)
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


DISTURBANCE_N = 20.0
DISTURBANCE_STEPS = 1000  # 2 s of sustained load


@pytest.mark.parametrize("axis", [0, 2], ids=["along_jaws", "upward"])
@pytest.mark.parametrize("name", ["billet", "cylinder", "irregular"])
def test_clamped_part_holds_under_sustained_20n_disturbance(name: str,
                                                            axis: int) -> None:
    model, data, _ = clamp(seated(name))
    body = model.body("raw_workpiece").id
    start = data.xpos[body].copy()
    data.xfrc_applied[body, axis] = DISTURBANCE_N
    for _ in range(DISTURBANCE_STEPS):
        mujoco.mj_step(model, data)
    assert np.linalg.norm(data.xpos[body] - start) < 0.001
    assert vise_state(model, data) is ViseState.CLAMPED


def test_low_friction_clamp_reports_consistent_force_and_holds() -> None:
    # With pyramidal cones this case reported ~33 N for a 200 N clamp and
    # the part was ejected; elliptic cones keep force and holding consistent.
    config = seated("billet", jaw_friction=0.3)
    config = replace(config, workpiece=replace(config.workpiece, friction=0.3))
    model, data, _ = clamp(config)
    forces = fixture_contact_forces(model, data)
    assert forces.movable_jaw == pytest.approx(200.0, rel=0.02)
    body = model.body("raw_workpiece").id
    start = data.xpos[body].copy()
    data.xfrc_applied[body, 0] = DISTURBANCE_N
    for _ in range(DISTURBANCE_STEPS):
        mujoco.mj_step(model, data)
    assert np.linalg.norm(data.xpos[body] - start) < 0.001


@pytest.mark.parametrize("solver", ["Newton", "CG"])
@pytest.mark.parametrize("timestep", [0.001, 0.004])
def test_clamp_is_consistent_across_solver_and_timestep(solver: str,
                                                        timestep: float) -> None:
    config = replace(seated("billet"), solver=Solver(solver), timestep_s=timestep)
    model = build_model(config)
    data = mujoco.MjData(model)
    reset(model, data, config)
    command_jaw(model, data, 0.06)
    for _ in range(int(5.0 / timestep)):
        mujoco.mj_step(model, data)
    forces = fixture_contact_forces(model, data)
    assert forces.movable_jaw == pytest.approx(200.0, rel=0.02)
    body = model.body("raw_workpiece").id
    start = data.xpos[body].copy()
    data.xfrc_applied[body, 0] = DISTURBANCE_N
    for _ in range(int(2.0 / timestep)):
        mujoco.mj_step(model, data)
    assert np.linalg.norm(data.xpos[body] - start) < 0.001
