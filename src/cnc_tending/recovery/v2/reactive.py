"""reactive-v2: the reactive rules with the shared Phase 6B capabilities.

Identical to reactive-v1 except for shared engineering that every v2
controller receives alike:

- the re-entry height grid of ``recovery.v2.parameters`` (5, 7.5, 10 cm);
- blocked-extraction recovery (``recovery.v2.extraction``).

Repeat limits, ordering rules and escalation are those of v1.
"""

from __future__ import annotations

from collections.abc import Sequence

from cnc_tending.recovery.actions import RecoveryAction as A
from cnc_tending.recovery.classification import Condition
from cnc_tending.recovery.context import RecoveryContext
from cnc_tending.recovery.policy import Proposal
from cnc_tending.recovery.reactive import ReactivePolicy
from cnc_tending.recovery.safety import PartControl
from cnc_tending.recovery.v2.extraction import (
    EXTRACTION_STAGES,
    classify_v2,
    exit_candidates,
)
from cnc_tending.recovery.v2.parameters import with_raise_grid


class ReactivePolicyV2(ReactivePolicy):
    name = "reactive-v2"
    version = "reactive-v2"

    def propose(self, context: RecoveryContext) -> Sequence[Proposal]:
        safety = context.safety
        if (safety is not None and safety.part_control is not PartControl.LOOSE
                and context.stage in EXTRACTION_STAGES
                and classify_v2(context, safety) is Condition.BLOCKED_MOTION):
            return [p for p in exit_candidates()
                    if p.action is A.ESCALATE or self._allowed(p, context)]
        return with_raise_grid(context, super().propose(context))
