"""Configuration, fixture contact, deterministic reset, physics sensitivity."""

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
    WorkpieceConfig,
    WorkpieceShape,
)
from cnc_tending.environment.io import load_config
from cnc_tending.environment.reset import reset
from cnc_tending.fixtures.vise import (
    ViseState,
    can_load,
    can_machine,
    command_jaw,
    fixture_geometry,
    vise_state,
)

VISE = fixture_geometry(build_model())


@pytest.mark.parametrize("name", ["billet", "cylinder", "irregular"])
def test_example_config_compiles_and_stays_on_tray(name: str) -> None:
    config = load_config(Path("experiments") / f"{name}.json")
    model = build_model(config)
    data = mujoco.MjData(model)
    reset(model, data, config)
    for _ in range(500):
        mujoco.mj_step(model, data)
    pos = data.xpos[model.body("raw_workpiece").id]
    assert abs(pos[0] - config.workpiece.initial_position_m[0]) < 0.02
    assert abs(pos[1] - config.workpiece.initial_position_m[1]) < 0.02
    assert pos[2] > 0.44
    expected_geoms = 2 if name == "irregular" else 1
    assert sum(model.geom(i).name.startswith("workpiece")
               for i in range(model.ngeom)) == expected_geoms


def test_configuration_rejects_invalid_values_and_unknown_keys(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        WorkpieceConfig(dimensions_m=(0, 0.07, 0.07))
    with pytest.raises(ValueError):
        WorkpieceConfig(shape=WorkpieceShape.CYLINDER,
                        dimensions_m=(0.05, 0.06, 0.07))
    with pytest.raises(ValueError):
        FixtureConfig(offset_m=(0.1, 0))
    with pytest.raises(ValueError):
        WorkcellConfig(timestep_s=0.01)
    path = tmp_path / "bad.json"
    path.write_text('{"timestp_s": 0.002}')
    with pytest.raises(ValueError, match="unknown workcell keys"):
        load_config(path)


def test_seeded_reset_repeats_state_and_changes_jitter() -> None:
    config = WorkcellConfig(seed=12, spawn_jitter_m=0.01)
    model = build_model(config)
    data = mujoco.MjData(model)
    reset(model, data, config)
    initial = data.qpos.copy()
    for _ in range(100):
        mujoco.mj_step(model, data)
    reset(model, data, config)
    assert np.array_equal(initial, data.qpos)
    assert data.time == 0
    reset(model, data, replace(config, seed=13))
    assert not np.array_equal(initial, data.qpos)


def test_workpiece_properties_and_orientation_reach_model() -> None:
    config = WorkcellConfig(workpiece=WorkpieceConfig(
        shape=WorkpieceShape.CYLINDER,
        dimensions_m=(0.06, 0.06, 0.08),
        mass_kg=0.42,
        friction=0.55,
        initial_position_m=(-0.47, -0.17, 0.48),
        initial_quaternion=(0.70710678, 0, 0, 0.70710678),
    ))
    model = build_model(config)
    data = mujoco.MjData(model)
    reset(model, data, config)
    geom = model.geom("workpiece")
    body = model.body("raw_workpiece")
    free = model.joint("workpiece_free")
    assert geom.type == mujoco.mjtGeom.mjGEOM_CYLINDER
    assert np.allclose(model.geom_size[geom.id, :2], (0.03, 0.04))
    assert np.isclose(model.body_mass[body.id], 0.42)
    assert np.isclose(model.geom_friction[geom.id, 0], 0.55)
    assert np.allclose(data.qpos[free.qposadr[0] + 3:free.qposadr[0] + 7],
                       config.workpiece.initial_quaternion)


def test_fixture_offset_moves_base_and_both_jaws_together() -> None:
    default = build_model()
    shifted = build_model(WorkcellConfig(
        fixture=FixtureConfig(offset_m=(0.01, -0.02), jaw_friction=0.65)
    ))
    offset = np.array((0.01, -0.02, 0))
    for name in ("fixture_base", "vise_fixed_jaw"):
        assert np.allclose(
            shifted.geom_pos[shifted.geom(name).id]
            - default.geom_pos[default.geom(name).id], offset
        )
    assert np.allclose(
        shifted.body_pos[shifted.body("vise_movable_jaw").id]
        - default.body_pos[default.body("vise_movable_jaw").id], offset
    )
    assert np.isclose(shifted.geom_friction[shifted.geom("jaw").id, 0], 0.65)


def test_vise_contacts_and_door_interlocks() -> None:
    config = WorkcellConfig(workpiece=WorkpieceConfig(
        initial_position_m=(VISE.centre_x, VISE.fixed_jaw_face_y - 0.05,
                            VISE.base_top_z + 0.035)))
    model = build_model(config)
    data = mujoco.MjData(model)
    reset(model, data, config)
    assert vise_state(model, data) is ViseState.OPEN
    assert not can_load(model, data)
    assert not can_machine(model, data)
    with pytest.raises(ValueError):
        command_jaw(model, data, 0.1)
    command_jaw(model, data, 0.06)
    for _ in range(2000):
        mujoco.mj_step(model, data)
    assert vise_state(model, data) is ViseState.CLAMPED
    assert can_machine(model, data)
    data.ctrl[model.actuator("door_position").id] = 0.48
    for _ in range(1000):
        mujoco.mj_step(model, data)
    assert not can_machine(model, data)
    command_jaw(model, data, 0.0)
    for _ in range(1000):
        mujoco.mj_step(model, data)
    assert can_load(model, data)


def test_friction_changes_sliding_response() -> None:
    positions = []
    for friction in (0.1, 0.8):
        config = WorkcellConfig(workpiece=WorkpieceConfig(friction=friction))
        model = build_model(config)
        data = mujoco.MjData(model)
        reset(model, data, config)
        body = model.body("raw_workpiece")
        data.xfrc_applied[body.id, 0] = 1.0
        for _ in range(250):
            mujoco.mj_step(model, data)
        positions.append(float(data.xpos[body.id, 0]))
    assert positions[0] > positions[1] + 0.02


@pytest.mark.parametrize("solver", [Solver.NEWTON, Solver.CG])
@pytest.mark.parametrize("timestep", [0.001, 0.002, 0.004])
def test_timestep_and_solver_remain_stable(solver: Solver, timestep: float) -> None:
    config = WorkcellConfig(solver=solver, timestep_s=timestep)
    model = build_model(config)
    data = mujoco.MjData(model)
    reset(model, data, config)
    for _ in range(int(1 / timestep)):
        mujoco.mj_step(model, data)
    assert np.isfinite(data.qpos).all()
    assert np.isfinite(data.qvel).all()
    pos = data.xpos[model.body("raw_workpiece").id]
    assert np.linalg.norm(pos - np.array((-0.48, -0.18, 0.475))) < 0.01


@pytest.mark.parametrize("iterations", [0, 10])
def test_noslip_controls_creep_under_sub_friction_load(iterations: int) -> None:
    # 1 N is about half the static friction limit of the 0.25 kg part (mu 0.8).
    config = WorkcellConfig(noslip_iterations=iterations)
    model = build_model(config)
    assert model.opt.cone == mujoco.mjtCone.mjCONE_ELLIPTIC
    assert model.opt.noslip_iterations == iterations
    data = mujoco.MjData(model)
    reset(model, data, config)
    body = model.body("raw_workpiece").id
    for _ in range(250):
        mujoco.mj_step(model, data)
    start = data.xpos[body].copy()
    data.xfrc_applied[body, 0] = 1.0
    for _ in range(1000):
        mujoco.mj_step(model, data)
    creep = float(np.linalg.norm(data.xpos[body] - start))
    if iterations:
        assert creep < 1e-4
    else:
        assert creep > 1e-4  # documents the soft-contact creep being removed


def test_noslip_iterations_are_validated(tmp_path: Path) -> None:
    for bad in (-1, 101, True, 2.0):
        with pytest.raises(ValueError):
            WorkcellConfig(noslip_iterations=bad)  # type: ignore[arg-type]
    path = tmp_path / "noslip.json"
    path.write_text('{"noslip_iterations": 0}')
    assert load_config(path).noslip_iterations == 0
