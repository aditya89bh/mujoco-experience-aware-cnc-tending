"""Reproducible physical grasp-and-release evaluation.

For every part and seed: reset with that seed (spawn jitter from the
experiment file), open, approach, align, close and verify, lift 100 mm,
hold the part in the air for one second while measuring slip, put it back
at its original position, release, verify release, and retreat. A trial
succeeds only if every stage passes. All trials are reported, including
failures and their stage and reason.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from dataclasses import asdict, dataclass, replace
from pathlib import Path

import mujoco
import numpy as np

from cnc_tending.environment.builder import build_model
from cnc_tending.environment.io import load_config
from cnc_tending.environment.reset import reset
from cnc_tending.manipulation.grasping import Manipulator, StageResult

PARTS = ("billet", "cylinder", "irregular")
HOLD_S = 1.0


@dataclass
class GraspTrial:
    part: str
    seed: int
    success: bool
    failed_stage: str
    reason: str
    hold_slip_m: float
    min_finger_force_n: float
    stages: list[StageResult]


def run_trial(part: str, seed: int,
              experiments: Path = Path("experiments")) -> GraspTrial:
    config = replace(load_config(experiments / f"{part}.json"), seed=seed)
    model = build_model(config)
    data = mujoco.MjData(model)
    reset(model, data)
    robot = Manipulator(model, data)
    origin = robot.part_pose().position.copy()
    stages: list[StageResult] = []
    hold_slip = float("nan")
    force = float("nan")

    def hold() -> StageResult:
        nonlocal hold_slip
        start = float(data.time)
        reference = robot.part_in_tcp()
        worst = 0.0
        while data.time - start < HOLD_S:
            mujoco.mj_step(model, data)
            worst = max(worst, float(np.linalg.norm(robot.part_in_tcp() - reference)))
        hold_slip = worst
        ok = worst <= robot.settings.max_slip_m
        return StageResult("hold", ok, "ok" if ok else
                           f"part slipped {worst * 1e3:.1f} mm while held", start,
                           float(data.time), {"slip_m": worst})

    sequence = (robot.open_gripper, robot.approach, robot.align,
                robot.close_and_verify, robot.lift, hold,
                lambda: robot.place(origin, "input_tray"),
                lambda: robot.release("input_tray"), robot.retreat)
    for stage in sequence:
        result = stage()
        stages.append(result)
        if result.stage == "close_and_verify":
            force = min(result.metrics.get("left_force_n", 0.0),
                        result.metrics.get("right_force_n", 0.0))
        if not result.ok:
            return GraspTrial(part, seed, False, result.stage, result.reason,
                              hold_slip, force, stages)
    return GraspTrial(part, seed, True, "", "ok", hold_slip, force, stages)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seeds", type=int, default=20,
                        help="evaluate seeds 0..N-1 for each part")
    parser.add_argument("--parts", default=",".join(PARTS))
    parser.add_argument("--out", type=Path, default=Path("results/grasp_eval.json"))
    args = parser.parse_args()
    trials = [run_trial(part, seed) for part in args.parts.split(",")
              for seed in range(args.seeds)]
    for part in args.parts.split(","):
        rows = [t for t in trials if t.part == part]
        ok = sum(t.success for t in rows)
        slips = [t.hold_slip_m for t in rows if not np.isnan(t.hold_slip_m)]
        print(f"{part:10s} {ok}/{len(rows)} succeeded; max hold slip "
              f"{max(slips, default=float('nan')) * 1e3:.2f} mm; min finger force "
              f"{min(t.min_finger_force_n for t in rows):.1f} N")
    failures = Counter(f"{t.failed_stage}: {t.reason}" for t in trials if not t.success)
    for reason, count in failures.most_common():
        print(f"  failure x{count}: {reason}")
    total = sum(t.success for t in trials)
    print(f"overall {total}/{len(trials)} ({100 * total / len(trials):.1f} %)")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps([asdict(t) for t in trials], indent=1, default=str))


if __name__ == "__main__":
    main()
