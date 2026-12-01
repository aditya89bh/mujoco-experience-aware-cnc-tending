"""Recovery action results.

An action can be attempted (it passed its preconditions and started),
completed (its motion or command finished) and physically verified (its
postcondition was measured afterwards). Only a verified action counts as
a recovery step that worked.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from enum import StrEnum

from cnc_tending.recovery.actions import RecoveryAction
from cnc_tending.recovery.context import HistoryEntry


class ActionStatus(StrEnum):
    REJECTED = "rejected"        # preconditions failed; nothing was done
    ATTEMPTED = "attempted"      # started but did not complete
    COMPLETED = "completed"      # finished, postcondition not met
    VERIFIED = "verified"        # finished and postcondition measured


@dataclass(frozen=True)
class ActionResult:
    action: RecoveryAction
    stage: str
    status: ActionStatus
    reason: str = ""
    preconditions: tuple[str, ...] = ()       # unmet preconditions, if rejected
    start_s: float = 0.0
    end_s: float = 0.0
    retry_eligible: bool = False
    resume_stage: str = ""                    # where the task may continue
    measurements: dict[str, float] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.end_s < self.start_s:
            raise ValueError("an action cannot end before it starts")
        if self.status is ActionStatus.REJECTED and not self.preconditions:
            raise ValueError("a rejected action must give its unmet preconditions")
        if self.resume_stage and self.status is not ActionStatus.VERIFIED:
            raise ValueError("only a verified action may name a resume stage")
        if any(not math.isfinite(v) for v in self.measurements.values()):
            raise ValueError("measurements must be finite")

    @property
    def attempted(self) -> bool:
        return self.status is not ActionStatus.REJECTED

    @property
    def completed(self) -> bool:
        return self.status in (ActionStatus.COMPLETED, ActionStatus.VERIFIED)

    @property
    def verified(self) -> bool:
        return self.status is ActionStatus.VERIFIED

    @property
    def duration_s(self) -> float:
        return self.end_s - self.start_s

    def entry(self) -> HistoryEntry:
        return HistoryEntry(self.action, self.stage, self.verified, self.reason)

    def to_dict(self) -> dict[str, object]:
        return {"action": self.action.value, "stage": self.stage,
                "status": self.status.value, "reason": self.reason,
                "preconditions": list(self.preconditions), "start_s": self.start_s,
                "end_s": self.end_s, "retry_eligible": self.retry_eligible,
                "resume_stage": self.resume_stage,
                "measurements": dict(self.measurements)}
