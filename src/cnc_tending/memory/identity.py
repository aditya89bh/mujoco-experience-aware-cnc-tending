"""Experience identity and versioning.

Identifiers are derived, not random: the same attempt in the same
episode always gets the same identifier, so a re-run or a resumed
population run cannot store an experience twice (the append-only store
rejects the duplicate). Episode identifiers are opaque hashes so that
no scenario or seed label reaches a policy through an identifier.
Timestamps are simulated time, which keeps stores reproducible.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

SCHEMA_VERSION = "cnc-experience/1"


def _digest(*parts: str, length: int = 24) -> str:
    return hashlib.sha256("\x1f".join(parts).encode()).hexdigest()[:length]


def fingerprint(data: Mapping[str, Any]) -> str:
    """Stable fingerprint of a JSON-ready configuration."""
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode()).hexdigest()[:16]


def episode_id(run: str, key: str) -> str:
    """Opaque episode identifier from a run label and the runner's episode
    key (which may name the scenario: it is hashed, never stored)."""
    if not run.strip() or not key.strip():
        raise ValueError("run and key must be non-empty")
    return "ep-" + _digest(run, key, length=20)


@dataclass(frozen=True)
class ExperienceIdentity:
    experience_id: str
    episode_id: str
    attempt_index: int            # order of the recovery attempt in its episode
    schema_version: str
    controller_version: str       # the policy that chose the action
    config_fingerprint: str       # memory and recovery configuration in force
    sim_time_s: float             # simulated time the attempt started

    def __post_init__(self) -> None:
        if self.attempt_index < 0:
            raise ValueError("attempt_index must be non-negative")
        if self.sim_time_s < 0:
            raise ValueError("sim_time_s must be non-negative")
        for name in ("experience_id", "episode_id", "schema_version",
                     "controller_version", "config_fingerprint"):
            if not getattr(self, name).strip():
                raise ValueError(f"{name} must be non-empty")
        if self.experience_id != experience_key(self.episode_id, self.attempt_index):
            raise ValueError("experience_id does not match episode and attempt")

    @classmethod
    def create(cls, episode: str, attempt_index: int, controller_version: str,
               config_fingerprint: str, sim_time_s: float) -> ExperienceIdentity:
        return cls(experience_key(episode, attempt_index), episode, attempt_index,
                   SCHEMA_VERSION, controller_version, config_fingerprint,
                   round(sim_time_s, 6))

    def to_dict(self) -> dict[str, Any]:
        return {"experience_id": self.experience_id, "episode_id": self.episode_id,
                "attempt_index": self.attempt_index,
                "schema_version": self.schema_version,
                "controller_version": self.controller_version,
                "config_fingerprint": self.config_fingerprint,
                "sim_time_s": self.sim_time_s}

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> ExperienceIdentity:
        return cls(str(raw["experience_id"]), str(raw["episode_id"]),
                   int(raw["attempt_index"]), str(raw["schema_version"]),
                   str(raw["controller_version"]), str(raw["config_fingerprint"]),
                   float(raw["sim_time_s"]))


def experience_key(episode: str, attempt_index: int) -> str:
    return "exp-" + _digest(SCHEMA_VERSION, episode, str(attempt_index))


def outcome_key(episode: str) -> str:
    return "out-" + _digest(SCHEMA_VERSION, episode, "episode_outcome")
