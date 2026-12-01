"""Severity parameters: units, bounds and per-scenario levels."""

import math

import pytest

from cnc_tending.failures.severity import (
    PARAMETERS,
    SEVERITY_LEVELS,
    Severity,
    severity_parameters,
    validate_parameters,
)
from cnc_tending.failures.taxonomy import FailureId


@pytest.mark.parametrize("fid", list(FailureId))
def test_every_scenario_has_unit_bearing_parameters_and_three_levels(
        fid: FailureId) -> None:
    assert PARAMETERS[fid] and all(spec.unit for spec in PARAMETERS[fid])
    assert set(SEVERITY_LEVELS[fid]) == set(Severity)
    for level in Severity:
        values = severity_parameters(fid, level)
        assert all(math.isfinite(v) for v in values.values())


@pytest.mark.parametrize("fid", list(FailureId))
def test_levels_increase_monotonically_in_effect(fid: FailureId) -> None:
    # Larger displacement/force/torque/height/pause is more severe; for
    # friction, clamp-force fraction and door blocking point, smaller is.
    key = sorted(SEVERITY_LEVELS[fid][Severity.LOW])[0]
    if key == "duration_s":
        key = next(k for k in SEVERITY_LEVELS[fid][Severity.LOW] if k != "duration_s")
    values = [SEVERITY_LEVELS[fid][level][key] for level in Severity]
    decreasing = key in ("friction", "force_fraction", "blocked_at_m")
    assert values == sorted(values, reverse=decreasing) and len(set(values)) == 3


def test_parameter_validation_rejects_bad_values() -> None:
    with pytest.raises(ValueError, match="outside"):
        validate_parameters(FailureId.F01, {"displacement_m": 0.2})
    with pytest.raises(ValueError, match="unknown parameters"):
        validate_parameters(FailureId.F01, {"displacement_m": 0.01, "speed": 1.0})
    with pytest.raises(ValueError, match="missing parameters"):
        validate_parameters(FailureId.F06, {"duration_s": 0.5})
    with pytest.raises(ValueError, match="finite"):
        validate_parameters(FailureId.F07, {"friction": float("nan")})
    assert validate_parameters(FailureId.F05, {"force_n": 10}) == {"force_n": 10.0}
