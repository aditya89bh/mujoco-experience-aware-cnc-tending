"""Scenario implementations and the factory that builds planned injections.

Each scenario is an ``Injection`` subclass registered in ``SCENARIOS``.
``plan`` resolves a validated configuration for one part into a
``PlannedInjection`` with its ground-truth record.
"""

from __future__ import annotations

from cnc_tending.failures.configuration import FailureScenarioConfig
from cnc_tending.failures.engine import PlannedInjection
from cnc_tending.failures.injector import Injection
from cnc_tending.failures.records import InjectionRecord
from cnc_tending.failures.registry import ScenarioRegistry
from cnc_tending.failures.scenarios.disturbances import (
    ClampingPush,
    ExternalDisturbance,
    GraspPush,
    InsertTwist,
    TransportPull,
)
from cnc_tending.failures.scenarios.fixture import (
    ApproachObstacle,
    FixtureDebris,
    FixtureDisplacement,
)
from cnc_tending.failures.scenarios.machine import (
    DoorBlock,
    MachiningHold,
    NotReady,
    WeakClamp,
)
from cnc_tending.failures.scenarios.setup import (
    PartDisplacement,
    PartOrientation,
    SurfaceFriction,
    TrayDisplacement,
)
from cnc_tending.failures.taxonomy import FailureId

SCENARIOS: dict[FailureId, type[Injection]] = {
    FailureId.F01: PartDisplacement,
    FailureId.F02: PartOrientation,
    FailureId.F03: TrayDisplacement,
    FailureId.F04: FixtureDisplacement,
    FailureId.F05: GraspPush,
    FailureId.F06: TransportPull,
    FailureId.F07: SurfaceFriction,
    FailureId.F08: ApproachObstacle,
    FailureId.F09: FixtureDebris,
    FailureId.F10: InsertTwist,
    FailureId.F11: WeakClamp,
    FailureId.F12: ClampingPush,
    FailureId.F13: DoorBlock,
    FailureId.F14: ExternalDisturbance,
    FailureId.F15: NotReady,
    FailureId.F16: MachiningHold,
}


def plan(config: FailureScenarioConfig, part: str,
         registry: ScenarioRegistry | None = None) -> PlannedInjection:
    """A ready-to-attach injection for ``config`` on ``part``."""
    if config.failure_id not in SCENARIOS:
        raise NotImplementedError(f"{config.failure_id} is not implemented")
    parameters, trigger = config.resolve(part, registry)
    record = InjectionRecord(
        config.failure_id, config.severity.value if config.severity else "custom",
        dict(parameters), trigger.to_dict())
    injection = SCENARIOS[config.failure_id](record, dict(parameters),
                                             dict(config.options))
    return PlannedInjection.of(injection, trigger)
