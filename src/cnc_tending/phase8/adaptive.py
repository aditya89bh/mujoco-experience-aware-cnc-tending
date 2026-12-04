"""Items 33-34: controllers that learn across the cycles of a sequence.

Both are used only in the degradation sequences (item 32), where a cycle's
controller is built from the records of the *completed earlier* cycles of
the same job (``sequences.HISTORY_SELECTORS``). Neither sees the injected
condition, the wear schedule or another controller's cycles.

**Online adaptive conventional control (item 33),
``conventional-online-p8``.** The tuned conventional controller
(``tuned-v3``: reactive-v3 rules, always staged insertion) with two
across-cycle rules a maintenance-aware engineer would write, declared here
before any degradation episode was run:

- if, in the last ``WINDOW`` completed cycles, any carry failed locally
  (slip beyond the limit, a re-grasp during the carry) or any part was
  dropped, carry *carefully* (half the validated limits);
- otherwise, if the mean lift slip measured over the last ``WINDOW``
  cycles exceeds ``SLIP_TREND_M`` (the normal settling, 1 mm), carry at no
  more than the validated limits.

The rules only lower the carry; they never raise a carry the in-episode
rules chose, so the controller is never less cautious than ``tuned-v3``.
The grip rule and staged insertion are ``tuned-v3``'s. It uses the same
options, measurements, checks, interlocks and retry limits as every other
controller. It is a deliberate strengthening of conventional control, so
that memory is compared with conventional control that also learns.

**Updating memory (item 34), ``memory-hybrid-updating-p8``.** The frozen
hybrid memory selector (``memory-hybrid-v3``, unchanged code), whose
experiences are the frozen Phase 6C store (read-only) *plus* the
experiences of the job's earlier cycles, built from those cycles' records
exactly as the population collection builds them. This is the one
experiment in Phase 8 in which memory grows; the growth exists only in
memory of the running job and is never written to any store file. The
frozen-memory counterpart is ``memory-hybrid-v3`` itself.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

from cnc_tending.memory.v3 import store
from cnc_tending.memory.v3.experience import StrategyExperience
from cnc_tending.memory.v3.selector import MemorySelector
from cnc_tending.phase8 import controllers as registry
from cnc_tending.phase8 import sequences
from cnc_tending.strategy.tuned import TunedConventionalSelector

ADAPTIVE_VERSION = "phase8-online/1"
ONLINE = "conventional-online-p8"
UPDATING = "memory-hybrid-updating-p8"
WINDOW = 3
SLIP_TREND_M = 0.001
# Carry levels from most to least cautious; the cap keeps the more cautious.
CARRY_ORDER = ("careful", "validated", "brisk", "fast")


def _lift_slip(record: dict[str, Any]) -> float:
    for d in record.get("decisions", []):
        if d.get("choice") == "carry":
            return float(d.get("context", {}).get("lift_slip_m", math.nan))
    return math.nan


def carry_cap(history: Sequence[dict[str, Any]]) -> tuple[str | None, str]:
    """The most aggressive carry the last ``WINDOW`` cycles allow, and why."""
    recent = [r for r in history if not r.get("exception")][-WINDOW:]
    if not recent:
        return None, "no earlier cycle"
    for r in recent:
        local = r.get("local", {}).get("carry", {})
        if r.get("dropped") or local.get("success") is False:
            return "careful", f"cycle {r.get('cycle')}: carry failed or part dropped"
    slips = [s for s in map(_lift_slip, recent) if not math.isnan(s)]
    if slips and sum(slips) / len(slips) > SLIP_TREND_M:
        mean = sum(slips) / len(slips)
        return "validated", (f"mean lift slip {mean * 1000:.2f} mm "
                             f"over {len(slips)} cycles")
    return None, "no trend"


class OnlineAdaptiveSelector(TunedConventionalSelector):
    name = "conventional-online"

    def __init__(self, history: Sequence[dict[str, Any]] = ()) -> None:
        super().__init__()
        self.cap, self.cap_reason = carry_cap(history)
        self.history_cycles = len(history)

    def carry_level(self, context: dict[str, Any]) -> str:
        level = super().carry_level(context)
        if self.cap is None or level not in CARRY_ORDER:
            return level
        if CARRY_ORDER.index(level) > CARRY_ORDER.index(self.cap):
            self.episode_notes.append(f"carry capped at {self.cap}: {self.cap_reason}")
            return self.cap
        return level


def earlier_experiences(history: Sequence[dict[str, Any]]) -> list[StrategyExperience]:
    return [store.from_payload(p) for r in history if not r.get("exception")
            for p in r.get("experiences", [])]


_FROZEN: list[StrategyExperience] = []


def frozen_store() -> list[StrategyExperience]:
    if not _FROZEN:
        from pathlib import Path

        _FROZEN.extend(store.load(Path(registry.get("memory-hybrid-v3").store)))
    return _FROZEN


def updating_selector(history: Sequence[dict[str, Any]]) -> MemorySelector:
    return MemorySelector([*frozen_store(), *earlier_experiences(history)], "hybrid")


registry.register(registry.Phase8Controller(
    ONLINE, "tuned-v3", note="tuned-v3 plus across-cycle carry caps (item 33)"))
registry.register(registry.Phase8Controller(
    UPDATING, "memory-hybrid-v3", registry.get("memory-hybrid-v3").store,
    note="frozen hybrid selector; frozen store plus this job's earlier cycles "
         "(item 34)"))
sequences.HISTORY_SELECTORS[ONLINE] = lambda h: OnlineAdaptiveSelector(h)
sequences.HISTORY_SELECTORS[UPDATING] = updating_selector
