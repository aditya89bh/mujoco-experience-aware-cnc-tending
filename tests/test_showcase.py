"""The showcase machine dress is visual only: physics is bit-identical.

A full recovery episode is run with and without the dress; every stage
record, recovery event, cycle time and the final simulator state must be
identical. Masses, inertias and the set of colliding geometry must match.
"""

from dataclasses import replace
from pathlib import Path

import mujoco
import numpy as np

from cnc_tending.environment.builder import build_model
from cnc_tending.environment.io import load_config
from cnc_tending.environment.reset import reset
from cnc_tending.failures.configuration import FailureScenarioConfig
from cnc_tending.failures.engine import FailureInjector, run_injected_cycle
from cnc_tending.failures.scenarios import plan
from cnc_tending.failures.severity import Severity
from cnc_tending.failures.taxonomy import FailureId
from cnc_tending.recovery.controller import controller
from cnc_tending.tending.cycle import new_cell


def test_dress_adds_no_mass_and_no_collision_geometry() -> None:
    plain, dressed = build_model(), build_model(showcase=True)
    assert dressed.ngeom > plain.ngeom and dressed.nbody == plain.nbody
    assert np.array_equal(plain.body_mass, dressed.body_mass)
    assert np.array_equal(plain.body_inertia, dressed.body_inertia)
    collides = (dressed.geom_contype | dressed.geom_conaffinity) > 0
    names = {dressed.geom(i).name for i in np.flatnonzero(collides)}
    assert not {n for n in names if n.startswith("show_")}
    assert collides.sum() == ((plain.geom_contype | plain.geom_conaffinity) > 0).sum()


def run(showcase: bool) -> tuple[object, np.ndarray]:
    config = replace(load_config(Path("experiments/billet.json")), seed=0)
    model = build_model(config, showcase=showcase)
    data = mujoco.MjData(model)
    reset(model, data)
    cell = new_cell(model, data, 1.0)
    injector = FailureInjector([plan(FailureScenarioConfig(
        FailureId.F05, Severity.MEDIUM), "billet")])
    episode, _ = run_injected_cycle(cell, "billet", 0, injector, controller("reactive"))
    return episode, np.concatenate([data.qpos.copy(), data.qvel.copy()])


def test_recovery_episode_is_bit_identical_with_the_dress() -> None:
    (plain, plain_state), (dressed, dressed_state) = run(False), run(True)
    assert plain.stages == dressed.stages                  # type: ignore[attr-defined]
    assert plain.recovery_events == dressed.recovery_events  # type: ignore[attr-defined]
    assert plain.cycle_time_s == dressed.cycle_time_s      # type: ignore[attr-defined]
    assert np.array_equal(plain_state, dressed_state)
