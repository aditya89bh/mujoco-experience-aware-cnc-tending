"""Recovery policy interface.

A policy only proposes: given a ``RecoveryContext`` it returns candidate
actions in order of preference. Whether a proposal may run is decided
independently by the safety supervisor and the action's eligibility
checks, so a policy cannot bypass them. The interface is the same for the
reactive policy of this phase and for later structured- or hybrid-memory
policies; nothing here stores anything across episodes.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Protocol

from cnc_tending.recovery.actions import RecoveryAction
from cnc_tending.recovery.context import RecoveryContext


@dataclass(frozen=True)
class Proposal:
    action: RecoveryAction
    rationale: str
    parameters: dict[str, float | str] = field(default_factory=dict)


class RecoveryPolicy(Protocol):
    name: str

    def propose(self, context: RecoveryContext) -> Sequence[Proposal]:
        """Candidate actions, most preferred first. An empty list means the
        policy has nothing to offer and the coordinator stops safely."""
        ...


class NoRecoveryPolicy:
    """The fixed nominal controller: never attempts recovery, so every
    failure ends in the stage's safe termination, as in Phases 3 and 4."""

    name = "fixed"

    def propose(self, context: RecoveryContext) -> Sequence[Proposal]:
        return [Proposal(RecoveryAction.SAFE_STOP,
                         "no recovery in the fixed controller")]
