"""Store isolation between experiment partitions.

Each role (development, population, validation, evaluation,
demonstration) has its own store, and ``IsolatedStore`` refuses any
entry whose provenance names a different partition, so experiences
cannot leak from one experiment into another's memory. Evaluation stores
are opened read-only. A store snapshot is a copy written once and then
only read; its fingerprint hashes the canonical content of every entry,
so two stores with the same experiences have the same fingerprint
whatever their backend or file timestamps.

Concurrency: the external SQLite store serialises writers with a file
lock. Population runs therefore write from one process (workers return
their recorded experiences to the parent), which keeps the store
deterministic.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from pathlib import Path

from cnc_tending.memory.adapter import ExternalMemoryAdapter
from cnc_tending.memory.configuration import ROLES, Role
from cnc_tending.memory.contracts import (
    EntryQuery,
    MemoryEntry,
    MemoryStoreError,
    StoreHealth,
)

# Partitions whose experiences a store of each role may hold.
ACCEPTS: dict[str, frozenset[str]] = {
    "development": frozenset({"development"}),
    "population": frozenset({"population"}),
    "validation": frozenset({"population"}),      # validation reads population memory
    "evaluation": frozenset({"population"}),      # frozen copy, read-only
    "demonstration": frozenset({"demonstration", "development"}),
}


class ContaminationError(MemoryStoreError):
    """An entry from another partition was about to enter this store."""


def partition_of(entry: MemoryEntry) -> str | None:
    tags = [t.split(":", 1)[1] for t in entry.tags if t.startswith("partition:")]
    return tags[0] if len(tags) == 1 else None


class IsolatedStore:
    """A memory port that only admits its role's partitions."""

    def __init__(self, port: ExternalMemoryAdapter, role: Role) -> None:
        if role not in ROLES:
            raise ValueError(f"unknown role {role!r}")
        if role == "evaluation" and port.writable:
            raise ValueError("an evaluation store must be opened read-only")
        self.port, self.role = port, role

    @property
    def writable(self) -> bool:
        return self.port.writable

    def record(self, entry: MemoryEntry) -> None:
        partition = partition_of(entry)
        if partition not in ACCEPTS[self.role]:
            raise ContaminationError(
                f"{entry.entry_id}: partition {partition!r} not allowed in a "
                f"{self.role} store")
        self.port.record(entry)

    def lookup(self, entry_id: str) -> MemoryEntry | None:
        return self.port.lookup(entry_id)

    def retrieve(self, query: EntryQuery) -> list[MemoryEntry]:
        return self.port.retrieve(query)

    def health(self) -> StoreHealth:
        return self.port.health()

    def close(self) -> None:
        self.port.close()


def role_path(root: Path, role: Role, name: str) -> Path:
    """One directory per role: stores of different roles never share a file."""
    if role not in ROLES or not name.replace("-", "").replace("_", "").isalnum():
        raise ValueError("invalid role or store name")
    return root / role / f"{name}.sqlite"


def canonical(entry: MemoryEntry) -> str:
    data = asdict(entry)
    data["tags"] = sorted(data["tags"])
    return json.dumps(data, sort_keys=True, separators=(",", ":"), default=str)


def store_fingerprint(port: ExternalMemoryAdapter | IsolatedStore) -> str:
    digest = hashlib.sha256()
    for line in sorted(canonical(e) for e in port.retrieve(EntryQuery())):
        digest.update(line.encode())
        digest.update(b"\n")
    return digest.hexdigest()


def snapshot_store(source: ExternalMemoryAdapter | IsolatedStore,
                   destination: Path) -> str:
    """Copy every entry into a new SQLite store; returns its fingerprint."""
    if destination.exists():
        raise FileExistsError(f"{destination} already exists; snapshots are immutable")
    target = ExternalMemoryAdapter.open("sqlite", destination)
    for entry in source.retrieve(EntryQuery()):
        target.record(entry)
    target.close()
    copy = ExternalMemoryAdapter.open("sqlite", destination, read_only=True)
    fingerprint = store_fingerprint(copy)
    if fingerprint != store_fingerprint(source):
        raise MemoryStoreError("snapshot differs from its source")
    return fingerprint
