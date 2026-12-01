"""Symptom detection from what the controller itself reports.

The input is the controller's own step results (``StageResult`` or the
step dictionaries an episode records): their verdicts, messages and
metrics. Nothing here reads the injection plan or the evaluator's ground
truth, so a detected symptom is evidence available to a future recovery
policy, not a diagnosis.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from typing import Any

from cnc_tending.failures.symptoms import Symptom, SymptomKind
from cnc_tending.manipulation.grasping import StageResult
from cnc_tending.tending.cycle import CycleEpisode, Stage

# Controller failure messages and the symptom each one evidences. A
# message can evidence several symptoms ("tracking error ...; fingers
# pushed the part ...").
PATTERNS: tuple[tuple[re.Pattern[str], SymptomKind], ...] = tuple(
    (re.compile(pattern), kind) for pattern, kind in (
        (r"^planning:|ik failed|no collision-free", SymptomKind.PLANNING_FAILED),
        (r"TCP tracking error|did not settle", SymptomKind.TRACKING_ERROR),
        (r"unexpected contact", SymptomKind.UNEXPECTED_CONTACT),
        (r"pushed the part", SymptomKind.PART_PUSHED),
        (r"not touched by both fingers", SymptomKind.FINGER_CONTACT_MISSING),
        (r"finger width|fingers opened only", SymptomKind.FINGER_SEPARATION_INVALID),
        (r"finger force", SymptomKind.GRASP_FORCE_LOW),
        (r"still touching its support", SymptomKind.LIFT_FAILED),
        (r"slipped", SymptomKind.IN_HAND_SLIP),
        (r"lost two-finger contact|dropped|not held by both fingers"
         r"|grasp not verified", SymptomKind.GRASP_LOST),
        (r"part not on |part not touching the fixture base"
         r"|no part resting on the fixture base|not seated on the fixture base",
         SymptomKind.SUPPORT_MISSING),
        (r"exceeded .* budget", SymptomKind.TIMEOUT),
        # Fixture: seating and clamping checks.
        (r"mm from the seat|mm off the fixture base|clamping moved the part"
         r"|out of seating tolerance|not seated within|not correctly seated",
         SymptomKind.POSE_ERROR),
        (r"part tilted|part yawed", SymptomKind.ORIENTATION_ERROR),
        (r"jaw forces .* below", SymptomKind.CLAMP_FORCE_LOW),
        (r"vise did not reach|vise is ", SymptomKind.VISE_STATE),
        # Machine: refusals, faults and the door.
        (r"^interlock:|machine not ready", SymptomKind.MACHINE_REJECTED),
        (r"machine fault:", SymptomKind.MACHINE_FAULT),
        (r"door did not reach|door obstructed", SymptomKind.DOOR_OBSTRUCTED),
        (r"door position|door is not|door left the closed position",
         SymptomKind.DOOR_POSITION),
    ))


def _step(item: StageResult | Mapping[str, Any]) -> tuple[str, bool, str, float,
                                                          dict[str, float]]:
    if isinstance(item, StageResult):
        return item.stage, item.ok, item.reason, item.end_s, dict(item.metrics)
    metrics = {k: float(v) for k, v in item.items()
               if k not in ("name", "ok", "reason", "start_s", "end_s")
               and isinstance(v, int | float) and math.isfinite(float(v))}
    return (str(item["name"]), bool(item["ok"]), str(item["reason"]),
            float(item["end_s"]), metrics)


def symptoms(steps: Iterable[StageResult | Mapping[str, Any]]) -> list[Symptom]:
    """Symptoms evidenced by a sequence of controller step results."""
    found: list[Symptom] = []
    for item in steps:
        name, ok, reason, time_s, metrics = _step(item)
        if ok:
            continue
        for kind in [kind for pattern, kind in PATTERNS if pattern.search(reason)]:
            found.append(Symptom(kind, max(time_s, 0.0), name, reason, metrics))
    return found


def episode_symptoms(episode: CycleEpisode) -> list[Symptom]:
    """Symptoms from a recorded episode: every failed step, and the failed
    stage's own verdict (entry or completion condition, budget) when no
    step explains it. Sources read ``stage/step``."""
    found: list[Symptom] = []
    for stage in episode.stages:
        from_steps = [replace(s, source=f"{stage.stage}/{s.source}")
                      for s in symptoms(stage.steps)]
        found += from_steps
        if not stage.ok and not from_steps:
            found += symptoms([{"name": stage.stage, "ok": False,
                                "reason": stage.reason, "end_s": stage.end_s}])
    return found


# What the controller-visible observation should show at the end of each
# stage of a successful cycle. Stages not listed carry no expectation.
S = Stage
HELD = frozenset({S.ACQUIRE_WORKPIECE, S.VERIFY_GRASP, S.PREPARE_MACHINE,
                  S.TRANSPORT_TO_MACHINE, S.ALIGN_WITH_FIXTURE, S.REGRASP,
                  S.UNCLAMP, S.EXTRACT})
ON_FIXTURE = frozenset({S.SEAT_WORKPIECE, S.CLAMP, S.WITHDRAW, S.CLOSE_DOOR,
                        S.MACHINING, S.VERIFY_MACHINING, S.OPEN_DOOR})
VISE_CLAMPED = frozenset({S.CLAMP, S.WITHDRAW, S.CLOSE_DOOR, S.MACHINING,
                          S.VERIFY_MACHINING, S.OPEN_DOOR, S.REGRASP})
VISE_OPEN = frozenset({S.INITIALISE, S.PREPARE_MACHINE, S.TRANSPORT_TO_MACHINE,
                       S.ALIGN_WITH_FIXTURE, S.SEAT_WORKPIECE, S.UNCLAMP,
                       S.EXTRACT, S.PLACE_OUTPUT, S.FINAL_VERIFICATION})
DOOR_OPEN = frozenset({S.PREPARE_MACHINE, S.TRANSPORT_TO_MACHINE,
                       S.ALIGN_WITH_FIXTURE, S.SEAT_WORKPIECE, S.CLAMP,
                       S.WITHDRAW, S.OPEN_DOOR, S.REGRASP, S.UNCLAMP, S.EXTRACT})
DOOR_CLOSED = frozenset({S.INITIALISE, S.CLOSE_DOOR, S.MACHINING,
                         S.VERIFY_MACHINING, S.FINAL_VERIFICATION})
DOOR_OPEN_M = 0.47
DOOR_CLOSED_M = 0.003
MAX_RESTING_TILT_RAD = math.radians(5.0)


def _observation_checks(stage: Stage, o: Mapping[str, Any]
                        ) -> list[tuple[SymptomKind, str]]:
    found = []
    if o["machine_state"] == "fault":
        found.append((SymptomKind.MACHINE_FAULT, "machine in fault"))
    if stage in HELD and min(o["finger_forces_n"]) <= 0.0:
        found.append((SymptomKind.GRASP_LOST,
                      f"finger forces {tuple(o['finger_forces_n'])} N"))
    if stage in ON_FIXTURE:
        supports = set(o["part_supports"])
        # Once clamped, the jaws can carry the part by friction and its base
        # contact force drop to zero (as the machine's geometric seating
        # check allows); both jaws holding it is support.
        held_by_jaws = stage in VISE_CLAMPED and {"jaw", "vise_fixed_jaw"} <= supports
        if "fixture_base" not in supports and not held_by_jaws:
            found.append((SymptomKind.SUPPORT_MISSING, "part not on the fixture"))
        if o["part_tilt_rad"] > MAX_RESTING_TILT_RAD:
            found.append((SymptomKind.ORIENTATION_ERROR,
                          f"part tilted {math.degrees(o['part_tilt_rad']):.1f} deg"))
    if (stage in VISE_CLAMPED and o["vise_state"] != "clamped") or (
            stage in VISE_OPEN and o["vise_state"] != "open"):
        found.append((SymptomKind.VISE_STATE, f"vise {o['vise_state']}"))
    door = o["door_position_m"]
    if (stage in DOOR_OPEN and door < DOOR_OPEN_M) or (
            stage in DOOR_CLOSED and door > DOOR_CLOSED_M):
        found.append((SymptomKind.DOOR_POSITION, f"door at {door:.3f} m"))
    return found


def observation_symptoms(episode: CycleEpisode) -> list[Symptom]:
    """Symptoms read only from the controller-visible observation recorded
    at the end of each stage, checked against what a successful stage
    leaves behind. Independent of the controller's own failure messages."""
    found = []
    for record in episode.stages:
        o = record.observation
        for kind, message in _observation_checks(Stage(record.stage), o):
            found.append(Symptom(kind, float(o["time_s"]),  # type: ignore[arg-type]
                                 f"{record.stage}/observation", message))
    return found


