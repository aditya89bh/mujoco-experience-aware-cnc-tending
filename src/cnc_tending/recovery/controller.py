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


MEMORY_CONTROLLERS = ("structured-memory", "hybrid-memory")
# Phase 6B: v2 controllers run on the v2 coordinator (shared capabilities).
V2_CONTROLLERS = ("reactive-v2",)
V2_MEMORY_CONTROLLERS = ("structured-memory-v2", "hybrid-memory-v2")


def controller(mode: str, budget: RecoveryBudget | None = None,
               memory: RecoveryPolicy | None = None) -> RecoveryController | None:
    """None for the fixed controller (no recovery hook at all, exactly the
    Phase 3 and 4 cycle); a recovery handler for the reactive one. Memory
    controllers (Phase 6) need their policy, built from a memory store, passed
    as ``memory``."""
    if mode == "fixed":
        return None
    if mode in V2_CONTROLLERS or mode in V2_MEMORY_CONTROLLERS:
        from cnc_tending.recovery.v2.coordinator import RecoveryControllerV2
        from cnc_tending.recovery.v2.reactive import ReactivePolicyV2

        if mode in V2_CONTROLLERS:
            return RecoveryControllerV2(ReactivePolicyV2(), budget)
        if memory is None or memory.name != mode:
            raise ValueError(f"{mode} needs its memory policy")
        handler_v2 = RecoveryControllerV2(memory, budget)
        bind_v2 = getattr(memory, "bind", None)
        if callable(bind_v2):
            bind_v2(handler_v2.coordinator)
        return handler_v2
    if mode in MEMORY_CONTROLLERS:
        if memory is None or memory.name != mode:
            raise ValueError(f"{mode} needs its memory policy")
        handler = RecoveryController(memory, budget)
        bind = getattr(memory, "bind", None)
        if callable(bind):
            bind(handler.coordinator)     # lets the policy trace what happened
        return handler
    return RecoveryController(CONTROLLERS[mode](), budget)
