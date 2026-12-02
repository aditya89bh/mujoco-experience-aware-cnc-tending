"""Complete recovery experiences and their stored form.

A ``RecoveryExperience`` joins identity, the snapshot before the action,
the action, its action-level outcome and, when the action ran, the
snapshot after it and the measured change. An ``EpisodeRecord`` holds
the episode-level outcome and links to the episode's experiences by the
episode identifier. Both convert to and from ``MemoryEntry`` for the
memory port, and are validated on the way back: unknown schema versions,
missing fields and invalid values are rejected with ``SchemaError``.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from cnc_tending.memory.action import ActionRepresentation
from cnc_tending.memory.contracts import MemoryEntry
from cnc_tending.memory.identity import SCHEMA_VERSION, ExperienceIdentity, outcome_key
from cnc_tending.memory.outcome import ActionOutcome, EpisodeOutcome
from cnc_tending.memory.snapshot import ObservationSnapshot, StateChange, compare

ATTEMPT = "recovery_attempt"
EPISODE = "episode_outcome"
COMPATIBLE_SCHEMAS = frozenset({SCHEMA_VERSION})


class SchemaError(ValueError):
    """A stored record does not match the experience schema."""


@dataclass(frozen=True)
class RecoveryExperience:
    identity: ExperienceIdentity
    before: ObservationSnapshot
    action: ActionRepresentation
    outcome: ActionOutcome
    after: ObservationSnapshot | None = None
    provenance: Mapping[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if (self.after is None) != (self.outcome.level.value == "rejected"):
            raise SchemaError("an executed action needs an after-snapshot; a "
                              "rejected one has none")

    @property
    def change(self) -> StateChange | None:
        return None if self.after is None else compare(self.before, self.after)

    def to_entry(self) -> MemoryEntry:
        payload: dict[str, Any] = {
            "schema_version": self.identity.schema_version,
            "order": self.identity.sim_time_s,
            "identity": self.identity.to_dict(),
            "before": self.before.to_dict(),
            "action": self.action.to_dict(),
            "outcome": self.outcome.to_dict(),
            "after": None if self.after is None else self.after.to_dict(),
            "provenance": dict(self.provenance),
        }
        tags = (f"stage:{self.before.stage}", f"level:{self.outcome.level.value}",
                f"episode:{self.identity.episode_id}",
                *sorted(f"{k}:{v}" for k, v in self.provenance.items()))
        metrics = {"duration_s": self.outcome.duration_s}
        return MemoryEntry(self.identity.experience_id, ATTEMPT, self.action.action,
                           self.outcome.verified,
                           f"{self.action.variant} -> {self.outcome.level.value}: "
                           f"{self.outcome.reason}"[:500],
                           tuple(dict.fromkeys(tags)), payload, metrics)

    @classmethod
    def from_entry(cls, entry: MemoryEntry) -> RecoveryExperience:
        if entry.kind != ATTEMPT:
            raise SchemaError(f"not a recovery attempt: {entry.kind}")
        raw = _checked(entry.payload, ("identity", "before", "action", "outcome",
                                       "after", "provenance"))
        try:
            experience = cls(
                ExperienceIdentity.from_dict(raw["identity"]),
                ObservationSnapshot.from_dict(raw["before"]),
                ActionRepresentation.from_dict(raw["action"]),
                ActionOutcome.from_dict(raw["outcome"]),
                None if raw["after"] is None else ObservationSnapshot.from_dict(
                    raw["after"]),
                {str(k): str(v) for k, v in raw["provenance"].items()})
        except (KeyError, TypeError, ValueError) as exc:
            raise SchemaError(f"invalid experience {entry.entry_id}: {exc}") from exc
        if experience.identity.experience_id != entry.entry_id:
            raise SchemaError("entry identifier does not match the experience")
        return experience


@dataclass(frozen=True)
class EpisodeRecord:
    outcome: EpisodeOutcome
    provenance: Mapping[str, str] = field(default_factory=dict)

    def to_entry(self) -> MemoryEntry:
        payload = {"schema_version": SCHEMA_VERSION, "outcome": self.outcome.to_dict(),
                   "provenance": dict(self.provenance)}
        tags = (f"episode:{self.outcome.episode_id}",
                f"level:{self.outcome.level.value}",
                *sorted(f"{k}:{v}" for k, v in self.provenance.items()))
        return MemoryEntry(outcome_key(self.outcome.episode_id), EPISODE, EPISODE,
                           self.outcome.level.value == "manufacturing_completed",
                           f"episode {self.outcome.terminal_category}",
                           tuple(dict.fromkeys(tags)), payload,
                           {"cycle_time_s": self.outcome.cycle_time_s})

    @classmethod
    def from_entry(cls, entry: MemoryEntry) -> EpisodeRecord:
        if entry.kind != EPISODE:
            raise SchemaError(f"not an episode outcome: {entry.kind}")
        raw = _checked(entry.payload, ("outcome", "provenance"))
        try:
            return cls(EpisodeOutcome.from_dict(raw["outcome"]),
                       {str(k): str(v) for k, v in raw["provenance"].items()})
        except (KeyError, TypeError, ValueError) as exc:
            raise SchemaError(
                f"invalid episode record {entry.entry_id}: {exc}") from exc


def _checked(payload: Mapping[str, Any],
             required: tuple[str, ...]) -> Mapping[str, Any]:
    version = payload.get("schema_version")
    if version not in COMPATIBLE_SCHEMAS:
        raise SchemaError(f"incompatible schema version {version!r}")
    missing = [name for name in required if name not in payload]
    if missing:
        raise SchemaError(f"missing fields {missing}")
    return payload


@dataclass(frozen=True)
class EpisodeView:
    """An episode's recorded attempts joined with its later outcome."""

    episode_id: str
    attempts: tuple[RecoveryExperience, ...]
    outcome: EpisodeOutcome | None


def link(entries: list[MemoryEntry]) -> dict[str, EpisodeView]:
    attempts: dict[str, list[RecoveryExperience]] = {}
    outcomes: dict[str, EpisodeOutcome] = {}
    for entry in entries:
        if entry.kind == ATTEMPT:
            experience = RecoveryExperience.from_entry(entry)
            attempts.setdefault(experience.identity.episode_id, []).append(experience)
        elif entry.kind == EPISODE:
            outcome = EpisodeRecord.from_entry(entry).outcome
            outcomes[outcome.episode_id] = outcome
    return {episode: EpisodeView(
        episode, tuple(sorted(attempts.get(episode, []),
                              key=lambda e: e.identity.attempt_index)),
        outcomes.get(episode)) for episode in sorted(set(attempts) | set(outcomes))}
