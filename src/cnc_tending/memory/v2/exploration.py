"""Development-only exploration of alternative recovery actions.

``AlternativeExplorer`` implements the ``RecoveryPolicy`` interface on top
of a base policy (the reactive policy): it takes the base policy's own
proposals for the current, controller-visible context and, at the first
*genuine* decision of the episode (two or more non-terminal options on
offer), moves the scheduled option to the front. Every other decision,
and that one if the scheduled option is not on offer, keeps the base
order. It cannot propose an action the base policy does not offer, and
whatever it proposes still passes the independent safety supervisor,
budgets and repetition limits in the coordinator.

The option to force is chosen by the experiment scheduler (by variant
name, e.g. ``replan(mode=reroute,raise_m=0.1)``), never from hidden
scenario information; the explorer records what it actually did.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from cnc_tending.recovery.actions import RecoveryAction as A
from cnc_tending.recovery.context import RecoveryContext
from cnc_tending.recovery.policy import Proposal, RecoveryPolicy
from cnc_tending.recovery.reactive import ReactivePolicy, variant

TERMINAL = (A.ESCALATE, A.SAFE_STOP)


@dataclass
class ExplorationRecord:
    stage: str
    offered: list[str]
    proposed: list[str]
    forced: str = ""


@dataclass
class AlternativeExplorer:
    choice: str = ""                       # option to put first at the first choice
    base: RecoveryPolicy = field(default_factory=ReactivePolicy)
    name: str = "explore-alt"
    version: str = "explore-alt-v1"
    records: list[ExplorationRecord] = field(default_factory=list)
    used: bool = False

    def propose(self, context: RecoveryContext) -> Sequence[Proposal]:
        offered = list(self.base.propose(context))
        movable = [p for p in offered if p.action not in TERMINAL]
        proposed = offered
        forced = ""
        if self.choice and not self.used and len(movable) >= 2:
            self.used = True              # only the first genuine decision
            chosen = [p for p in movable if variant(p) == self.choice]
            if chosen:
                proposed = chosen + [p for p in offered if p is not chosen[0]]
                forced = self.choice
        self.records.append(ExplorationRecord(context.stage,
                                              [variant(p) for p in offered],
                                              [variant(p) for p in proposed], forced))
        return proposed

    @property
    def forced(self) -> str:
        return next((r.forced for r in self.records if r.forced), "")
