"""Strategy experience: what was chosen, what was executed, what followed.

One ``StrategyExperience`` per choice point per episode records:

- the controller-visible **context** at the decision (``StrategyCell.context``);
- the **option** chosen, with its exact parameters, the options offered,
  valid and rejected, and the selector that chose;
- the **implementation versions** of the cell, options, parameters and
  validation that executed it (so evidence about one implementation is
  never silently applied to another; the Phase 6B lesson);
- the **execution** actually measured (grip: in-hand offset and finger
  force; carry: limits in force, the largest in-hand slip and the time
  until the part was above the seat; insertion: seating errors and
  attempts);
- the **local outcome** of the step it governed and the **episode outcome**.

Local outcomes (each judged on its own segment of the cycle):

- grip: the part was acquired and the grasp verified at the first attempt;
- carry: the part reached the seat approach with no slip or grasp-loss
  failure, no recovery on the way and no drop;
- insertion: seating and clamping succeeded at the first attempt with no
  unintended contact during loading.

Records are stored through the existing memory adapter as entries of kind
``strategy_choice``; they never contain the configured mass, friction or
centre of mass, nor anything from the failure injector.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from typing import Any

from cnc_tending.memory.contracts import MemoryEntry
from cnc_tending.memory.v3.provenance import STORE_PARTITION, partition_of_seed
from cnc_tending.strategy.parameters import ActionOption

EXPERIENCE_VERSION = "strategy-experience/1"
KIND = "strategy_choice"
CARRY_STAGES = ("acquire_workpiece", "verify_grasp", "prepare_machine",
                "transport_to_machine", "align_with_fixture")
LOADING_STAGES = ("seat_workpiece", "clamp")


@dataclass(frozen=True)
class StrategyExperience:
    experience_id: str
    episode_id: str
    configuration: str             # independent evidence unit
    seed: int
    partition: str
    choice: str
    option: ActionOption
    selector: str
    context: dict[str, Any]
    offered: tuple[str, ...]
    valid: tuple[str, ...]
    versions: dict[str, str]
    execution: dict[str, float]
    local_success: bool
    local_reason: str
    episode_success: bool
    episode_category: str
    cycle_time_s: float
    dropped: bool
    recorded_version: str = EXPERIENCE_VERSION
    tags: tuple[str, ...] = field(default=())

    def to_entry(self) -> MemoryEntry:
        payload = asdict(self)
        payload["option"] = self.option.to_dict()
        metrics = {k: v for k, v in self.execution.items() if math.isfinite(v)}
        metrics["cycle_time_s"] = self.cycle_time_s
        return MemoryEntry(
            self.experience_id, KIND, self.choice, self.local_success,
            f"{self.choice}={self.option.name} on {self.context.get('shape')}: "
            f"{'ok' if self.local_success else self.local_reason}",
            tags=(f"partition:{STORE_PARTITION[self.partition]}",
                  f"partition_6c:{self.partition}", f"choice:{self.choice}",
                  f"option:{self.option.name}", f"shape:{self.context.get('shape')}",
                  f"versions:{_version_key(self.versions)}", *self.tags),
            payload=payload, metrics=metrics)

    @classmethod
    def from_entry(cls, entry: MemoryEntry) -> StrategyExperience:
        if entry.kind != KIND:
            raise ValueError(f"not a strategy experience: {entry.kind}")
        data = dict(entry.payload)
        data["option"] = ActionOption.from_dict(dict(data["option"]))
        data["offered"] = tuple(data["offered"])
        data["valid"] = tuple(data["valid"])
        data["tags"] = tuple(data.get("tags", ()))
        return cls(**data)


def _version_key(versions: dict[str, str]) -> str:
    return ",".join(f"{k}={v}" for k, v in sorted(versions.items()))


def _stages(episode: Any) -> list[Any]:
    return list(episode.stages)


def _first_attempt_ok(episode: Any, names: tuple[str, ...]) -> tuple[bool, str]:
    """True if each named stage succeeded the first time it ran."""
    seen: set[str] = set()
    for stage in _stages(episode):
        if stage.stage not in names or stage.stage in seen:
            continue
        seen.add(stage.stage)
        if not stage.ok:
            return False, f"{stage.stage}: {stage.reason}"
    missing = [n for n in names if n not in seen]
    if missing:
        return False, f"{missing[0]} never reached"
    return True, "ok"


def _steps(episode: Any, names: tuple[str, ...]) -> list[dict[str, Any]]:
    return [step for stage in _stages(episode) if stage.stage in names
            for step in stage.steps]


def execution_of(choice: str, episode: Any,
                 decision: dict[str, Any]) -> dict[str, float]:
    nan = float("nan")
    if choice == "grip":
        context = decision.get("executed_context", {})
        return {"in_hand_x_m": float(context.get("in_hand_x_m", nan)),
                "in_hand_y_m": float(context.get("in_hand_y_m", nan)),
                "finger_force_n": float(context.get("finger_force_n", nan)),
                "lift_slip_m": float(context.get("lift_slip_m", nan))}
    if choice == "carry":
        steps = [s for s in _steps(episode, CARRY_STAGES)
                 if s["name"] in ("to_door", "enter_machine")]
        slip = max((float(s.get("slip_m", 0.0)) for s in steps), default=nan)
        duration = sum(float(s["end_s"]) - float(s["start_s"]) for s in steps)
        tracking = max((float(s.get("max_tracking_error_m", 0.0)) for s in steps),
                       default=nan)
        stability = {k: float(v) for k, v in decision.get("stability", {}).items()}
        return {"max_slip_m": slip, "carry_s": duration if steps else nan,
                "max_tracking_error_m": tracking, **stability}
    steps = _steps(episode, LOADING_STAGES)
    seating = [s for s in steps if s["name"] == "verify_seating"]
    attempts = sum(1 for stage in _stages(episode) if stage.stage == "seat_workpiece")
    return {"seating_error_m": float(seating[-1].get("position_error_m", nan))
            if seating else nan,
            "seat_attempts": float(attempts)}


def local_outcome(choice: str, episode: Any) -> tuple[bool, str]:
    if choice == "grip":
        return _first_attempt_ok(episode, ("acquire_workpiece", "verify_grasp"))
    if choice == "carry":
        ok, reason = _first_attempt_ok(episode, CARRY_STAGES)
        if ok and episode.dropped:
            return False, "dropped part"
        return ok, reason
    ok, reason = _first_attempt_ok(episode, LOADING_STAGES)
    loading = [c for c in episode.unintended_contacts]
    if ok and loading:
        return False, f"unintended contact: {loading[0]}"
    return ok, reason


def category(episode: Any, terminal: dict[str, Any] | None = None) -> str:
    if terminal and terminal.get("category"):
        return str(terminal["category"])
    if episode.success:
        return "completed"
    return "unsafe_stop" if episode.dropped else "stopped"


def experiences(episode: Any, decisions: list[dict[str, Any]], episode_id: str,
                configuration: str, seed: int,
                terminal: dict[str, Any] | None = None) -> list[StrategyExperience]:
    """One experience per choice made in ``episode``."""
    partition = partition_of_seed(seed)
    out = []
    for decision in decisions:
        choice = decision["choice"]
        ok, reason = local_outcome(choice, episode)
        out.append(StrategyExperience(
            f"{episode_id}:{choice}", episode_id, configuration, seed, partition,
            choice, ActionOption.from_dict(decision["chosen"]), decision["selector"],
            dict(decision["context"]), tuple(decision["offered"]),
            tuple(decision["valid"]), dict(decision["versions"]),
            execution_of(choice, episode, decision), ok, reason,
            bool(episode.success), category(episode, terminal),
            float(episode.cycle_time_s), bool(episode.dropped)))
    return out
