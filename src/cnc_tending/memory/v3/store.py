"""The Phase 6C strategy experience store (item 32).

Strategy experiences are stored through the existing memory adapter as
entries of kind ``strategy_choice`` in a new SQLite store. The v1 and v2
stores are not touched. A store is built once from the records of
completed runs, then reopened read-only. Its fingerprint is the existing
``store_fingerprint`` over every entry.

Partition rules:

- Only ``6c-development`` and ``6c-population`` experience may enter. A
  6c-pilot seed, a Phase 7 reserved seed (5000-5999) or a seed outside
  the Phase 6C ranges is refused, and nothing is written.
- Each experience keeps its partition tag, so a run can restrict
  retrieval to one partition (``load(..., partitions=...)``).

``STORE_VERSION`` names this layout. It is recorded beside the
fingerprint in the documents that use a store.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from cnc_tending.memory.adapter import ExternalMemoryAdapter
from cnc_tending.memory.contracts import EntryQuery
from cnc_tending.memory.stores import store_fingerprint
from cnc_tending.memory.v3.experience import KIND, StrategyExperience
from cnc_tending.memory.v3.provenance import PARTITIONS_6C, RESERVED, partition_of_seed

STORE_VERSION = "strategy-store/1"
STORABLE = ("6c-development", "6c-population")


@dataclass(frozen=True)
class StoreReport:
    path: str
    version: str
    entries: int
    by_partition: dict[str, int]
    fingerprint: str


def from_payload(payload: dict[str, Any]) -> StrategyExperience:
    """A strategy experience from its stored payload (``to_entry().payload``)."""
    from cnc_tending.memory.contracts import MemoryEntry

    entry = MemoryEntry(str(payload["experience_id"]), KIND, str(payload["choice"]),
                        bool(payload["local_success"]), "stored", payload=payload)
    return StrategyExperience.from_entry(entry)


def check_storable(e: StrategyExperience) -> None:
    if e.seed in RESERVED:
        raise ValueError(f"{e.experience_id}: seed {e.seed} is reserved for Phase 7")
    partition = partition_of_seed(e.seed)      # raises outside Phase 6C ranges
    if partition != e.partition:
        raise ValueError(f"{e.experience_id}: partition tag {e.partition} but seed "
                         f"{e.seed} is in {partition}")
    if partition not in STORABLE:
        raise ValueError(f"{e.experience_id}: {partition} experience may not enter "
                         "a memory store")


def build(experiences: Iterable[StrategyExperience], destination: Path) -> StoreReport:
    """Write a new store (never over an existing one)."""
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
        port.record(e.to_entry())
    port.close()
    return report(destination)


def load(path: Path, partitions: Sequence[str] = STORABLE
         ) -> list[StrategyExperience]:
    port = ExternalMemoryAdapter.open("sqlite", path, read_only=True)
    try:
        entries = port.retrieve(EntryQuery(kind=KIND))
    finally:
        port.close()
    out = [StrategyExperience.from_entry(e) for e in entries]
    return sorted((e for e in out if e.partition in partitions),
                  key=lambda e: e.experience_id)


def report(path: Path) -> StoreReport:
    port = ExternalMemoryAdapter.open("sqlite", path, read_only=True)
    try:
        fingerprint = store_fingerprint(port)
        entries = port.retrieve(EntryQuery(kind=KIND))
    finally:
        port.close()
    counts = {p: 0 for p in PARTITIONS_6C}
    for entry in entries:
        counts[str(entry.payload["partition"])] += 1
    return StoreReport(str(path), STORE_VERSION, len(entries),
                       {k: v for k, v in counts.items() if v}, fingerprint)
