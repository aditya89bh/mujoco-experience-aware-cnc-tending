"""Outcomes of a recovery experience, kept at distinct levels.

Action level (known when the action ends):
    rejected  -> the safety supervisor or a precondition refused it;
    attempted -> it started but did not complete;
    completed -> it finished but its postcondition was not measured true;
    verified  -> it finished and its postcondition was measured;
    and, separately, whether the task resumed from a checkpoint.

Episode level (known only when the episode ends, recorded later as a
separate linked entry): manufacturing completed, safe escalation, or
unsafe termination. An attempted or completed action is never counted as
a success; only a verified one is a local recovery success, and only
manufacturing completion is a task success.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from cnc_tending.memory.snapshot import sanitise
from cnc_tending.recovery.results import ActionResult


class ActionLevel(StrEnum):
    REJECTED = "rejected"
    ATTEMPTED = "attempted"
    COMPLETED = "completed"
    VERIFIED = "verified"


class EpisodeLevel(StrEnum):
    MANUFACTURING_COMPLETED = "manufacturing_completed"
    SAFE_ESCALATION = "safe_escalation"
    UNSAFE_TERMINATION = "unsafe_termination"


@dataclass(frozen=True)
class ActionOutcome:
    level: ActionLevel
    resumed: bool                     # verified and the task continued
    resume_stage: str
    reason: str
    duration_s: float
    rejection_reasons: tuple[str, ...] = ()
    escalation: str = ""              # category, when the action was escalation

    def __post_init__(self) -> None:
        if self.resumed and self.level is not ActionLevel.VERIFIED:
            raise ValueError("only a verified action can resume the task")
        if self.duration_s < 0:
            raise ValueError("duration must be non-negative")
        if self.level is ActionLevel.REJECTED and not self.rejection_reasons:
            raise ValueError("a rejected action needs its rejection reasons")

    @property
    def verified(self) -> bool:
        return self.level is ActionLevel.VERIFIED

    def to_dict(self) -> dict[str, Any]:
        return {"level": self.level.value, "resumed": self.resumed,
                "resume_stage": self.resume_stage, "reason": self.reason,
                "duration_s": self.duration_s,
                "rejection_reasons": list(self.rejection_reasons),
                "escalation": self.escalation}

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> ActionOutcome:
        return cls(ActionLevel(raw["level"]), bool(raw["resumed"]),
                   str(raw["resume_stage"]), str(raw["reason"]),
                   float(raw["duration_s"]), tuple(raw["rejection_reasons"]),
                   str(raw["escalation"]))


def from_result(result: ActionResult, escalation: str = "") -> ActionOutcome:
    level = ActionLevel(result.status.value)
    return ActionOutcome(
        level, result.verified and bool(result.resume_stage), result.resume_stage,
        sanitise(result.reason), round(result.duration_s, 6),
        tuple(sanitise(p) for p in result.preconditions)
        or ((sanitise(result.reason),) if level is ActionLevel.REJECTED else ()),
        escalation)


def rejected(reasons: tuple[str, ...]) -> ActionOutcome:
    """A proposal the supervisor refused before anything moved."""
    return ActionOutcome(ActionLevel.REJECTED, False, "", "refused", 0.0,
                         tuple(sanitise(r) for r in reasons) or ("refused",))


@dataclass(frozen=True)
class EpisodeOutcome:
    episode_id: str
    level: EpisodeLevel
    terminal_category: str            # completed / safe_stop / unsafe_stop
    recovery_attempts: int
    cycle_time_s: float
    escalation: str = ""

    def __post_init__(self) -> None:
        expected = {"completed": EpisodeLevel.MANUFACTURING_COMPLETED,
                    "safe_stop": EpisodeLevel.SAFE_ESCALATION,
                    "unsafe_stop": EpisodeLevel.UNSAFE_TERMINATION}
        if expected.get(self.terminal_category) is not self.level:
            raise ValueError("episode level does not match the terminal category")
        if self.recovery_attempts < 0 or self.cycle_time_s < 0:
            raise ValueError("counts and times must be non-negative")

    @classmethod
    def from_terminal(cls, episode_id: str, category: str, recovery_attempts: int,
                      cycle_time_s: float, escalation: str = "") -> EpisodeOutcome:
        level = {"completed": EpisodeLevel.MANUFACTURING_COMPLETED,
                 "safe_stop": EpisodeLevel.SAFE_ESCALATION}.get(
            category, EpisodeLevel.UNSAFE_TERMINATION)
        return cls(episode_id, level, category, recovery_attempts,
                   round(cycle_time_s, 6), escalation)

    def to_dict(self) -> dict[str, Any]:
        return {"episode_id": self.episode_id, "level": self.level.value,
                "terminal_category": self.terminal_category,
                "recovery_attempts": self.recovery_attempts,
                "cycle_time_s": self.cycle_time_s, "escalation": self.escalation}

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> EpisodeOutcome:
        return cls(str(raw["episode_id"]), EpisodeLevel(raw["level"]),
                   str(raw["terminal_category"]), int(raw["recovery_attempts"]),
                   float(raw["cycle_time_s"]), str(raw["escalation"]))
