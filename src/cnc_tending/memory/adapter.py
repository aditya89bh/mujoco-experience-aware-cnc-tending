"""Adapter from the memory port to robot-experience-memory.

Persistence, duplicate protection and coarse filtering are those of the
external package (``robot_experience_memory.store``); this module only
maps ``MemoryEntry`` onto its ``ExperienceBundle`` and back:

- the entry identifier keys the experience and its four linked records;
- ``action_type`` and ``success`` map onto the package's action and
  outcome fields, so its store-side filters apply;
- the JSON payload is kept whole in the state snapshot's sensor readings;
- ``kind`` is the action command and a metadata tag.

The storage timestamp is derived from the payload's simulated time when
present, so two stores populated by the same episodes hold identical
records.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from pydantic import ValidationError
from robot_experience_memory.models import (
    ActionRecord,
    ExperienceRecord,
    Metadata,
    OutcomeRecord,
    StateSnapshot,
)
from robot_experience_memory.store import (
    DuplicateExperienceError,
    ExperienceBundle,
    ExperienceFilter,
    InMemoryStore,
    JSONLMemoryStore,
    MemoryStore,
    MemoryStoreError,
    Pagination,
    SQLiteMemoryStore,
)

from cnc_tending.memory.contracts import (
    DuplicateEntryError,
    EntryQuery,
    MemoryEntry,
    MemoryUnavailableError,
    ReadOnlyStoreError,
    StoreHealth,
)

Backend = Literal["memory", "jsonl", "sqlite"]
ROBOT_ID = "franka-panda-cnc-cell"
ENVIRONMENT = "mujoco-cnc-tending"
EPOCH = datetime(2026, 1, 1, tzinfo=UTC)


def _stored_at(entry: MemoryEntry) -> datetime:
    order = entry.payload.get("order")
    return EPOCH + timedelta(seconds=float(order)) if isinstance(
        order, (int, float)) else EPOCH


def to_bundle(entry: MemoryEntry) -> ExperienceBundle:
    key = entry.entry_id
    return ExperienceBundle(
        experience=ExperienceRecord(experience_id=key, state_id=key, action_id=key,
                                    outcome_id=key, metadata_id=key),
        state=StateSnapshot(state_id=key,
                            sensor_readings={"payload": json.loads(json.dumps(
                                dict(entry.payload)))}),
        action=ActionRecord(action_id=key, action_type=entry.action_type,
                            command=entry.kind, controller=None),
        outcome=OutcomeRecord(outcome_id=key, success=entry.success,
                              summary=entry.summary,
                              metrics={k: float(v) for k, v in entry.metrics.items()}),
        metadata=Metadata(metadata_id=key, robot_id=ROBOT_ID, environment=ENVIRONMENT,
                          tags=(entry.kind, *[t for t in entry.tags
                                              if t != entry.kind])),
        stored_at=_stored_at(entry),
    )


def from_bundle(bundle: ExperienceBundle) -> MemoryEntry:
    payload: dict[str, Any] = dict(bundle.state.sensor_readings.get("payload", {}))
    kind = bundle.action.command
    return MemoryEntry(
        entry_id=bundle.experience_id, kind=kind,
        action_type=bundle.action.action_type, success=bundle.outcome.success,
        summary=bundle.outcome.summary,
        tags=tuple(t for t in bundle.metadata.tags if t != kind),
        payload=payload, metrics=dict(bundle.outcome.metrics))


def open_store(backend: Backend, path: Path | None) -> MemoryStore:
    try:
        if backend == "memory":
            return InMemoryStore()
        if path is None:
            raise MemoryUnavailableError(f"{backend} store needs a path")
        if backend == "jsonl":
            return JSONLMemoryStore(path)
        if backend == "sqlite":
            return SQLiteMemoryStore(path)
    except (OSError, ValidationError, ValueError, MemoryStoreError) as exc:
        raise MemoryUnavailableError(f"cannot open {backend} store: {exc}") from exc
    raise MemoryUnavailableError(f"unknown backend {backend!r}")


class ExternalMemoryAdapter:
    """``MemoryPort`` backed by a robot-experience-memory store."""

    def __init__(self, store: MemoryStore, *, backend: str = "memory",
                 read_only: bool = False) -> None:
        self._store: MemoryStore | None = store
        self.backend = backend
        self.read_only = read_only

    @classmethod
    def open(cls, backend: Backend, path: Path | None = None, *,
             read_only: bool = False) -> ExternalMemoryAdapter:
        if read_only and backend != "memory" and (path is None or not path.exists()):
            raise MemoryUnavailableError(f"read-only store {path} does not exist")
        return cls(open_store(backend, path), backend=backend, read_only=read_only)

    @property
    def writable(self) -> bool:
        return not self.read_only and self._store is not None

    def _require(self) -> MemoryStore:
        if self._store is None:
            raise MemoryUnavailableError("store is closed")
        return self._store

    def record(self, entry: MemoryEntry) -> None:
        store = self._require()
        if self.read_only:
            raise ReadOnlyStoreError(f"cannot record {entry.entry_id}: read-only")
        try:
            store.put(to_bundle(entry))
        except DuplicateExperienceError as exc:
            raise DuplicateEntryError(entry.entry_id) from exc
        except (OSError, MemoryStoreError) as exc:
            raise MemoryUnavailableError(str(exc)) from exc

    def lookup(self, entry_id: str) -> MemoryEntry | None:
        try:
            bundle = self._require().get(entry_id)
        except (OSError, MemoryStoreError) as exc:
            raise MemoryUnavailableError(str(exc)) from exc
        return None if bundle is None else from_bundle(bundle)

    def retrieve(self, query: EntryQuery) -> list[MemoryEntry]:
        filters = ExperienceFilter(action_type=query.action_type,
                                   success=query.success,
                                   tag=query.tag or query.kind)
        both = bool(query.kind and query.tag)
        try:
            bundles = self._require().list(
                filters=filters,
                pagination=Pagination(limit=query.limit)
                if query.limit and not both else None)
        except (OSError, MemoryStoreError) as exc:
            raise MemoryUnavailableError(str(exc)) from exc
        entries = [from_bundle(b) for b in bundles]
        if both:
            entries = [e for e in entries if e.kind == query.kind][:query.limit]
        return entries

    def health(self) -> StoreHealth:
        try:
            count = len(self._require().list())
        except (MemoryUnavailableError, OSError, MemoryStoreError) as exc:
            return StoreHealth(False, self.backend, 0, False, str(exc))
        return StoreHealth(True, self.backend, count, self.writable)

    def close(self) -> None:
        self._store = None
