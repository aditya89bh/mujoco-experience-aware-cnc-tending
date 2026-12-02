"""The adapter maps memory entries onto robot-experience-memory stores."""

from pathlib import Path

import pytest

from cnc_tending.memory.adapter import ExternalMemoryAdapter, from_bundle, to_bundle
from cnc_tending.memory.contracts import (
    DuplicateEntryError,
    EntryQuery,
    MemoryEntry,
    MemoryUnavailableError,
    ReadOnlyStoreError,
)


def entry(entry_id: str = "a1", *, success: bool = True, kind: str = "recovery_attempt",
          action: str = "retry_grasp") -> MemoryEntry:
    return MemoryEntry(entry_id, kind, action, success, "summary text",
                       tags=("stage:acquire_workpiece",),
                       payload={"order": 3.5, "features": {"x": 0.1}, "nested": [1, 2]},
                       metrics={"duration_s": 2.0})


def test_bundle_round_trip_is_lossless() -> None:
    original = entry()
    assert from_bundle(to_bundle(original)) == original


@pytest.mark.parametrize("backend", ["memory", "jsonl", "sqlite"])
def test_round_trip_and_filters(tmp_path: Path, backend: str) -> None:
    path = None if backend == "memory" else tmp_path / f"store.{backend}"
    memory = ExternalMemoryAdapter.open(backend, path)  # type: ignore[arg-type]
    memory.record(entry("a1"))
    memory.record(entry("a2", success=False, action="regrasp"))
    memory.record(entry("o1", kind="episode_outcome", action="episode_outcome"))
    assert memory.lookup("a2") == entry("a2", success=False, action="regrasp")
    assert memory.lookup("missing") is None
    assert [e.entry_id for e in memory.retrieve(EntryQuery(success=False))] == ["a2"]
    assert [e.entry_id for e in memory.retrieve(
        EntryQuery(kind="recovery_attempt"))] == ["a1", "a2"]
    assert [e.entry_id for e in memory.retrieve(
        EntryQuery(action_type="retry_grasp", limit=1))] == ["a1"]
    with pytest.raises(DuplicateEntryError):
        memory.record(entry("a1"))
    assert memory.health().entries == 3


def test_persists_across_reopen_and_read_only(tmp_path: Path) -> None:
    path = tmp_path / "store.sqlite"
    ExternalMemoryAdapter.open("sqlite", path).record(entry())
    reopened = ExternalMemoryAdapter.open("sqlite", path, read_only=True)
    assert reopened.lookup("a1") == entry()
    assert not reopened.writable
    with pytest.raises(ReadOnlyStoreError):
        reopened.record(entry("a2"))


def test_missing_read_only_store_and_closed_store(tmp_path: Path) -> None:
    with pytest.raises(MemoryUnavailableError):
        ExternalMemoryAdapter.open("sqlite", tmp_path / "absent.sqlite", read_only=True)
    memory = ExternalMemoryAdapter.open("memory")
    memory.close()
    with pytest.raises(MemoryUnavailableError):
        memory.lookup("a1")
    assert not memory.health().ok
