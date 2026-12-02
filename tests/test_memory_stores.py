"""Store isolation between experiment partitions."""

from dataclasses import replace
from pathlib import Path

import pytest
from test_memory_experience import experience

from cnc_tending.memory.adapter import ExternalMemoryAdapter
from cnc_tending.memory.stores import (
    ContaminationError,
    IsolatedStore,
    role_path,
    snapshot_store,
    store_fingerprint,
)


def entry(partition: str):  # type: ignore[no-untyped-def]
    return replace(experience(), provenance={"partition": partition}).to_entry()


def test_partitions_cannot_cross(tmp_path: Path) -> None:
    store = IsolatedStore(ExternalMemoryAdapter.open(
        "sqlite", role_path(tmp_path, "population", "p1")), "population")
    store.record(entry("population"))
    for other in ("evaluation", "validation", "development"):
        with pytest.raises(ContaminationError):
            store.record(entry(other))
    with pytest.raises(ContaminationError):
        store.record(replace(experience(), provenance={}).to_entry())


def test_evaluation_is_read_only_snapshot(tmp_path: Path) -> None:
    source = ExternalMemoryAdapter.open("sqlite",
                                        role_path(tmp_path, "population", "p"))
    source.record(entry("population"))
    frozen = role_path(tmp_path, "evaluation", "p-frozen")
    fingerprint = snapshot_store(source, frozen)
    with pytest.raises(ValueError):
        IsolatedStore(ExternalMemoryAdapter.open("sqlite", frozen), "evaluation")
    evaluation = IsolatedStore(
        ExternalMemoryAdapter.open("sqlite", frozen, read_only=True), "evaluation")
    assert store_fingerprint(evaluation) == fingerprint == store_fingerprint(source)
    with pytest.raises(FileExistsError):
        snapshot_store(source, frozen)


def test_fingerprint_ignores_backend(tmp_path: Path) -> None:
    a = ExternalMemoryAdapter.open("memory")
    b = ExternalMemoryAdapter.open("jsonl", tmp_path / "b.jsonl")
    for store in (a, b):
        store.record(entry("population"))
    assert store_fingerprint(a) == store_fingerprint(b)
    assert role_path(tmp_path, "population", "x") != role_path(
        tmp_path, "evaluation", "x")
