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
