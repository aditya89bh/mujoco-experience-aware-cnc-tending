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
from dataclasses import replace
from typing import Any

from cnc_tending.failures.symptoms import Symptom, SymptomKind
from cnc_tending.manipulation.grasping import StageResult
from cnc_tending.tending.cycle import CycleEpisode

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
