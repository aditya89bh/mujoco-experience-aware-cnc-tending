"""Repeated-failure detection within one episode (no cross-episode memory).

Two patterns end a recovery that is not making progress:
- a task stage that fails again after it was recovered, more than
  ``MAX_STAGE_RECOVERIES`` times (a recover-fail loop);
- the same action variant failing twice with an identical reason (it
  is not changing anything).
"""

from __future__ import annotations

from collections import Counter

from cnc_tending.recovery.context import HistoryEntry

MAX_STAGE_RECOVERIES = 2


def identical_repeat(history: tuple[HistoryEntry, ...], key: str) -> str | None:
    """Why this variant should not run again, or None."""
    failures = [e for e in history if e.key == key and not e.verified]
    if len(failures) >= 2 and failures[-1].reason == failures[-2].reason:
        return f"{key} failed twice identically: {failures[-1].reason}"
    return None


class StageLoopDetector:
    def __init__(self, limit: int = MAX_STAGE_RECOVERIES) -> None:
        self.limit = limit
        self.failures: Counter[str] = Counter()

    def failed(self, stage: str) -> str | None:
        """Register a failure of ``stage``; why to stop, or None."""
        self.failures[stage] += 1
        if self.failures[stage] > self.limit:
            return (f"{stage} failed {self.failures[stage]} times despite "
                    "recovery")
        return None
