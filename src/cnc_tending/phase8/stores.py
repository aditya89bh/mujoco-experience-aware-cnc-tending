"""Items 20-23: the expanded store, its subsets and memory restricted to
one choice point.

**Expanded store (item 20).** ``build_expanded`` writes a new SQLite store
(never over an existing one) holding the 450 experiences of the frozen
Phase 7 store, copied unchanged (same payload and tags, written through
``population.entry_of``), plus every experience of the Phase 8
collection. The frozen store file is only read. Every experience must come
from a storable partition (``phase8.partitions.STORABLE_8``); a
development, calibration or evaluation seed is refused.

**Variants (items 21-22).** Every other store is a reproducible selection
of experience identifiers from the expanded store, written to
``docs/data/phase8_store_variants.json`` with its coverage. Selections are
by configuration (all experiences of a configuration together), so
evidence counts stay counts of independent configurations:

- ``x25a``, ``x25b``, ``x50a``: 25 % and 50 % of the expanded store's
  configurations, drawn with fixed seeds; ``x100``: all of it;
- ``div450``: about as many experiences as the original store (450), drawn
  evenly across every choice/shape/option cell: same size, more action
  diversity than the original store;
- ``nofail``: the expanded store without the injected-failure episodes:
  normal manufacturing experience only.

**Restricted memory (item 23).** ``RestrictedMemorySelector`` is the frozen
hybrid selector that consults memory only at the named choice points and
takes its fallback's (reactive-v3) pick at the others. The physical
actions are unchanged. Recovery decisions are not made by the memory
selectors in this system (the shared ``reactive-v2`` recovery decides
them), so "failure recovery only" is not a supported restriction; memory
evidence about choices made under failures is tested through ``nofail``
instead.
"""

from __future__ import annotations

import hashlib
import json
import random
from collections import defaultdict
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

from cnc_tending.memory.adapter import ExternalMemoryAdapter
from cnc_tending.memory.v3 import coverage, store
from cnc_tending.memory.v3.experience import StrategyExperience
from cnc_tending.memory.v3.selector import MIN_CONFIGURATIONS, MemorySelector
from cnc_tending.phase8 import controllers as registry
from cnc_tending.phase8.partitions import STORABLE_8, partition_of_seed
from cnc_tending.phase8.population import entry_of
from cnc_tending.phase8.runner import SELECTOR_FACTORIES
from cnc_tending.strategy.cell import Selector, StrategyCell
from cnc_tending.strategy.parameters import ActionOption

ORIGINAL = Path("docs/data/phase6c_store_population_1.sqlite")
EXPANDED = Path("docs/data/phase8_store_expanded.sqlite")
VARIANTS = Path("docs/data/phase8_store_variants.json")
TARGET = Path("docs/data/phase8_store_target.sqlite")      # item 38
STORE_VERSION_8 = "strategy-store/1+phase8"


def check_storable(e: StrategyExperience) -> None:
    found = partition_of_seed(e.seed)
    if found != e.partition:
        raise ValueError(f"{e.experience_id}: tagged {e.partition}, seed in {found}")
    if found not in STORABLE_8:
        raise ValueError(f"{e.experience_id}: {found} experience may not be stored")


def write(experiences: Iterable[StrategyExperience],
          destination: Path) -> dict[str, Any]:
    found = list(experiences)
    for e in found:
        check_storable(e)
    ids = [e.experience_id for e in found]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate experience ids")
    if destination.exists():
        raise FileExistsError(f"{destination} exists; stores are built once")
    destination.parent.mkdir(parents=True, exist_ok=True)
    port = ExternalMemoryAdapter.open("sqlite", destination)
    for e in found:
        port.record(entry_of(e))
    port.close()
    return describe(load(destination))


def load(path: Path) -> list[StrategyExperience]:
    return store.load(path, partitions=STORABLE_8)


def population_experiences(records: Iterable[dict[str, Any]]
                           ) -> list[StrategyExperience]:
    out = []
    for r in records:
        for payload in r.get("experiences", []):
            out.append(store.from_payload(payload))
    return out


def build_expanded(records: Sequence[dict[str, Any]],
                   destination: Path = EXPANDED) -> dict[str, Any]:
    original = store.load(ORIGINAL)
    return write([*original, *population_experiences(records)], destination)


def build_target(records: Sequence[dict[str, Any]],
                 destination: Path = TARGET) -> dict[str, Any]:
    """Item 38: the target-cell store, holding only experience collected
    in the second workcell (8-transfer-population)."""
    found = population_experiences(records)
    if any(e.partition != "8-transfer-population" for e in found):
        raise ValueError("the target store holds second-cell experience only")
    return write(found, destination)


# --- variants -------------------------------------------------------------------------

def describe(experiences: Sequence[StrategyExperience]) -> dict[str, Any]:
    cells = coverage.cells(experiences)
    return {"experiences": len(experiences),
            "configurations": len({e.configuration for e in experiences}),
            "cells": len(cells),
            "covered_cells": sorted(k for k, v in cells.items()
                                    if v["configurations"] >= MIN_CONFIGURATIONS),
            "by_partition": dict(sorted(_count(e.partition for e in experiences)
                                        .items()))}


