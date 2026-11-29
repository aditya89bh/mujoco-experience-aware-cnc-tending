"""Vise contact attribution and state transitions."""

from dataclasses import replace

import mujoco

from cnc_tending.environment.builder import build_model
from cnc_tending.environment.configuration import (
    WorkcellConfig,
    WorkpieceConfig,
    WorkpieceShape,
)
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
IRREGULAR = WorkpieceConfig(shape=WorkpieceShape.IRREGULAR,
                            dimensions_m=(0.08, 0.07, 0.06), mass_kg=0.28)


def _states(model: mujoco.MjModel, data: mujoco.MjData, steps: int) -> list[str]:
    seen: list[str] = []
    for _ in range(steps):
        mujoco.mj_step(model, data)
        state = vise_state(model, data).value
        if not seen or seen[-1] != state:
            seen.append(state)
    return seen


def test_workpiece_geoms_cover_every_collision_geom_of_the_part() -> None:
    model = build_model(WorkcellConfig(workpiece=IRREGULAR))
    names = {model.geom(i).name for i in workpiece_geoms(model)}
    assert names == {"workpiece", "workpiece_lobe"}


def test_irregular_lobe_contact_is_attributed_to_the_fixed_jaw() -> None:
    # Only the lobe spans the +y face, so only it can touch the fixed jaw.
    config = WorkcellConfig(workpiece=replace(
        IRREGULAR, initial_position_m=(VISE.centre_x, VISE.fixed_jaw_face_y - 0.036,
                            VISE.base_top_z + 0.030)))  # resting on the base
    model = build_model(config)
    data = mujoco.MjData(model)
    reset(model, data, config)
    data.xfrc_applied[model.body("raw_workpiece").id, 1] = 5.0
    for _ in range(300):
        mujoco.mj_step(model, data)
    lobe = model.geom("workpiece_lobe").id
    fixed = model.geom("vise_fixed_jaw").id
    assert any({int(c.geom1), int(c.geom2)} == {lobe, fixed}
               for c in data.contact[:data.ncon])
    forces = fixture_contact_forces(model, data)
    # Sticking friction makes the split statically indeterminate: the fixed
    # jaw may carry part of the weight by friction, and base friction may add
    # to the 5 N push. Assert attribution and physically admissible bounds.
    weight = 0.28 * 9.81
    assert 5.0 - 0.8 * weight <= forces.fixed_jaw <= 5.0 + 0.8 * weight
    assert 0.0 < forces.base <= weight * 1.01
    assert forces.movable_jaw == 0.0


def test_empty_vise_transitions_open_moving_closed_empty_and_back() -> None:
    model = build_model()
    data = mujoco.MjData(model)
    reset(model, data)
    assert vise_state(model, data) is ViseState.OPEN
    command_jaw(model, data, 0.06)
    assert _states(model, data, 3000) == ["open", "moving", "closed_empty"]
    command_jaw(model, data, 0.0)
    assert _states(model, data, 3000) == ["closed_empty", "moving", "open"]


def test_loaded_vise_transitions_open_moving_clamped_and_back() -> None:
    config = WorkcellConfig(workpiece=WorkpieceConfig(
        initial_position_m=(VISE.centre_x, VISE.fixed_jaw_face_y - 0.05,
                            VISE.base_top_z + 0.036)))
    model = build_model(config)
    data = mujoco.MjData(model)
    reset(model, data, config)
    assert vise_state(model, data) is ViseState.OPEN
    command_jaw(model, data, 0.06)
    assert _states(model, data, 3000) == ["open", "moving", "clamped"]
    command_jaw(model, data, 0.0)
    assert _states(model, data, 3000) == ["moving", "open"]
