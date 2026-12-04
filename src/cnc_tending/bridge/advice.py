"""Ask the frozen experience memory for one decision, outside an episode.

``Advisor`` wraps the frozen hybrid selector over a read-only store and
answers one choice point given its observed context, the fallback
(conventional) option and the options offered. It uses the selector's own
evidence and decision rule (``MemorySelector.evidence`` and ``decide``),
so its answer is the one the selector would give in an episode with the
same context and options. No ROS import.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from cnc_tending.memory.v3 import store
from cnc_tending.memory.v3.selector import MemorySelector
from cnc_tending.strategy.options import carry_options, insertion_options
from cnc_tending.strategy.parameters import ActionOption

CATALOGUE = {"carry": carry_options, "insertion": insertion_options}


@dataclass(frozen=True)
class Advice:
    option: str
    changed: bool
    reason: str
    evidence: dict[str, Any]


class Advisor:
    def __init__(self, store_path: Path, mode: str = "hybrid") -> None:
        self.selector = MemorySelector(store.load(store_path), mode)

    def offered(self, choice: str, options: list[dict[str, Any]] | None
                ) -> list[ActionOption]:
        if options:
            return [ActionOption.from_dict({"choice": choice, **o}) for o in options]
        if choice not in CATALOGUE:
            raise ValueError(f"{choice} options depend on the part's observed pose: "
                             "give the offered options")
        return CATALOGUE[choice]()

    def advise(self, choice: str, context: dict[str, Any], fallback: str,
               options: list[dict[str, Any]] | None = None) -> Advice:
        offered = self.offered(choice, options)
        names = [o.name for o in offered]
        if fallback not in names:
            raise ValueError(f"fallback {fallback!r} is not among {names}")
        evidence = self.selector.evidence(choice, offered, context) \
            if self.selector.experiences else {}
        picked, reason = self.selector.decide(fallback, evidence)
        return Advice(picked, picked != fallback, reason,
                      {k: v.to_dict() for k, v in evidence.items()})
