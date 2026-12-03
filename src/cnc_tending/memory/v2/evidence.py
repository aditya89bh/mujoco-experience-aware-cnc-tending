"""Evidence-aware ranking and negative experience (ranking/2, items 20-21).

Ranking uses conservative estimators of the aggregated outcomes
(``memory.v2.aggregation``), with the similarity-weighted number of
independent units as the effective sample size:

- the **Wilson lower bound** (one-sided 90 %) of the local success rate
  ranks options, so thin evidence cannot outrank thick evidence on a
  point estimate;
- an option is **recommended** over the reactive default only when it
  has at least ``min_support`` independent units, no unsafe unit, and its
  lower bound exceeds the default's posterior mean by ``margin``;
- an option is **discouraged** (moved after the other options, never
  removed) when at least ``min_support`` units all failed, or when any
  unit ended unsafe and its upper bound is below one half;
- **escalation first** only on strong negative evidence: every offered
  non-terminal option has at least ``ESCALATE_SUPPORT`` units and none
  ever succeeded. Retrying something that has never worked in similar
  configurations wastes time and adds risk; escalation is the safe
  outcome the reactive policy would reach anyway, sooner.

Retries: when the stage already failed in this episode, evidence from
experiences that were themselves retries is preferred (``retry_view``).

These estimates describe what followed an action in recorded similar
contexts. They are associations, not causal effects, and the safety
supervisor checks every proposal independently.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, field

from cnc_tending.memory.v2.aggregation import ActionStats, Neighbour

RANKING_VERSION = "ranking/2"
Z_90 = 1.2816
ESCALATE_SUPPORT = 3


def wilson(successes: float, n: float, z: float = Z_90) -> tuple[float, float]:
    if n <= 0:
        return 0.0, 1.0
    p = min(max(successes / n, 0.0), 1.0)
    centre = p + z * z / (2 * n)
    spread = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    denom = 1 + z * z / n
    return max(0.0, (centre - spread) / denom), min(1.0, (centre + spread) / denom)


def posterior_mean(stats: ActionStats | None) -> float:
    return 0.5 if stats is None else (1.0 + stats.successes) / (2.0 + stats.weight)


@dataclass(frozen=True)
class RankedOption:
    variant: str
    lower: float
    upper: float
    mean: float
    units: int
    unsafe_units: int


@dataclass
class Verdict:
    recommended: str | None = None
    discouraged: set[str] = field(default_factory=set)
    escalate_first: bool = False
    reason: str = ""
    options: dict[str, RankedOption] = field(default_factory=dict)

    @property
    def abstains(self) -> bool:
        return self.recommended is None and not self.discouraged \
            and not self.escalate_first


def rank(stats: Mapping[str, ActionStats], offered: list[str], default: str,
         min_support: int = 2, margin: float = 0.1) -> Verdict:
    verdict = Verdict()
    for name in offered:
        s = stats.get(name)
        if s is None:
            continue
        low, high = wilson(s.successes, s.weight)
        verdict.options[name] = RankedOption(name, low, high, posterior_mean(s),
                                             s.units, s.unsafe_units)
        if s.units >= min_support and s.success_units == 0:
            verdict.discouraged.add(name)
        elif s.unsafe_units and high < 0.5:
            verdict.discouraged.add(name)
    if offered and all(name in stats and stats[name].units >= ESCALATE_SUPPORT
                       and stats[name].success_units == 0 for name in offered):
        verdict.escalate_first = True
        verdict.reason = "every option failed in every similar configuration"
        return verdict
    eligible = [o for o in verdict.options.values()
                if o.units >= min_support and o.unsafe_units == 0
                and o.variant not in verdict.discouraged]
    alternatives = [o for o in eligible if o.variant != default]
    if not alternatives:
        verdict.reason = "insufficient independent evidence"
        return verdict
    best = max(alternatives,
               key=lambda o: (o.lower, o.mean, -offered.index(o.variant)))
    base = posterior_mean(stats.get(default))
    reference = verdict.options.get(default)
    if best.lower - base >= margin:
        verdict.recommended = best.variant
        verdict.reason = "supported alternative"
    elif reference is not None and reference in eligible \
            and reference.lower >= best.lower:
        verdict.reason = "evidence agrees with the reactive default"
    else:
        verdict.reason = "alternative not clearly better than the default"
    return verdict
    best = max(eligible, key=lambda o: (o.lower, o.mean, -offered.index(o.variant)))
    base = posterior_mean(stats.get(default))
    if best.variant == default:
        verdict.reason = "evidence agrees with the reactive default"
    elif best.lower - base >= margin:
        verdict.recommended = best.variant
        verdict.reason = "supported alternative"
    else:
        verdict.reason = "alternative not clearly better than the default"
    return verdict


def retry_view(neighbours: list[Neighbour], is_retry: bool) -> list[Neighbour]:
    """Prefer experiences in the same retry position as the query; with
    none, keep all (and the evidence is weaker by construction)."""
    same = [n for n in neighbours
            if (n.experience.identity.attempt_index > 0) == is_retry]
    return same or neighbours
