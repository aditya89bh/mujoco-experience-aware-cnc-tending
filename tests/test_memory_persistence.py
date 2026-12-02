"""Persisting recorded experiences."""

from pathlib import Path

from test_memory_experience import experience

from cnc_tending.memory.adapter import ExternalMemoryAdapter
from cnc_tending.memory.contracts import EntryQuery
from cnc_tending.memory.experience import link
from cnc_tending.memory.outcome import ActionLevel
from cnc_tending.memory.persistence import ExperienceSink
from cnc_tending.memory.recording import EpisodeRecorder


def finished(*levels: ActionLevel) -> EpisodeRecorder:
    recorder = EpisodeRecorder("ep-test", "reactive-v1", "cfg")
    for i, level in enumerate(levels):
        base = experience(level)
        from dataclasses import replace

        from cnc_tending.memory.identity import ExperienceIdentity
        recorder.experiences.append(replace(base, identity=ExperienceIdentity.create(
            "ep-test", i, "reactive-v1", "cfg", 12.0 + i)))
    recorder.finish("completed", 130.0)
    return recorder


def test_successful_experiences_persist_across_restart(tmp_path: Path) -> None:
    path = tmp_path / "m.sqlite"
    sink = ExperienceSink(ExternalMemoryAdapter.open("sqlite", path))
    report = sink.write_episode(finished(ActionLevel.VERIFIED))
    assert (report.written, report.errors) == (2, [])
    reopened = ExternalMemoryAdapter.open("sqlite", path, read_only=True)
    view = link(reopened.retrieve(EntryQuery()))["ep-test"]
    assert [e.outcome.level for e in view.attempts] == [ActionLevel.VERIFIED]
    assert view.outcome is not None and view.outcome.level.value == (
        "manufacturing_completed")              # task success, kept apart


def test_rewriting_an_episode_is_a_no_op(tmp_path: Path) -> None:
    port = ExternalMemoryAdapter.open("sqlite", tmp_path / "m.sqlite")
    sink = ExperienceSink(port)
    sink.write_episode(finished(ActionLevel.VERIFIED))
    again = sink.write_episode(finished(ActionLevel.VERIFIED))
    assert (again.written, again.duplicates) == (0, 2)
    assert port.health().entries == 2
