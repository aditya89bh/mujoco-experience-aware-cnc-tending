"""Failure scenario registry."""

import pytest

from cnc_tending.failures.registry import (
    ScenarioDefinition,
    ScenarioRegistry,
    default_registry,
)
from cnc_tending.failures.schema import Trigger
from cnc_tending.failures.taxonomy import FailureId


def test_default_registry_covers_all_sixteen_scenarios_in_order() -> None:
    registry = default_registry()
    assert registry.ids() == list(FailureId) and len(registry) == 16
    assert [d.failure_id for d in registry] == list(FailureId)
    assert "cylinder" not in registry.get("F02").compatible_parts
    assert "cylinder" not in registry.get("F10").compatible_parts


def test_duplicate_and_unknown_identifiers_are_rejected() -> None:
    registry = ScenarioRegistry()
    definition = ScenarioDefinition(FailureId.F01, Trigger.at_time(0.0))
    registry.register(definition)
    with pytest.raises(ValueError, match="already registered"):
        registry.register(definition)
    for bad in ("F02", "F17", "nonsense"):
        with pytest.raises(ValueError, match="unknown scenario"):
            registry.get(bad)


@pytest.mark.parametrize("fid", list(FailureId))
def test_every_scenario_validates_its_severity_levels(fid: FailureId) -> None:
    from cnc_tending.failures.severity import Severity, severity_parameters

    definition = default_registry().get(fid)
    part = sorted(definition.compatible_parts)[0]
    for level in Severity:
        params = severity_parameters(fid, level)
        assert definition.validate(params, part) == params


@pytest.mark.parametrize("fid, kwargs, message", [
    ("F02", {"parameters": {"yaw_deg": 10.0}, "part": "cylinder"}, "not applicable"),
    ("F01", {"parameters": {"displacement_m": 0.5}, "part": "billet"}, "outside"),
    ("F06", {"parameters": {}, "part": "billet"}, "missing parameters"),
    ("F16", {"parameters": {"pause_s": 1.0}, "part": "billet",
             "trigger": Trigger.at_stage("clamp")}, "cannot trigger at stage"),
    ("F14", {"parameters": {"force_n": 5.0}, "part": "billet",
             "options": {"target": "door_panel"}}, "not in"),
    ("F14", {"parameters": {"force_n": 5.0}, "part": "billet",
             "options": {"colour": "red"}}, "unknown option"),
])
def test_incompatible_or_invalid_settings_are_rejected(
        fid: str, kwargs: dict[str, object], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        default_registry().get(fid).validate(**kwargs)  # type: ignore[arg-type]


def test_event_and_time_triggers_are_not_stage_restricted() -> None:
    definition = default_registry().get("F16")
    assert definition.validate({"pause_s": 1.0}, "billet", Trigger.at_time(70.0))
