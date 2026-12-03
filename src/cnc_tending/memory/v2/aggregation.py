"""Contextual action-outcome aggregation (aggregation/2).

For the experiences retrieved for one decision (compatible, similar
enough, each with its similarity weight), outcomes are aggregated per
action variant in two steps:

1. within an **independent evidence unit** (one physical configuration:
   repeated attempts, re-runs and paired branches of it count once), the
   unit's rates are the means over its attempts;
2. across units, a similarity-weighted mean, and counts of units.

Per variant this gives: independent units, attempts, and the rates of
verified local success (chain-aware, as v1), task resumption, episode
completion, later safe escalation, unsafe termination, and the mean
action duration. These are observational summaries of what followed the
action in similar recorded contexts, not causal effects.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from cnc_tending.memory.experience import EpisodeRecord, RecoveryExperience
from cnc_tending.memory.ranking import TERMINAL, chain_success
from cnc_tending.memory.v2.independence import unit

AGGREGATION_VERSION = "aggregation/2"


@dataclass(frozen=True)
class Neighbour:
    experience: RecoveryExperience
    similarity: float


@dataclass(frozen=True)
class ActionStats:
    variant: str
    action: str
    units: int
    attempts: int
    weight: float               # sum of unit similarity weights
    successes: float            # similarity-weighted unit success rates (sum)
    failures: float
    verified: float             # weighted rates in [0, 1]
    resumed: float
    completed: float
    escalated: float
    unsafe: float
    unsafe_units: int
    success_units: int
    failure_units: int
    mean_duration_s: float


def _mean(values: Sequence[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def aggregate(neighbours: Iterable[Neighbour],
              episodes: Mapping[str, EpisodeRecord],
              index: Mapping[str, str] | None = None,
              chain: Mapping[str, bool] | None = None) -> dict[str, ActionStats]:
    """``chain`` maps experience ids to chain-aware local success; when not
    given it is computed from the neighbours themselves."""
    items = [n for n in neighbours if n.experience.after is not None
             and n.experience.action.action not in TERMINAL]
    success = dict(chain) if chain is not None else chain_success(
        n.experience for n in items)
    index = dict(index or {})
    grouped: dict[str, dict[str, list[Neighbour]]] = defaultdict(
        lambda: defaultdict(list))
    for n in items:
        grouped[n.experience.action.variant][unit(n.experience, index)].append(n)
    out = {}
    for variant_name, units in grouped.items():
        totals: dict[str, float] = defaultdict(float)
        weight = 0.0
        counts = {"unsafe": 0, "success": 0, "failure": 0}
        attempts = 0
        durations: list[float] = []
        for rows in units.values():
            w = max(r.similarity for r in rows)
            weight += w
            attempts += len(rows)
            exps = [r.experience for r in rows]
            ok = _mean([float(success.get(e.identity.experience_id, False))
                        for e in exps])
            outcomes = [episodes.get(e.identity.episode_id) for e in exps]
            rates = {
                "success": ok,
                "verified": _mean([float(e.outcome.level.value == "verified")
                                   for e in exps]),
                "resumed": _mean([float(e.outcome.resumed) for e in exps]),
                "completed": _mean([float(o is not None and o.outcome.terminal_category
                                          == "completed") for o in outcomes]),
                "escalated": _mean([float(o is not None and o.outcome.terminal_category
                                          == "safe_stop") for o in outcomes]),
                "unsafe": _mean([float(o is not None and o.outcome.terminal_category
                                       == "unsafe_stop") for o in outcomes]),
            }
            for key, value in rates.items():
                totals[key] += w * value
            counts["unsafe"] += rates["unsafe"] > 0
            counts["success"] += ok > 0
            counts["failure"] += ok < 1
            durations += [e.outcome.duration_s for e in exps]
        first = next(iter(units.values()))[0].experience.action.action
        out[variant_name] = ActionStats(
            variant_name, first, len(units), attempts, weight,
            totals["success"], weight - totals["success"],
            totals["verified"] / weight, totals["resumed"] / weight,
            totals["completed"] / weight, totals["escalated"] / weight,
            totals["unsafe"] / weight, counts["unsafe"], counts["success"],
            counts["failure"], _mean(durations))
    return out


def episode_map(records: Iterable[EpisodeRecord]) -> dict[str, EpisodeRecord]:
    return {r.outcome.episode_id: r for r in records}
