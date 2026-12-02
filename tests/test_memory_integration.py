"""Memory integration: configuration -> adapter -> external store -> back."""

import sqlite3
from pathlib import Path

import pytest

from cnc_tending.memory.configuration import MemoryConfig
from cnc_tending.memory.contracts import EntryQuery, MemoryEntry, MemoryUnavailableError
from cnc_tending.recovery.controller import controller


def entry(i: int, success: bool = True) -> MemoryEntry:
    return MemoryEntry(f"e{i}", "recovery_attempt", "replan", success, f"attempt {i}",
                       payload={"order": float(i), "features": {"tilt": 0.01 * i}})


def test_population_then_read_only_evaluation(tmp_path: Path) -> None:
    path = tmp_path / "population.sqlite"
    writer = MemoryConfig(path=path, mode="writable", role="population").open()
    assert writer is not None
    for i in range(5):
        writer.record(entry(i, success=i % 2 == 0))
    writer.close()
    reader = MemoryConfig(path=path, mode="read_only", role="evaluation").open()
    assert reader is not None and not reader.writable
    assert [e.entry_id for e in reader.retrieve(EntryQuery(success=False))] == [
        "e1", "e3"]
    assert reader.health().entries == 5


def test_external_store_is_a_real_sqlite_database(tmp_path: Path) -> None:
    path = tmp_path / "m.sqlite"
    store = MemoryConfig(path=path, mode="writable").open()
    assert store is not None
    store.record(entry(1))
    store.close()
    with sqlite3.connect(path) as connection:   # clean shutdown: no lock held
        assert connection.execute("SELECT COUNT(*) FROM experiences").fetchone() == (1,)


def test_corrupt_jsonl_store_is_reported_not_crashed(tmp_path: Path) -> None:
    path = tmp_path / "m.jsonl"
    path.write_text("{not json}\n")
    with pytest.raises(MemoryUnavailableError):
        MemoryConfig(backend="jsonl", path=path, mode="read_only").open()


def test_disabled_memory_opens_nothing() -> None:
    assert MemoryConfig(backend="sqlite", mode="disabled").open() is None


def test_existing_controllers_are_unaffected() -> None:
    assert controller("fixed") is None
    reactive = controller("reactive")
    assert reactive is not None and reactive.coordinator.policy.name == "reactive"
