"""Ground-truth records of injected failures (evaluator side only).

These records hold what was actually injected, when and with what effect.
They are written by the injector and read by the evaluator; controller
observations never include them.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field

from cnc_tending.failures.taxonomy import FailureId, describe


@dataclass
class InjectionRecord:
    failure_id: FailureId
    severity: str
    parameters: dict[str, float]
    trigger: dict[str, object]
    status: str = "scheduled"
    activation_time_s: float | None = None
    completion_time_s: float | None = None
    cause: str = ""
    consequences: list[str] = field(default_factory=list)
    measurements: dict[str, float] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.failure_id = FailureId(self.failure_id)
        if not self.cause:
            self.cause = describe(self.failure_id).description

    @property
    def activated(self) -> bool:
        return self.activation_time_s is not None

    def activate(self, time_s: float, **measurements: float) -> None:
        if not math.isfinite(time_s) or time_s < 0:
            raise ValueError("activation time must be finite and non-negative")
        self.activation_time_s = time_s
        self.measurements.update(measurements)

    def to_dict(self) -> dict[str, object]:
        record = asdict(self)
        record["failure_id"] = self.failure_id.value
        record["activated"] = self.activated
        return record


@dataclass
class GroundTruthLog:
    """All injections of one episode, plus its evaluated outcome."""

    injections: list[InjectionRecord] = field(default_factory=list)
    episode_outcome: str = ""

    def to_dict(self) -> dict[str, object]:
        return {"injections": [r.to_dict() for r in self.injections],
                "episode_outcome": self.episode_outcome}
