"""Recording and persistence reliability."""

from dataclasses import replace
from pathlib import Path

from test_memory_experience import experience
from test_memory_persistence import finished

from cnc_tending.memory.adapter import ExternalMemoryAdapter
from cnc_tending.memory.configuration import MemoryConfig
from cnc_tending.memory.contracts import MemoryEntry, MemoryUnavailableError
from cnc_tending.memory.outcome import ActionLevel
from cnc_tending.memory.persistence import ExperienceSink, load_valid


class FailingAfter:
    """A store that fails after ``n`` writes (disk full, lost connection)."""

    def __init__(self, inner: ExternalMemoryAdapter, n: int) -> None:
        self.inner, self.n = inner, n
        self.writable = True

    def record(self, entry: MemoryEntry) -> None:
        if self.n <= 0:
            raise MemoryUnavailableError("disk full")
        self.n -= 1
        self.inner.record(entry)

    def __getattr__(self, name: str) -> object:
        return getattr(self.inner, name)


def test_interrupted_write_resumes_without_duplicates(tmp_path: Path) -> None:
    store = ExternalMemoryAdapter.open("sqlite", tmp_path / "m.sqlite")
    recorder = finished(ActionLevel.VERIFIED, ActionLevel.COMPLETED)
    partial = ExperienceSink(FailingAfter(store, 1)).write_episode(recorder)  # type: ignore[arg-type]
    assert partial.written == 1 and len(partial.errors) == 2     # reported, not raised
    resumed = ExperienceSink(store).write_episode(recorder)
    assert (resumed.written, resumed.duplicates) == (2, 1)
    assert store.health().entries == 3


def test_unavailable_storage_never_raises() -> None:
    store = ExternalMemoryAdapter.open("memory")
    store.close()
    report = ExperienceSink(store).write_episode(finished(ActionLevel.VERIFIED))
    assert report.written == 0 and len(report.errors) == 2


def test_corrupted_records_are_skipped_and_reported(tmp_path: Path) -> None:
    store = ExternalMemoryAdapter.open("sqlite", tmp_path / "m.sqlite")
    good = experience().to_entry()
    store.record(good)
    store.record(replace(good, entry_id="exp-broken",
                         payload={**good.payload, "outcome": {"level": "??"}}))
    store.record(replace(good, entry_id="exp-old",
                         payload={**good.payload,
                                  "schema_version": "cnc-experience/0"}))
    experiences, episodes, problems = load_valid(store)
    assert [e.identity.experience_id for e in experiences] == [good.entry_id]
    assert len(problems) == 2 and episodes == []


def test_disabled_recording_and_read_only_evaluation(tmp_path: Path) -> None:
    assert MemoryConfig(backend="sqlite", mode="disabled").open() is None
    path = tmp_path / "e.sqlite"
    ExternalMemoryAdapter.open("sqlite", path).close()
    reader = MemoryConfig(path=path, role="evaluation").open()
    assert reader is not None
    report = ExperienceSink(reader).write_episode(finished(ActionLevel.VERIFIED))
    assert report.written == 0 and all("ReadOnly" in e for e in report.errors)
