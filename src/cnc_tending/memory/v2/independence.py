"""How much independent evidence does a set of experiences carry?

Records are never deleted (unsuccessful ones included); instead each is
assigned an *evidence unit*: the physical configuration it came from,
as an opaque hash (scenario, severity, part and seed are hashed together,
so no label is readable). Ranking counts support per unit, so repeated
attempts in one episode, and episodes that re-ran one configuration
(the reactive/exploratory twins of Phase 6, or paired branches), are not
counted as independent confirmations.

- Phase 6B records carry ``configuration`` in their provenance.
- Phase 6 records do not; their unit comes from the run index
  (``docs/data/memory_population_episodes.jsonl``: episode id -> runner
  key), hashed the same way. Without either, the episode is the unit.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from cnc_tending.memory.experience import RecoveryExperience


def opaque(configuration: str) -> str:
    return hashlib.sha256(configuration.encode()).hexdigest()[:12]


def configuration_index(path: Path) -> dict[str, str]:
    """Episode id -> opaque configuration hash, from a run index whose keys
    are ``set|controller|scenario|severity|part|seed``."""
    index = {}
    for line in path.read_text().splitlines():
        record = json.loads(line)
        parts = record["key"].split("|")
        index[record["episode_id"]] = opaque("|".join(parts[2:]))
    return index


def unit(experience: RecoveryExperience, index: Mapping[str, str]) -> str:
    tag = experience.provenance.get("configuration")
    if tag:
        return tag
    return index.get(experience.identity.episode_id, experience.identity.episode_id)


def content_hash(experience: RecoveryExperience) -> str:
    data = {"before": experience.before.to_dict(),
            "action": experience.action.to_dict(),
            "outcome": experience.outcome.to_dict()}
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()[:16]


def accounting(experiences: Iterable[RecoveryExperience],
               index: Mapping[str, str] | None = None) -> dict[str, Any]:
    items = list(experiences)
    index = dict(index or {})
    contents = Counter(content_hash(e) for e in items)
    per_episode = Counter(e.identity.episode_id for e in items)
    units = {unit(e, index) for e in items}
    episodes_per_unit: Counter[str] = Counter()
    for episode in {e.identity.episode_id for e in items}:
        member = next(e for e in items if e.identity.episode_id == episode)
        episodes_per_unit[unit(member, index)] += 1
    contexts = {json.dumps(e.before.to_dict(), sort_keys=True) for e in items}
    return {
        "records": len(items),
        "duplicate_records": sum(n - 1 for n in contents.values() if n > 1),
        "repeated_attempts_within_episode": sum(n - 1 for n in per_episode.values()
                                                if n > 1),
        "episodes": len(per_episode),
        "independent_configurations": len(units),
        "repeated_configurations": sum(n - 1 for n in episodes_per_unit.values()
                                       if n > 1),
        "contextually_distinct": len(contexts),
    }
