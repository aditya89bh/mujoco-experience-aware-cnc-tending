"""Writing recorded experiences to persistent memory.

``ExperienceSink`` stores an episode's experiences and its linked episode
outcome through the memory port. Storage problems are collected, never
raised: by the time anything is written the robot has already acted, and
a failing store must not turn into a robot action or an aborted episode.
Re-writing an episode that is already stored is a no-op (identifiers are
deterministic, so the store reports duplicates).
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

from cnc_tending.memory.contracts import (
    DuplicateEntryError,
    EntryQuery,
    MemoryEntry,
    MemoryPort,
    MemoryStoreError,
)
from cnc_tending.memory.experience import (
    ATTEMPT,
    EPISODE,
    EpisodeRecord,
    RecoveryExperience,
    SchemaError,
)
from cnc_tending.memory.outcome import ActionLevel
from cnc_tending.memory.recording import EpisodeRecorder

SUCCESS_LEVELS = frozenset({ActionLevel.VERIFIED})
# Failed, refused and unverified attempts are evidence too: they are kept
# by default, so nothing unsuccessful is dropped silently.
ALL_LEVELS = frozenset(ActionLevel)
EXECUTED_LEVELS = ALL_LEVELS - {ActionLevel.REJECTED}


@dataclass
class WriteReport:
    written: int = 0
    duplicates: int = 0
    skipped: int = 0
    errors: list[str] = field(default_factory=list)


@dataclass
class ExperienceSink:
    port: MemoryPort
    levels: frozenset[ActionLevel] = ALL_LEVELS

    def _put(self, entries: Iterable[MemoryEntry], report: WriteReport) -> None:
        for entry in entries:
            try:
                self.port.record(entry)
                report.written += 1
            except DuplicateEntryError:
                report.duplicates += 1
            except (MemoryStoreError, OSError, ValueError) as exc:
                report.errors.append(
                    f"{entry.entry_id}: {type(exc).__name__}: {exc}")

    def write(self, experiences: Iterable[RecoveryExperience],
              episode: EpisodeRecord | None) -> WriteReport:
        report = WriteReport()
        kept = []
        for experience in experiences:
            if experience.outcome.level in self.levels:
                kept.append(experience)
            else:
                report.skipped += 1
        entries = [e.to_entry() for e in kept]
        if episode is not None:
            entries.append(episode.to_entry())
        self._put(entries, report)
        return report

    def write_entries(self, entries: Iterable[MemoryEntry]) -> WriteReport:
        """Store already-serialised entries (e.g. from a worker process)."""
        report = WriteReport()
        self._put(entries, report)
        return report

    def write_episode(self, recorder: EpisodeRecorder) -> WriteReport:
        """Store a finished episode: its experiences, then its outcome."""
        report = self.write(recorder.experiences, recorder.episode)
        report.errors.extend(f"recording: {e}" for e in recorder.errors)
        return report


def load_valid(port: MemoryPort) -> tuple[list[RecoveryExperience],
                                          list[EpisodeRecord], list[str]]:
    """Every readable experience and episode record; corrupted or
    incompatible entries are reported and skipped, never used."""
    experiences: list[RecoveryExperience] = []
    episodes: list[EpisodeRecord] = []
    problems: list[str] = []
    for entry in port.retrieve(EntryQuery()):
        try:
            if entry.kind == ATTEMPT:
                experiences.append(RecoveryExperience.from_entry(entry))
            elif entry.kind == EPISODE:
                episodes.append(EpisodeRecord.from_entry(entry))
            else:
                problems.append(f"{entry.entry_id}: unknown kind {entry.kind!r}")
        except (SchemaError, KeyError, TypeError, ValueError) as exc:
            problems.append(f"{entry.entry_id}: {exc}")
    return experiences, episodes, problems