@dataclass(frozen=True)
class DetectionResult:
    """Everything an episode's own records evidence, in time order.

    Built from the controller's step and stage reports and from the
    recorded observations; it knows nothing about what was injected.
    Whether a detection was correct, early or a false alarm is decided by
    the evaluator against ground truth, not here.
    """

    symptoms: tuple[Symptom, ...] = ()

    @property
    def detected(self) -> bool:
        return bool(self.symptoms)

    @property
    def first(self) -> Symptom | None:
        return self.symptoms[0] if self.symptoms else None

    @property
    def kinds(self) -> frozenset[SymptomKind]:
        return frozenset(s.kind for s in self.symptoms)

    def to_dict(self) -> dict[str, object]:
        first = self.first
        return {"detected": self.detected,
                "first_time_s": first.time_s if first else None,
                "first_kind": first.kind.value if first else None,
                "first_source": first.source if first else None,
                "kinds": sorted(k.value for k in self.kinds),
                "symptoms": [s.to_dict() for s in self.symptoms]}


def detect(episode: CycleEpisode) -> DetectionResult:
    """Merge report and observation symptoms, earliest first (reports
    before observations at the same time, then in recording order)."""
    merged = episode_symptoms(episode) + observation_symptoms(episode)
    order = sorted(range(len(merged)), key=lambda i: (merged[i].time_s, i))
    return DetectionResult(tuple(merged[i] for i in order))
