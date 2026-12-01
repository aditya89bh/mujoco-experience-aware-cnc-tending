"""Failure scenario configuration loading."""

import json
from pathlib import Path

import pytest

from cnc_tending.failures.configuration import (
    FailureScenarioConfig,
    config_from_dict,
    load_failure_config,
)
from cnc_tending.failures.schema import Event, TriggerKind
from cnc_tending.failures.taxonomy import FailureId


def test_severity_and_explicit_parameters_resolve(tmp_path: Path) -> None:
    path = tmp_path / "f06.json"
    path.write_text(json.dumps({
        "failure_id": "F06", "severity": "medium", "parameters": {"duration_s": 0.8},
        "trigger": {"kind": "event", "event": "transporting", "delay_s": 2.0},
        "description": "slip while carried"}))
    config = load_failure_config(path, part="billet")
    params, trigger = config.resolve("billet")
    assert params == {"force_n": 30.0, "duration_s": 0.8}
    assert trigger.kind is TriggerKind.EVENT and trigger.delay_s == 2.0
    assert config_from_dict(config.to_dict()) == config


def test_default_trigger_applies_when_absent() -> None:
    _, trigger = config_from_dict({"failure_id": "F05", "severity": "low"}).resolve(
        "cylinder")
    assert trigger.event is Event.GRASP_DESCENT


@pytest.mark.parametrize("raw, message", [
    ({"failure_id": "F05", "severity": "low", "when": "now"}, "unknown failure"),
    ({"failure_id": "F99", "severity": "low"}, "invalid failure identifier"),
    ({"failure_id": "F05", "severity": "extreme"}, "extreme"),
    ({"failure_id": "F05"}, "needs a severity or parameters"),
    ({"failure_id": "F05", "parameters": {"force_n": "lots"}}, "must be numbers"),
    ([1, 2], "JSON object"),
])
def test_invalid_configurations_are_rejected(raw: object, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        config_from_dict(raw)


@pytest.mark.parametrize("raw, part, message", [
    ({"failure_id": "F05", "parameters": {"force_n": 10.0, "speed": 2.0}}, "billet",
     "unknown parameters"),
    ({"failure_id": "F11", "parameters": {"force_fraction": 1.5}}, "billet", "outside"),
    ({"failure_id": "F02", "severity": "high"}, "cylinder", "not applicable"),
])
def test_resolution_rejects_unsupported_parameters(raw: dict[str, object], part: str,
                                                   message: str) -> None:
    with pytest.raises(ValueError, match=message):
        config_from_dict(raw).resolve(part)


def test_direct_construction() -> None:
    config = FailureScenarioConfig(FailureId.F07, parameters={"friction": 0.2})
    assert config.resolve("irregular")[0] == {"friction": 0.2}
