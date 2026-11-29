"""The compiled model, its embedded configuration, and reset must agree."""

from dataclasses import replace
from pathlib import Path

import mujoco
import numpy as np
import pytest

from cnc_tending.environment.builder import build_model, model_config
from cnc_tending.environment.configuration import WorkcellConfig
from cnc_tending.environment.io import load_config
from cnc_tending.environment.reset import reset


@pytest.mark.parametrize("name", ["billet", "cylinder", "irregular"])
def test_embedded_configuration_round_trips_exactly(name: str) -> None:
    config = load_config(Path("experiments") / f"{name}.json")
    assert model_config(build_model(config)) == config


def test_reset_without_config_uses_the_model_configuration() -> None:
    config = load_config(Path("experiments") / "cylinder.json")
    model = build_model(config)
    data = mujoco.MjData(model)
    reset(model, data)
    explicit = mujoco.MjData(model)
    reset(model, explicit, config)
    assert np.array_equal(data.qpos, explicit.qpos)
    adr = model.joint("workpiece_free").qposadr[0]
    assert data.qpos[adr + 2] == pytest.approx(0.48)


def test_reset_accepts_a_new_seed_but_rejects_a_different_scene() -> None:
    config = WorkcellConfig(spawn_jitter_m=0.01)
    model = build_model(config)
    data = mujoco.MjData(model)
    reset(model, data, replace(config, seed=5, spawn_jitter_m=0.02))
    different_part = replace(
        config, workpiece=replace(config.workpiece, friction=0.3))
    with pytest.raises(ValueError, match="rebuild the model"):
        reset(model, data, different_part)


def test_reset_rejects_models_not_built_by_the_builder() -> None:
    model = mujoco.MjModel.from_xml_string("<mujoco><worldbody/></mujoco>")
    with pytest.raises(ValueError, match="not built"):
        reset(model, mujoco.MjData(model))
