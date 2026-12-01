"""Isolated, reproducible random streams."""

from dataclasses import replace

import mujoco
import numpy as np
import pytest

from cnc_tending.environment.builder import build_model
from cnc_tending.environment.configuration import WorkcellConfig
from cnc_tending.environment.reset import reset
from cnc_tending.failures.streams import (
    FAILURE_PARAMETERS,
    FAILURE_SCHEDULE,
    RandomStreams,
)


def test_streams_are_reproducible_per_seed_and_name() -> None:
    a = RandomStreams(7).stream(FAILURE_PARAMETERS).random(5)
    b = RandomStreams(7).stream(FAILURE_PARAMETERS).random(5)
    c = RandomStreams(8).stream(FAILURE_PARAMETERS).random(5)
    assert np.array_equal(a, b) and not np.array_equal(a, c)
    assert RandomStreams.key("x") == RandomStreams.key("x")  # stable across runs


def test_drawing_from_one_stream_does_not_shift_another() -> None:
    quiet = RandomStreams(3)
    busy = RandomStreams(3)
    busy.stream(FAILURE_SCHEDULE).random(1000)
    assert np.array_equal(quiet.stream(FAILURE_PARAMETERS).random(4),
                          busy.stream(FAILURE_PARAMETERS).random(4))
    assert not np.array_equal(RandomStreams(3).stream(FAILURE_SCHEDULE).random(4),
                              RandomStreams(3).stream(FAILURE_PARAMETERS).random(4))


def test_failure_streams_leave_the_nominal_spawn_unchanged() -> None:
    config = replace(WorkcellConfig(spawn_jitter_m=0.01), seed=11)
    model = build_model(config)
    plain, with_streams = mujoco.MjData(model), mujoco.MjData(model)
    reset(model, plain)
    streams = RandomStreams(11)
    streams.stream(FAILURE_PARAMETERS).random(50)
    reset(model, with_streams)
    assert np.array_equal(plain.qpos, with_streams.qpos)


@pytest.mark.parametrize("bad", [-1, True, 1.5])
def test_invalid_seeds_are_rejected(bad: object) -> None:
    with pytest.raises(ValueError):
        RandomStreams(bad)  # type: ignore[arg-type]
