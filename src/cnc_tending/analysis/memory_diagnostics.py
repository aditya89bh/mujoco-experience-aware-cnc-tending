"""Inspection and diagnostics of a memory store.

Answers whether a corpus can support memory-based action selection at
all: how many experiences, of which actions and outcomes, from which
sources and contexts; whether records are duplicated or missing their
context; where experiences conflict; and, above all, in which contexts
the corpus holds evidence about more than one alternative action. A
corpus with only one action per context can only tell a policy when to
stop trying, never which option to prefer.
"""

from __future__ import annotations

import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Any

from cnc_tending.memory.contracts import MemoryPort
from cnc_tending.memory.experience import EpisodeRecord, RecoveryExperience
from cnc_tending.memory.features import extract
from cnc_tending.memory.normalization import physical
from cnc_tending.memory.persistence import load_valid
from cnc_tending.memory.ranking import TERMINAL, chain_success
from cnc_tending.memory.similarity import physical_similarity
from cnc_tending.memory.stores import store_fingerprint


def context_key(e: RecoveryExperience) -> str:
    b = e.before
    return f"{b.stage}|{b.condition or '?'}|{b.part_shape}"


@dataclass(frozen=True)
class Diagnostics:
    summary: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return self.summary


def diagnose(store: MemoryPort, neighbours: bool = True) -> Diagnostics:
    experiences, episodes, problems = load_valid(store)
    executed = [e for e in experiences if e.after is not None]
    movable = [e for e in executed if e.action.action not in TERMINAL]
    succeeded = chain_success(experiences)
    groups: dict[str, dict[str, list[bool]]] = defaultdict(lambda: defaultdict(list))
    for e in movable:
        groups[context_key(e)][e.action.variant].append(
            succeeded[e.identity.experience_id])
    alternatives = {k: sorted(v) for k, v in groups.items() if len(v) >= 2}
    conflicting = {f"{k} :: {variant}": {"successes": sum(o),
                                         "failures": len(o) - sum(o)}
                   for k, v in groups.items() for variant, o in v.items()
                   if 0 < sum(o) < len(o)}
    content = Counter((e.identity.episode_id, e.identity.attempt_index)
                      for e in experiences)
    summary: dict[str, Any] = {
        "fingerprint": store_fingerprint(store),  # type: ignore[arg-type]
        "experiences": len(experiences),
        "executed": len(executed),
        "refused": len(experiences) - len(executed),
        "episodes": len(episodes),
        "unreadable_records": len(problems),
        "duplicate_attempts": sum(n - 1 for n in content.values() if n > 1),
        "missing_context": sum(1 for e in experiences
                               if e.before.condition in ("", "unknown")),
        "levels": dict(Counter(e.outcome.level.value for e in experiences)),
        "actions": dict(Counter(e.action.variant for e in executed)),
        "local_successes": sum(succeeded[e.identity.experience_id] for e in movable),
        "local_failures": sum(not succeeded[e.identity.experience_id]
                              for e in movable),
        "escalations": len(executed) - len(movable),
        "episode_outcomes": dict(Counter(r.outcome.level.value for r in episodes)),
        "sources": dict(Counter(e.provenance.get("generation", "?")
                                for e in experiences)),
        "controllers": dict(Counter(e.provenance.get("source_controller", "?")
                                    for e in experiences)),
        "partitions": dict(Counter(e.provenance.get("partition", "?")
                                   for e in experiences)),
        "stages": dict(Counter(e.before.stage for e in executed)),
        "conditions": dict(Counter(e.before.condition for e in executed)),
        "part_shapes": dict(Counter(e.before.part_shape for e in executed)),
        "context_groups": len(groups),
        "groups_with_alternatives": len(alternatives),
        "alternatives": alternatives,
        "conflicting_groups": conflicting,
        "evidence_per_group": {k: {v: {"n": len(o), "successes": sum(o)}
                                   for v, o in sorted(vs.items())}
                               for k, vs in sorted(groups.items())},
    }
    if neighbours:
        summary["nearest_other_episode_similarity"] = _nearest(movable)
    return Diagnostics(summary)


def _nearest(experiences: list[RecoveryExperience]) -> dict[str, float]:
    """For each experience, the physical similarity of the most similar
    experience from another episode in the same context group: how close
    stored situations are to one another (a retrieval relevance proxy)."""
    norm = physical()
    vectors = {e.identity.experience_id: norm.normalise(extract(e.before))
               for e in experiences}
    best = []
    for e in experiences:
        same = [o for o in experiences if context_key(o) == context_key(e)
                and o.identity.episode_id != e.identity.episode_id]
        if same:
            best.append(max(physical_similarity(vectors[e.identity.experience_id],
                                                vectors[o.identity.experience_id]
                                                ).similarity for o in same))
    if not best:
        return {"n": 0}
    return {"n": len(best), "median": statistics.median(best), "min": min(best),
            "max": max(best)}


def episode_records(store: MemoryPort) -> list[EpisodeRecord]:
    return load_valid(store)[1]
