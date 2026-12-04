"""Items 19-20: targeted collection of additional experience.

The collection matrix (``experiments/phase8_population.json``) targets the
cells item 18 found without evidence, on new seeds of the
``8-population`` partition:

- **option targets**: one named option at one choice point, every other
  choice at its validated nominal option (the Phase 6C collection
  design), part and fixture varied, no injected failure. An option the
  current state rules out is recorded as not executed and yields no
  experience;
- **failure targets**: episodes with one injected failure, run by
  ``tuned-v3`` and by ``memory-disabled-v3`` (reactive-v3), so the store
  gains experience of choices made under failures. The injected failure's
  identity is never written into an experience: experiences hold only what
  the controller observed and what followed. Which episodes had failures
  is kept in the collection's own provenance, used to build the
  normal-only store of item 22.

Each finished episode's experiences (one per choice point) are computed
inside the worker from the episode itself, exactly as Phase 6C built them
(``memory.v3.experience``), with the Phase 8 partition tag.

**Serialising (item 20 correction).** The frozen
``StrategyExperience.to_entry`` labels an entry through the Phase 6C
partition table and raises on any other partition, so a Phase 8
experience cannot pass through it. ``entry_of`` builds the same entry
(same payload, metrics, summary and tags) with the Phase 8 label
(``PARTITION_LABEL``) and a ``partition_8`` tag in place of
``partition_6c`` (a Phase 6C experience keeps its own tags). A measurement
stored as NaN reads back as None and is left out of the metrics, as the
frozen code leaves out NaN. The payload is what the frozen ``store.from_payload``
and ``StrategyExperience.from_entry`` read back, unchanged.
"""

from __future__ import annotations

import json
import math
import random
from dataclasses import asdict
from pathlib import Path
from typing import Any

from cnc_tending.analysis.strategy_compare import FixedSelector
from cnc_tending.memory.contracts import MemoryEntry
from cnc_tending.memory.v3.experience import (
    KIND,
    StrategyExperience,
    category,
    execution_of,
    local_outcome,
)
from cnc_tending.phase8 import controllers as registry
from cnc_tending.phase8.matrix import variation
from cnc_tending.phase8.partitions import partition_of_seed, require, seeds
from cnc_tending.phase8.runner import SUBSTITUTIONS, Configuration, Episode, execute
from cnc_tending.strategy.parameters import ActionOption

COLLECTION_VERSION = "phase8-population/1"
COLLECTOR = "collect"      # controller-name prefix of option targets
PARTITION_LABEL = {"6c-population": "population", "8-population": "population",
                   "8-transfer-population": "transfer-population",
                   "8-evaluation": "evaluation-sequence"}


def payload_of(e: StrategyExperience) -> dict[str, Any]:
    payload = asdict(e)
    payload["option"] = e.option.to_dict()
    return payload


def entry_of(e: StrategyExperience) -> MemoryEntry:
    """``StrategyExperience.to_entry`` for a Phase 8 partition."""
    # a stored NaN measurement reads back as None: left out, as NaN is
    metrics = {k: v for k, v in e.execution.items()
               if v is not None and math.isfinite(v)}
    metrics["cycle_time_s"] = e.cycle_time_s
    versions = ",".join(f"{k}={v}" for k, v in sorted(e.versions.items()))
    return MemoryEntry(
        e.experience_id, KIND, e.choice, e.local_success,
        f"{e.choice}={e.option.name} on {e.context.get('shape')}: "
        f"{'ok' if e.local_success else e.local_reason}",
        tags=(f"partition:{PARTITION_LABEL[e.partition]}",
              f"{'partition_6c' if e.partition.startswith('6c') else 'partition_8'}:"
              f"{e.partition}", f"choice:{e.choice}",
              f"option:{e.option.name}", f"shape:{e.context.get('shape')}",
              f"versions:{versions}", *e.tags),
        payload=payload_of(e), metrics=metrics)


def collector(choice: str, option: str) -> str:
    name = f"{COLLECTOR}-{choice}-{option}"
    registry.register(registry.Phase8Controller(
        name, "tuned-v3", note=f"collection instrument: {option} at {choice}, "
        "nominal elsewhere; not a controller"))
    return name


def experiences_of(found: Any, decisions: list[dict[str, Any]], episode_id: str,
                   configuration: str, seed: int,
                   terminal: dict[str, Any] | None) -> list[StrategyExperience]:
    """``memory.v3.experience.experiences`` with the Phase 8 partition."""
    partition = partition_of_seed(seed)
    out = []
    for decision in decisions:
        choice = decision["choice"]
        ok, reason = local_outcome(choice, found)
        out.append(StrategyExperience(
            f"{episode_id}:{choice}", episode_id, configuration, seed, partition,
            choice, ActionOption.from_dict(decision["chosen"]), decision["selector"],
            dict(decision["context"]), tuple(decision["offered"]),
            tuple(decision["valid"]), dict(decision["versions"]),
            execution_of(choice, found, decision), ok, reason,
            bool(found.success), category(found, terminal),
            float(found.cycle_time_s), bool(found.dropped)))
    return out


def _collect(record: dict[str, Any], found: Any, cell: Any, terminal: Any) -> None:
    decisions = [{k: v for k, v in d.items() if k not in ("true_context",
                                                         "observation")}
                 for d in getattr(cell, "decisions", [])]
    found_experiences = experiences_of(
        found, decisions, record["key"], record["unit"], int(record["seed"]),
        terminal.to_dict())
    record["experiences"] = [payload_of(e) for e in found_experiences]


def run_collection_episode(episode: Episode) -> dict[str, Any]:
    name = episode.controller
    selector = None
    if name.startswith(COLLECTOR + "-"):
        _, choice, option = name.split("-", 2)
        collector(choice, option)
        selector = FixedSelector(choice, option)
    record, _ = execute(episode, selector, finish=_collect)
    record.setdefault("experiences", [])
    return record


def load(path: Path) -> tuple[dict[str, Any], list[Episode]]:
    matrix = json.loads(path.read_text())
    partition = matrix["partition"]
    pool = list(seeds(partition))
    random.Random(matrix["seed"]).shuffle(pool)
    # "skip": continue an earlier collection's seed sequence (same shuffle
    # seed) past the seeds it used, so no configuration repeats
    draw = iter(pool[matrix.get("skip", 0):])
    layout = matrix.get("layout", "standard")
    episodes: list[Episode] = []
    index = 0
    for target in matrix["targets"]:
        for part in target["parts"]:
            for scenario in target.get("scenarios", [None]):
                for _ in range(target["seeds_per_part"]):
                    seed = next(draw)
                    require(seed, partition)
                    used = SUBSTITUTIONS.get(part, {}).get(str(scenario), part) \
                        if scenario else part
                    failures = ((str(scenario), str(target["severity"]), "default"),) \
                        if scenario else ()
                    c = Configuration(matrix["run"], partition, index, used, seed,
                                      variation(used, seed, matrix), failures=failures,
                                      layout=layout)
                    index += 1
                    for option in target.get("options", []):
                        episodes.append(Episode(c, collector(target["choice"], option)))
                    for name in target.get("controllers", []):
                        episodes.append(Episode(c, name))
    keys = [e.key for e in episodes]
    if len(keys) != len(set(keys)):
        raise ValueError(f"{path}: the collection repeats an episode")
    return matrix, episodes
