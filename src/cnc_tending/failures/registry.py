"""Registry of failure scenario definitions."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field

from cnc_tending.failures.schema import Event, Trigger, TriggerKind
from cnc_tending.failures.severity import validate_parameters
from cnc_tending.failures.taxonomy import FailureId
from cnc_tending.tending.cycle import Stage

ALL_PARTS = frozenset({"billet", "cylinder", "irregular"})
ORIENTED_PARTS = frozenset({"billet", "irregular"})  # cylinder: yaw-symmetric


@dataclass(frozen=True)
class ScenarioDefinition:
    failure_id: FailureId
    default_trigger: Trigger
    compatible_parts: frozenset[str] = ALL_PARTS
    # Stages at which a stage-entry trigger is meaningful; None means any.
    compatible_stages: frozenset[Stage] | None = None
    # Non-numeric options and their allowed values (e.g. F14's target body).
    options: Mapping[str, frozenset[str]] = field(default_factory=dict)

    def validate(self, parameters: Mapping[str, float], part: str,
                 trigger: Trigger | None = None,
                 options: Mapping[str, str] | None = None) -> dict[str, float]:
        """Validate parameters (names, units-by-name, bounds, required),
        the workpiece, the trigger stage and options for this scenario."""
        fid = self.failure_id.value
        if part not in self.compatible_parts:
            raise ValueError(f"{fid} is not applicable to the {part} "
                             f"(compatible: {sorted(self.compatible_parts)})")
        trigger = trigger or self.default_trigger
        if (trigger.kind is TriggerKind.STAGE_ENTRY and self.compatible_stages
                is not None and trigger.stage not in self.compatible_stages):
            stage = trigger.stage.value if trigger.stage else None
            raise ValueError(f"{fid} cannot trigger at stage {stage!r}")
        for name, value in (options or {}).items():
            if name not in self.options:
                raise ValueError(f"{fid}: unknown option {name!r}")
            if value not in self.options[name]:
                raise ValueError(f"{fid}: option {name}={value!r} not in "
                                 f"{sorted(self.options[name])}")
        return validate_parameters(self.failure_id, parameters)


class ScenarioRegistry:
    def __init__(self) -> None:
        self._scenarios: dict[FailureId, ScenarioDefinition] = {}

    def register(self, definition: ScenarioDefinition) -> None:
        if definition.failure_id in self._scenarios:
            raise ValueError(
                f"scenario {definition.failure_id.value} already registered")
        self._scenarios[definition.failure_id] = definition

    def get(self, failure_id: FailureId | str) -> ScenarioDefinition:
        try:
            return self._scenarios[FailureId(failure_id)]
        except (ValueError, KeyError) as error:
            raise ValueError(f"unknown scenario {failure_id!r}") from error

    def ids(self) -> list[FailureId]:
        return sorted(self._scenarios)

    def __iter__(self) -> Iterator[ScenarioDefinition]:
        return iter(self._scenarios[fid] for fid in self.ids())

    def __len__(self) -> int:
        return len(self._scenarios)


def _setup() -> Trigger:
    return Trigger.on_event(Event.EPISODE_START)


ACQUISITION = frozenset({Stage.INITIALISE, Stage.ACQUIRE_WORKPIECE})
LOADING = frozenset({Stage.TRANSPORT_TO_MACHINE, Stage.ALIGN_WITH_FIXTURE,
                     Stage.SEAT_WORKPIECE})


def default_registry() -> ScenarioRegistry:
    registry = ScenarioRegistry()
    for definition in (
        ScenarioDefinition(FailureId.F01, _setup(), compatible_stages=ACQUISITION),
        ScenarioDefinition(FailureId.F02, _setup(), ORIENTED_PARTS, ACQUISITION),
        ScenarioDefinition(FailureId.F03, _setup(), compatible_stages=ACQUISITION),
        ScenarioDefinition(FailureId.F04, _setup(), compatible_stages=frozenset(
            {Stage.INITIALISE})),
        ScenarioDefinition(FailureId.F05, Trigger.on_event(Event.GRASP_DESCENT),
                           compatible_stages=ACQUISITION),
        ScenarioDefinition(FailureId.F06, Trigger.on_event(Event.TRANSPORTING)),
        ScenarioDefinition(FailureId.F07, _setup()),
        ScenarioDefinition(FailureId.F08, _setup(), compatible_stages=frozenset(
            {Stage.INITIALISE, Stage.ACQUIRE_WORKPIECE, Stage.TRANSPORT_TO_MACHINE})),
        ScenarioDefinition(FailureId.F09, _setup(), compatible_stages=LOADING | {
            Stage.INITIALISE}),
        ScenarioDefinition(FailureId.F10, Trigger.on_event(Event.INSERT_DESCENT),
                           ORIENTED_PARTS, LOADING),
        ScenarioDefinition(FailureId.F11, _setup()),
        ScenarioDefinition(FailureId.F12, Trigger.on_event(Event.JAW_CLOSING)),
        ScenarioDefinition(FailureId.F13, _setup()),
        ScenarioDefinition(FailureId.F14, Trigger.on_event(Event.TRANSPORTING),
                           options={"target": frozenset({"raw_workpiece", "hand"})}),
        ScenarioDefinition(FailureId.F15, Trigger.at_stage(Stage.PREPARE_MACHINE),
                           compatible_stages=frozenset({Stage.INITIALISE,
                                                        Stage.PREPARE_MACHINE})),
        ScenarioDefinition(FailureId.F16,
                           Trigger.on_event(Event.MACHINING_RUNNING, 1.0),
                           compatible_stages=frozenset({Stage.MACHINING})),
    ):
        registry.register(definition)
    return registry
