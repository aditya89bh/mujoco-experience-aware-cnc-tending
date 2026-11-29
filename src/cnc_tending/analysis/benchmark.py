"""Reproducible CNC tending benchmark over an explicit evaluation matrix.

A matrix file (JSON) lists workpieces, fixture offsets, seeds and repeats.
Every combination is one complete tending cycle, run in parallel worker
processes. Every episode is recorded, including failures. The summary
reports cycle and stage success rates, failure categories, error and
timing statistics, and determinism across repeats.
"""

from __future__ import annotations

import json
import statistics
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass, replace
from itertools import product
from pathlib import Path
from typing import Any

import mujoco

from cnc_tending.environment.builder import build_model
from cnc_tending.environment.io import load_config
from cnc_tending.environment.reset import reset
from cnc_tending.tending.cycle import SPECS, CycleEpisode, new_cell, run_cycle

FAILURE_CATEGORY = {
    "initialise": "readiness", "acquire_workpiece": "grasp", "verify_grasp": "grasp",
    "prepare_machine": "machine", "transport_to_machine": "transport",
    "align_with_fixture": "seating", "seat_workpiece": "seating", "clamp": "clamping",
    "withdraw": "withdrawal", "close_door": "machine", "machining": "machine",
    "verify_machining": "machine", "open_door": "machine", "regrasp": "unloading",
    "unclamp": "unloading", "extract": "unloading", "place_output": "placement",
    "final_verification": "placement", "evaluation": "evaluation",
}


@dataclass(frozen=True)
class EpisodeSpec:
    part: str
    seed: int
    fixture_offset_m: tuple[float, float]
    repeat: int
    machining_s: float
    experiments: str


def load_matrix(path: Path) -> tuple[dict[str, Any], list[EpisodeSpec]]:
    matrix = json.loads(path.read_text())
    specs = [EpisodeSpec(part, seed, (float(offset[0]), float(offset[1])), repeat,
                         float(matrix.get("machining_s", 5.0)),
                         str(matrix.get("experiments", "experiments")))
             for part, offset, seed, repeat in product(
                 matrix["parts"], matrix["fixture_offsets_m"], matrix["seeds"],
                 range(int(matrix.get("repeats", 1))))]
    return matrix, specs


def run_episode(spec: EpisodeSpec) -> CycleEpisode:
    config = load_config(Path(spec.experiments) / f"{spec.part}.json")
    config = replace(config, seed=spec.seed,
                     fixture=replace(config.fixture, offset_m=spec.fixture_offset_m))
    model = build_model(config)
    data = mujoco.MjData(model)
    reset(model, data)
    return run_cycle(new_cell(model, data, spec.machining_s), spec.part, spec.seed)


def run_matrix(specs: list[EpisodeSpec], workers: int = 1) -> list[CycleEpisode]:
    if workers <= 1:
        return [run_episode(spec) for spec in specs]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(run_episode, specs))


def _stats(values: list[float]) -> dict[str, float]:
    finite = [v for v in values if v == v]
    if not finite:
        return {}
    return {"mean": statistics.fmean(finite), "min": min(finite), "max": max(finite),
            "stdev": statistics.pstdev(finite)}


def summarise(specs: list[EpisodeSpec], episodes: list[CycleEpisode]) -> dict[str, Any]:
    pairs = list(zip(specs, episodes, strict=True))
    stage_success = {}
    for stage_spec in SPECS:
        name = stage_spec.stage.value
        reached = [e for e in episodes if any(s.stage == name for s in e.stages)]
        ok = sum(any(s.stage == name and s.ok for s in e.stages) for e in reached)
        stage_success[name] = {"reached": len(reached), "succeeded": ok}
    groups: dict[str, list[CycleEpisode]] = {}
    for spec, episode in pairs:
        groups.setdefault(f"{spec.part} @ {spec.fixture_offset_m}", []).append(episode)
    # Determinism: repeats of the same (part, offset, seed) must match exactly.
    repeats: dict[tuple[str, tuple[float, float], int], list[CycleEpisode]] = {}
    for spec, episode in pairs:
        repeats.setdefault((spec.part, spec.fixture_offset_m, spec.seed), []).append(
            episode)
    mismatched = [f"{key}" for key, runs in repeats.items() if len(runs) > 1 and len(
        {(r.success, r.cycle_time_s, r.placement_error_m) for r in runs}) > 1]
    successes = [e for e in episodes if e.success]
    return {
        "episodes": len(episodes),
        "succeeded": len(successes),
        "success_rate": len(successes) / max(1, len(episodes)),
        "by_condition": {k: f"{sum(e.success for e in v)}/{len(v)}"
                         for k, v in groups.items()},
        "stage_success": stage_success,
        "failure_categories": dict(Counter(FAILURE_CATEGORY.get(e.failed_stage, "other")
                                           for e in episodes if not e.success)),
        "failures": [{"part": s.part, "seed": s.seed, "offset_m": s.fixture_offset_m,
                      "repeat": s.repeat, "stage": e.failed_stage, "reason": e.reason}
                     for s, e in pairs if not e.success],
        "interlock_rejections": sum(len(e.interlock_rejections) for e in episodes),
        "unintended_contact_episodes": sum(bool(e.unintended_contacts)
                                           for e in episodes),
        "dropped_parts": sum(e.dropped for e in episodes),
        "max_tracking_error_m": max((e.max_tracking_error_m for e in episodes),
                                    default=0.0),
        "max_in_hand_motion_m": max((e.max_in_hand_motion_m for e in episodes),
                                    default=0.0),
        "seating_error_m": _stats([e.seating_error_m for e in successes]),
        "clamped_error_m": _stats([e.clamped_error_m for e in successes]),
        "placement_error_m": _stats([e.placement_error_m for e in successes]),
        "cycle_time_s": _stats([e.cycle_time_s for e in successes]),
        "wall_time_s": _stats([e.wall_time_s for e in episodes]),
        "determinism": {"repeated_groups": sum(len(r) > 1 for r in repeats.values()),
                        "mismatched": mismatched},
    }


def write_results(path: Path, matrix: dict[str, Any], specs: list[EpisodeSpec],
                  episodes: list[CycleEpisode]) -> dict[str, Any]:
    summary = summarise(specs, episodes)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({
        "matrix": matrix, "mujoco_version": mujoco.__version__, "summary": summary,
        "episodes": [{"spec": asdict(s), **asdict(e)}
                     for s, e in zip(specs, episodes, strict=True)],
    }, indent=1, default=str))
    return summary
