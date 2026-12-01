"""Failure scenario configuration: loading and resolution from JSON.

A configuration names a scenario and either a severity level, explicit
parameters, or both (explicit values override the level's). It may set a
trigger and options; otherwise the scenario defaults apply. Everything is
validated against the registry when resolved for a workpiece.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from cnc_tending.failures.registry import ScenarioRegistry, default_registry
from cnc_tending.failures.schema import Trigger
from cnc_tending.failures.severity import SEVERITY_LEVELS, Severity
from cnc_tending.failures.taxonomy import FailureId

FIELDS = {"failure_id", "severity", "parameters", "trigger", "options", "description"}


@dataclass(frozen=True)
class FailureScenarioConfig:
    failure_id: FailureId
    severity: Severity | None = None
    parameters: dict[str, float] = field(default_factory=dict)
    trigger: Trigger | None = None
    options: dict[str, str] = field(default_factory=dict)
    description: str = ""

    def __post_init__(self) -> None:
        if self.severity is None and not self.parameters:
            raise ValueError("a failure configuration needs a severity or parameters")

    def resolve(self, part: str, registry: ScenarioRegistry | None = None
                ) -> tuple[dict[str, float], Trigger]:
        """Validated parameters and the effective trigger for ``part``."""
        definition = (registry or default_registry()).get(self.failure_id)
        values: dict[str, float] = {}
        if self.severity is not None:
            values.update(SEVERITY_LEVELS[self.failure_id][self.severity])
        values.update(self.parameters)
        trigger = self.trigger or definition.default_trigger
        return definition.validate(values, part, trigger, self.options), trigger

    def to_dict(self) -> dict[str, Any]:
        return {"failure_id": self.failure_id.value,
                "severity": self.severity.value if self.severity else None,
                "parameters": dict(self.parameters),
                "trigger": self.trigger.to_dict() if self.trigger else None,
                "options": dict(self.options), "description": self.description}


def config_from_dict(raw: Any) -> FailureScenarioConfig:
    if not isinstance(raw, dict):
        raise ValueError("failure configuration must be a JSON object")
    unknown = set(raw) - FIELDS
    if unknown:
        raise ValueError(f"unknown failure configuration fields {sorted(unknown)}")
    try:
        failure_id = FailureId(str(raw.get("failure_id")))
    except ValueError as error:
        raise ValueError(f"invalid failure identifier {raw.get('failure_id')!r}") \
            from error
    severity = raw.get("severity")
    parameters = raw.get("parameters") or {}
    options = raw.get("options") or {}
    trigger = raw.get("trigger")
    if not isinstance(parameters, dict) or not isinstance(options, dict):
        raise ValueError("parameters and options must be JSON objects")
    if any(isinstance(v, bool) or not isinstance(v, (int, float))
           for v in parameters.values()):
        raise ValueError("parameters must be numbers")
    return FailureScenarioConfig(
        failure_id,
        Severity(severity) if severity is not None else None,
        {str(k): float(v) for k, v in parameters.items()},
        Trigger.from_dict(trigger) if trigger is not None else None,
        {str(k): str(v) for k, v in options.items()},
        str(raw.get("description", "")))


def load_failure_config(path: Path, part: str | None = None) -> FailureScenarioConfig:
    """Load and, when ``part`` is given, fully validate a configuration file."""
    config = config_from_dict(json.loads(path.read_text()))
    if part is not None:
        config.resolve(part)
    return config
