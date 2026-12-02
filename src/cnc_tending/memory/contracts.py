"""The memory port: a narrow, simulator-independent storage contract.

Nothing here refers to MuJoCo, the cell or the recovery package. Entries
carry JSON-ready payloads; the CNC-specific schema lives in
``memory.schema`` and the external package behind ``memory.adapter``.

Stores are append-only. An outcome that becomes known later (for example
whether the whole episode completed) is recorded as a separate entry
that references the earlier one, so a stored action result is never
rewritten.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol


class MemoryStoreError(Exception):
    """Base class for memory-store failures."""


class MemoryUnavailableError(MemoryStoreError):
    """The store cannot be reached or opened."""


class DuplicateEntryError(MemoryStoreError):
    """An entry with this identifier is already stored."""


class ReadOnlyStoreError(MemoryStoreError):
    """A write was attempted on a read-only store."""


@dataclass(frozen=True)
class MemoryEntry:
    """One stored record."""

    entry_id: str
    kind: str                    # e.g. "recovery_attempt", "episode_outcome"
    action_type: str             # the recovery action, or the record kind
    success: bool
    summary: str
    tags: tuple[str, ...] = ()
    payload: Mapping[str, Any] = field(default_factory=dict)
    metrics: Mapping[str, float] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for name in ("entry_id", "kind", "action_type", "summary"):
            if not str(getattr(self, name)).strip():
                raise ValueError(f"{name} must be non-empty")
        if len(set(self.tags)) != len(self.tags):
            raise ValueError("tags must be unique")


@dataclass(frozen=True)
class EntryQuery:
    """Coarse selection pushed down to the store; fine-grained similarity
    is computed by the retrieval layer, not the store."""

    kind: str | None = None
    action_type: str | None = None
    success: bool | None = None
    tag: str | None = None
    limit: int | None = None

    def __post_init__(self) -> None:
        if self.limit is not None and self.limit <= 0:
            raise ValueError("limit must be positive")


@dataclass(frozen=True)
class StoreHealth:
    ok: bool
    backend: str
    entries: int
    writable: bool
    detail: str = ""


class MemoryPort(Protocol):
    """What the recovery side needs from persistent memory."""

    @property
    def writable(self) -> bool: ...

    def record(self, entry: MemoryEntry) -> None:
        """Store one entry. Raises DuplicateEntryError or ReadOnlyStoreError."""
        ...

    def lookup(self, entry_id: str) -> MemoryEntry | None: ...

    def retrieve(self, query: EntryQuery) -> list[MemoryEntry]:
        """Entries matching the coarse query, in stable store order."""
        ...

    def health(self) -> StoreHealth: ...

    def close(self) -> None: ...
