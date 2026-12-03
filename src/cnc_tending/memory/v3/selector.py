"""Revised memory selection with a conventional fallback (item 28).

A memory selector first asks its fallback, the frozen ``reactive-v3``
adaptive conventional selector, which option it would pick. It then looks
up the evidence for every offered option (current-version experience
only, retrieved by exact parameters and similarity, and compared per
option). It departs from the fallback's pick only when the evidence says
another option is better:

- **More reliable.** The fallback's option has failed in similar
  situations: it has evidence from at least ``MIN_CONFIGURATIONS_FALLBACK``
  configurations, and another option's conservative lower bound exceeds
  the fallback's success rate by ``RELIABILITY_MARGIN``. The other option
  needs evidence from at least ``MIN_CONFIGURATIONS`` independent
  configurations.
- **Faster at no loss.** Both options have evidence from at least
  ``MIN_CONFIGURATIONS`` configurations. The other option's episodes
  completed at least as often and its own step succeeded at least as
  often, with no unsafe outcome recorded. Its step's lower bound
  (``local_bound``) is at least ``MIN_BOUND_FOR_TIME``, and its completed
  episodes were at least ``TIME_MARGIN_S`` faster.

  Revision 2 (before any pilot, on development data). Version 1 required
  the whole-episode bound to reach ``MIN_BOUND_FOR_TIME``. About half the
  development episodes fail for reasons no option at the choice point
  affects (heavy billets not settling at the output, varied cylinders off
  the seat), so that bound stayed below 0.6 for every option, and the
  rule could never act (carry-compare-1).

Otherwise the fallback's pick stands. Memory therefore changes a decision
only on recorded evidence, and with no evidence the selector behaves
exactly as reactive-v3.

The variants are:

- ``memory-structured-v3``: evidence from similar contexts only;
- ``memory-hybrid-v3``: as structured, but an option with fewer than
  ``MIN_CONFIGURATIONS`` similar configurations also borrows the
  same-shape evidence from dissimilar contexts at ``BACKOFF_WEIGHT``;
- ``memory-disabled-v3``: the same selector with retrieval switched off.
  It is the control that isolates the effect of memory from the code path.

Every decision's explanation is kept (``explanations``): the evidence per
option, the fallback's pick and whether and why memory changed it.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

from cnc_tending.memory.v3.compare import OptionEvidence, compare
from cnc_tending.memory.v3.experience import StrategyExperience
from cnc_tending.memory.v3.retrieval import (
    Neighbour,
    parameter_key,
    retrieve_all,
    split_current,
)
from cnc_tending.strategy.cell import Selector, StrategyCell, versions
from cnc_tending.strategy.conventional import AdaptiveConventionalSelector
from cnc_tending.strategy.parameters import ActionOption

SELECTOR_VERSION = "memory-selector-v3/2"
MIN_CONFIGURATIONS = 3
MIN_CONFIGURATIONS_FALLBACK = 2
RELIABILITY_MARGIN = 0.10
MIN_BOUND_FOR_TIME = 0.6
TIME_MARGIN_S = 2.0
BACKOFF_WEIGHT = 0.3
MODES = ("structured", "hybrid", "disabled")


class MemorySelector:
    def __init__(self, experiences: Sequence[StrategyExperience], mode: str,
                 fallback: Selector | None = None) -> None:
        if mode not in MODES:
            raise ValueError(f"unknown memory mode {mode!r}")
        self.mode = mode
        self.name = f"memory-{mode}-v3"
        self.fallback: Selector = fallback or AdaptiveConventionalSelector()
        usable, outdated = split_current(experiences, versions())
        self.experiences = usable if mode != "disabled" else []
        self.outdated = len(outdated)
        self.explanations: list[dict[str, Any]] = []

    # --- evidence ------------------------------------------------------------------
    def evidence(self, choice: str, offered: list[ActionOption],
                 context: dict[str, Any]) -> dict[str, OptionEvidence]:
        found = retrieve_all(self.experiences, choice, offered, context)
        if self.mode == "hybrid":
            found = self._with_backoff(choice, offered, context, found)
        return compare(found)

    def _with_backoff(self, choice: str, offered: list[ActionOption],
                      context: dict[str, Any],
                      found: dict[str, list[Neighbour]]
                      ) -> dict[str, list[Neighbour]]:
        shape = context.get("shape")
        out = dict(found)
        for option in offered:
            near = found[option.name]
            if len({n.experience.configuration for n in near}) >= MIN_CONFIGURATIONS:
                continue
            seen = {n.experience.experience_id for n in near}
            key = parameter_key(option)
            far = [Neighbour(e, math.inf, BACKOFF_WEIGHT) for e in self.experiences
                   if e.choice == choice and e.context.get("shape") == shape
                   and parameter_key(e.option) == key and e.experience_id not in seen]
            out[option.name] = [*near, *far]
        return out

    # --- decision ------------------------------------------------------------------
    def choose(self, choice: str, offered: list[ActionOption],
               cell: StrategyCell) -> ActionOption:
        base = self.fallback.choose(choice, offered, cell)
        context = cell.context()
        evidence = self.evidence(choice, offered, context) if self.experiences else {}
        picked, reason = self.decide(base.name, evidence)
        option = next(o for o in offered if o.name == picked)
        self.explanations.append({
            "choice": choice, "fallback": base.name, "chosen": picked,
            "changed": picked != base.name, "reason": reason,
            "outdated_set_aside": self.outdated,
            "evidence": {k: v.to_dict() for k, v in evidence.items()}})
        return option

    @staticmethod
    def decide(fallback: str, evidence: dict[str, OptionEvidence]) -> tuple[str, str]:
        if not evidence:
            return fallback, "no memory"
        f = evidence[fallback]
        candidates = [e for name, e in evidence.items()
                      if name != fallback and e.configurations >= MIN_CONFIGURATIONS]
        if not candidates:
            return fallback, "no alternative with enough independent evidence"
        if f.configurations >= MIN_CONFIGURATIONS_FALLBACK:
            reliable = [e for e in candidates
                        if e.lower_bound > f.success + RELIABILITY_MARGIN]
            if reliable:
                best = max(reliable, key=lambda e: (e.lower_bound, -e.mean_time_s))
                return best.option, (f"more reliable: bound {best.lower_bound:.2f} vs "
                                     f"{fallback} success {f.success:.2f}")
        if f.configurations >= MIN_CONFIGURATIONS and f.mean_time_s == f.mean_time_s:
            faster = [e for e in candidates
                      if e.completion >= f.completion
                      and e.local_success >= f.local_success and e.unsafe == 0
                      and e.local_bound >= MIN_BOUND_FOR_TIME
                      and e.mean_time_s == e.mean_time_s
                      and e.mean_time_s < f.mean_time_s - TIME_MARGIN_S]
            if faster:
                best = min(faster, key=lambda e: e.mean_time_s)
                return best.option, (f"faster at no loss: {best.mean_time_s:.1f} s vs "
                                     f"{f.mean_time_s:.1f} s")
        return fallback, "evidence does not favour another option"
