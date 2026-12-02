"""Bounded exploratory recovery for memory population.

The reactive controller always tries the same option first, so a memory
built from it alone rarely holds evidence about the alternatives. The
exploratory policy offers exactly the reactive policy's proposals and
only shuffles the non-terminal ones, with a random generator seeded by
the episode, so it is reproducible. It uses the same shared actions,
parameters, safety supervisor, budgets and repetition limits, and every
experience it produces is marked ``generation: exploratory``. It is
only used to populate memory, never evaluated as a controller.
"""

from __future__ import annotations

import random
from collections.abc import Sequence

from cnc_tending.recovery.actions import RecoveryAction as A
from cnc_tending.recovery.context import RecoveryContext
from cnc_tending.recovery.policy import Proposal, RecoveryPolicy
from cnc_tending.recovery.reactive import ReactivePolicy

TERMINAL = (A.ESCALATE, A.SAFE_STOP)


class ExploratoryPolicy:
    name = "explore"
    version = "explore-v1"

    def __init__(self, seed: int, base: RecoveryPolicy | None = None) -> None:
        self.random = random.Random(seed)
        self.base = base or ReactivePolicy()

    def propose(self, context: RecoveryContext) -> Sequence[Proposal]:
        offered = list(self.base.propose(context))
        movable = [p for p in offered if p.action not in TERMINAL]
        self.random.shuffle(movable)
        return movable + [p for p in offered if p.action in TERMINAL]
