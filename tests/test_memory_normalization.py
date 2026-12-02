"""Feature normalisation."""

import math

import pytest
from memory_helpers import context, observation

from cnc_tending.memory.features import extract
from cnc_tending.memory.normalization import (
    angular_distance,
    fit,
    physical,
    physical_scale,
)
from cnc_tending.memory.snapshot import snapshot


def vector(**obs: object):  # type: ignore[no-untyped-def]
    return extract(snapshot(context(obs=observation(**obs))))


def test_every_feature_has_a_physical_scale() -> None:
    for name in vector().values:
        assert physical_scale(name) > 0


def test_physical_normalisation_keeps_the_mask() -> None:
    normalised = physical().normalise(vector(finger_forces_n=(10.0, 20.0)))
    assert normalised.values["grasp.left_force_n"] == 0.5
    assert normalised.valid["robot.tracking_error_m"] is False


def test_fit_only_on_allowed_partitions() -> None:
    vectors = [vector(part_position_m=(0.4 + 0.01 * i, -0.1, 0.83)) for i in range(5)]
    fitted = fit(vectors, "population")
    assert 0.005 <= fitted.scale("part.x_m") <= 0.05
    assert fitted.version == "fitted/population"
    for forbidden in ("evaluation", "validation"):
        with pytest.raises(ValueError):
            fit(vectors, forbidden)


def test_angular_distance_wraps() -> None:
    assert abs(angular_distance(3.1, -3.1) - (2 * math.pi - 6.2)) < 1e-12
    assert abs(angular_distance(0.1, 0.1 + math.pi / 2, math.pi / 2)) < 1e-12
