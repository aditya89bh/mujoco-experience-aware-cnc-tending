"""The recovery handler the tending cycle calls after a failed stage.

It derives the symptoms the failed stage's own reports evidence, hands
them to the recovery coordinator, and returns the coordinator's
checkpoint (or None after a safe stop). The cycle then accepts the
checkpoint only if it is allowed for that stage and its entry condition
holds (``tending.cycle.RESUME_CHECKPOINTS``).
"""

from __future__ import annotations

from collections.abc import Callable

from cnc_tending.failures.detection import symptoms
from cnc_tending.recovery.budgets import RecoveryBudget
from cnc_tending.recovery.execution import RecoveryCoordinator
from cnc_tending.recovery.policy import NoRecoveryPolicy, RecoveryPolicy
from cnc_tending.recovery.reactive import ReactivePolicy
from cnc_tending.tending.cnc import CncCell
from cnc_tending.tending.cycle import StageRecord


class RecoveryController:
    def __init__(self, policy: RecoveryPolicy,
                 budget: RecoveryBudget | None = None) -> None:
        self.coordinator = RecoveryCoordinator(policy, budget or RecoveryBudget())

    def on_failure(self, cell: CncCell, record: StageRecord) -> str | None:
        found = tuple(symptoms(record.steps))
        if not found:
            found = tuple(symptoms([{"name": record.stage, "ok": False,
                                     "reason": record.reason,
                                     "end_s": record.end_s}]))
        return self.coordinator.handle(cell, record.stage, record.reason, found)

    def events(self) -> list[dict[str, object]]:
        return [event.to_dict() for event in self.coordinator.events]


CONTROLLERS: dict[str, Callable[[], RecoveryPolicy]] = {
    "fixed": NoRecoveryPolicy, "reactive": ReactivePolicy}


def controller(mode: str, budget: RecoveryBudget | None = None
               ) -> RecoveryController | None:
    """None for the fixed controller (no recovery hook at all, exactly the
    Phase 3 and 4 cycle); a recovery handler for the reactive one."""
    if mode == "fixed":
        return None
    return RecoveryController(CONTROLLERS[mode](), budget)