def _count(values: Iterable[str]) -> dict[str, int]:
    out: dict[str, int] = defaultdict(int)
    for v in values:
        out[v] += 1
    return dict(out)


def fraction(experiences: Sequence[StrategyExperience], share: float,
             seed: int) -> list[str]:
    configs = sorted({e.configuration for e in experiences})
    keep = set(random.Random(seed).sample(configs, round(share * len(configs))))
    return sorted(e.experience_id for e in experiences if e.configuration in keep)


def even(experiences: Sequence[StrategyExperience], size: int, seed: int) -> list[str]:
    """``size`` experiences drawn round-robin across choice/shape/option
    cells, each cell's experiences in a seeded order."""
    rng = random.Random(seed)
    cells: dict[str, list[StrategyExperience]] = defaultdict(list)
    for e in experiences:
        cells[f"{e.choice}|{e.context.get('shape')}|{e.option.name}"].append(e)
    queues = []
    for key in sorted(cells):
        group = sorted(cells[key], key=lambda e: e.experience_id)
        rng.shuffle(group)
        queues.append(group)
    picked: list[str] = []
    while len(picked) < size and any(queues):
        for q in queues:
            if q and len(picked) < size:
                picked.append(q.pop().experience_id)
    return sorted(picked)


def variants(expanded: Sequence[StrategyExperience],
             failure_episodes: set[str]) -> dict[str, list[str]]:
    original = [e for e in expanded if e.partition == "6c-population"]
    return {
        "original": sorted(e.experience_id for e in original),
        "x25a": fraction(expanded, 0.25, 8251), "x25b": fraction(expanded, 0.25, 8252),
        "x50a": fraction(expanded, 0.50, 8501),
        "x100": sorted(e.experience_id for e in expanded),
        "div450": even(expanded, len(original), 8450),
        "nofail": sorted(e.experience_id for e in expanded
                         if e.episode_id not in failure_episodes)}


def manifest(expanded_path: Path, failure_episodes: set[str]) -> dict[str, Any]:
    expanded = load(expanded_path)
    by_id = {e.experience_id: e for e in expanded}
    found = variants(expanded, failure_episodes)
    all_cells = set(coverage.cells(expanded))
    out: dict[str, Any] = {
        "expanded": {"path": str(expanded_path),
                     "sha256": hashlib.sha256(expanded_path.read_bytes()).hexdigest(),
                     "bytes": expanded_path.stat().st_size},
        "failure_episodes": sorted(failure_episodes), "variants": {}}
    for name, ids in found.items():
        chosen = [by_id[i] for i in ids]
        info = describe(chosen)
        info["missing_cells"] = sorted(all_cells - set(coverage.cells(chosen)))
        info["ids"] = ids
        out["variants"][name] = info
    return out


_CACHE: dict[str, list[StrategyExperience]] = {}


def variant(name: str, path: Path = VARIANTS) -> list[StrategyExperience]:
    if name == "target" and name not in _CACHE:
        _CACHE[name] = load(TARGET)
    if name not in _CACHE:
        data = json.loads(path.read_text())
        ids = set(data["variants"][name]["ids"])
        pool = load(Path(data["expanded"]["path"]))
        _CACHE[name] = [e for e in pool if e.experience_id in ids]
    return _CACHE[name]


# --- restricted memory and the store-variant controllers -------------------------

class RestrictedMemorySelector(MemorySelector):
    def __init__(self, experiences: Sequence[StrategyExperience], mode: str,
                 choices: Sequence[str]) -> None:
        super().__init__(experiences, mode)
        self.choices = tuple(choices)
        self.name = f"{self.name}[{'+'.join(self.choices)}]"

    def choose(self, choice: str, offered: list[ActionOption],
               cell: StrategyCell) -> ActionOption:
        if choice in self.choices:
            return super().choose(choice, offered, cell)
        base = self.fallback.choose(choice, offered, cell)
        self.explanations.append({
            "choice": choice, "fallback": base.name, "chosen": base.name,
            "changed": False, "reason": "memory not used at this choice point",
            "outdated_set_aside": self.outdated, "evidence": {}})
        return base


PREFIX = "memory-hybrid-p8-"


def _factory(spec: registry.Phase8Controller) -> Selector:
    experiences = variant(spec.store)
    if set(spec.choices) == {"grip", "carry", "insertion"}:
        return MemorySelector(experiences, "hybrid")
    return RestrictedMemorySelector(experiences, "hybrid", spec.choices)


SELECTOR_FACTORIES[PREFIX] = _factory

STORE_VARIANTS = ("x25a", "x25b", "x50a", "x100", "div450", "nofail")
for _name in STORE_VARIANTS:
    registry.register(registry.Phase8Controller(
        PREFIX + _name, "memory-hybrid-v3", _name,
        note=f"frozen hybrid selector reading store variant {_name}"))
for _choice in ("grip", "carry", "insertion"):
    registry.register(registry.Phase8Controller(
        f"{PREFIX}x100-{_choice}", "memory-hybrid-v3", "x100", (_choice,),
        note=f"frozen hybrid selector on x100, memory only at {_choice}"))
registry.register(registry.Phase8Controller(
    PREFIX + "target", "memory-hybrid-v3", "target",
    note="frozen hybrid selector reading only second-cell experience (item 38)"))
