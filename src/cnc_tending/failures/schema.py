"""Schemas for failure triggers (when a scenario activates)."""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import StrEnum

from cnc_tending.tending.cycle import Stage


class TriggerKind(StrEnum):
    STAGE_ENTRY = "stage_entry"  # when a tending stage starts (plus optional delay)
    SIM_TIME = "sim_time"  # at an absolute simulated time
    EVENT = "event"  # when a physical event is first observed (plus delay)


class Event(StrEnum):
    """Physical events detected from simulator state by the scheduler.

    They are computed on the injection side (which may read ground truth);
    the controller never receives them.
    """

    EPISODE_START = "episode_start"
    GRASP_DESCENT = "grasp_descent"  # gripper within 40 mm above the part's top
    PART_LIFTED = "part_lifted"  # part held clear of its support
    TRANSPORTING = "transporting"  # part held and the TCP moving above 0.05 m/s
    INSERT_DESCENT = "insert_descent"  # held part within 60 mm above the fixture
    JAW_CLOSING = "jaw_closing"  # vise jaw moving toward the part
    DOOR_MOVING = "door_moving"
    MACHINING_RUNNING = "machining_running"


@dataclass(frozen=True)
class Trigger:
    kind: TriggerKind
    stage: Stage | None = None
    time_s: float | None = None
    event: Event | None = None
    delay_s: float = 0.0

    def __post_init__(self) -> None:
        if not isinstance(self.kind, TriggerKind):
            raise ValueError("unknown trigger kind")
        if not (math.isfinite(self.delay_s) and 0.0 <= self.delay_s <= 600.0):
            raise ValueError("trigger delay must be within [0, 600] s")
        expected = {TriggerKind.STAGE_ENTRY: "stage", TriggerKind.SIM_TIME: "time_s",
                    TriggerKind.EVENT: "event"}[self.kind]
        given = {name for name in ("stage", "time_s", "event")
                 if getattr(self, name) is not None}
        if given != {expected}:
            raise ValueError(f"{self.kind.value} trigger needs exactly '{expected}'")
        if self.stage is not None and not isinstance(self.stage, Stage):
            raise ValueError("stage must be one of the tending-cycle stages")
        if self.event is not None and not isinstance(self.event, Event):
            raise ValueError("unknown trigger event")
        if self.time_s is not None and not (math.isfinite(self.time_s)
                                            and self.time_s >= 0.0):
            raise ValueError("trigger time must be a finite, non-negative time")

    @classmethod
    def at_stage(cls, stage: Stage | str, delay_s: float = 0.0) -> Trigger:
        return cls(TriggerKind.STAGE_ENTRY, stage=Stage(stage), delay_s=delay_s)

    @classmethod
    def at_time(cls, time_s: float) -> Trigger:
        return cls(TriggerKind.SIM_TIME, time_s=time_s)

    @classmethod
    def on_event(cls, event: Event | str, delay_s: float = 0.0) -> Trigger:
        return cls(TriggerKind.EVENT, event=Event(event), delay_s=delay_s)

    def to_dict(self) -> dict[str, object]:
        return {"kind": self.kind.value,
                "stage": self.stage.value if self.stage else None,
                "time_s": self.time_s,
                "event": self.event.value if self.event else None,
                "delay_s": self.delay_s}

    @classmethod
    def from_dict(cls, raw: dict[str, object]) -> Trigger:
        allowed = {"kind", "stage", "time_s", "event", "delay_s"}
        if not isinstance(raw, dict) or set(raw) - allowed:
            raise ValueError(f"unknown trigger fields {sorted(set(raw) - allowed)}")
        kind = TriggerKind(str(raw["kind"]))
        stage = raw.get("stage")
        event = raw.get("event")
        time_s = raw.get("time_s")
        delay = raw.get("delay_s", 0.0)
        if time_s is not None and not isinstance(time_s, (int, float)):
            raise ValueError("time_s must be a number")
        if not isinstance(delay, (int, float)):
            raise ValueError("delay_s must be a number")
        return cls(kind, Stage(str(stage)) if stage is not None else None,
                   float(time_s) if time_s is not None else None,
                   Event(str(event)) if event is not None else None, float(delay))
