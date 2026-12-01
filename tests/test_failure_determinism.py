"""Determinism of injected episodes and restoration of every change."""

from typing import Any

import mujoco
import numpy as np
import pytest
from failure_helpers import cell

from cnc_tending.failures import engine
from cnc_tending.failures.benchmark import FailureEpisodeSpec, run_episode, run_matrix
from cnc_tending.failures.configuration import FailureScenarioConfig
from cnc_tending.failures.engine import FailureInjector, run_injected_cycle
from cnc_tending.failures.scenarios import plan
from cnc_tending.failures.severity import Severity
from cnc_tending.failures.taxonomy import FailureId

FAST = [FailureEpisodeSpec("F13", "high", "billet", 5),
        FailureEpisodeSpec("F15", "medium", "billet", 5),
        FailureEpisodeSpec("F05", "high", "billet", 5)]
MODEL_FIELDS = ("geom_pos", "geom_size", "geom_friction", "geom_rbound",
                "geom_aabb", "body_pos", "actuator_forcerange", "bvh_aabb")


def _without_wall_time(record: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in record.items() if k != "wall_time_s"}


def test_repeated_episodes_are_identical() -> None:
    for spec in FAST:
        first, second = run_episode(spec), run_episode(spec)
        assert _without_wall_time(first) == _without_wall_time(second), spec


def test_parallel_workers_reproduce_serial_results() -> None:
    serial = run_matrix(FAST, workers=1)
    parallel = run_matrix(FAST, workers=2)
    assert [_without_wall_time(r) for r in serial] == [
        _without_wall_time(r) for r in parallel]


def test_different_seeds_draw_different_failure_parameters() -> None:
    angles = {run_episode(FailureEpisodeSpec("F05", "low", "billet", seed))[
        "evaluation"]["injection"]["measurements"]["direction_deg"]
        for seed in (5, 6)}
    assert len(angles) == 2


@pytest.mark.parametrize("failure", [FailureId.F03, FailureId.F04, FailureId.F07,
                                     FailureId.F08, FailureId.F09, FailureId.F11,
                                     FailureId.F13])
def test_every_model_change_is_restored_even_if_the_cycle_crashes(
        failure: FailureId, monkeypatch: pytest.MonkeyPatch) -> None:
    c = cell()
    before = {name: getattr(c.model, name).copy() for name in MODEL_FIELDS}
    injector = FailureInjector([plan(FailureScenarioConfig(failure, Severity.HIGH),
                                     "billet")])

    def crash(*args: object, **kwargs: object) -> None:
        assert injector.log.injections[0].activated  # the change is in place
        raise RuntimeError("simulated crash")

    monkeypatch.setattr(engine, "run_cycle", crash)
    with pytest.raises(RuntimeError, match="simulated crash"):
        run_injected_cycle(c, "billet", 0, injector)
    for name in MODEL_FIELDS:
        assert np.array_equal(getattr(c.model, name), before[name]), name
    assert not c.data.xfrc_applied.any()
    assert injector._on_step not in c.robot.arm.step_hooks
    mujoco.mj_forward(c.model, c.data)
