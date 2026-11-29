"""cnc-pick-place: run, evaluate, record or view the physical pick-and-place.

Examples:
  cnc-pick-place --part billet --seed 0
  cnc-pick-place --evaluate 20 --out results/pick_place.json
  MUJOCO_GL=egl cnc-pick-place --part billet --record videos/pick_place.mp4
  cnc-pick-place --part billet --viewer          # needs a display
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

import mujoco
import numpy as np

from cnc_tending.environment.builder import build_model
from cnc_tending.environment.io import load_config
from cnc_tending.environment.reset import reset
from cnc_tending.manipulation.grasping import Manipulator
from cnc_tending.tending.pick_place import Episode, PickAndPlace

PARTS = ("billet", "cylinder", "irregular")


def run_episode(part: str, seed: int, experiments: Path = Path("experiments"),
                record: Path | None = None, viewer: bool = False) -> Episode:
    config = replace(load_config(experiments / f"{part}.json"), seed=seed)
    model = build_model(config)
    data = mujoco.MjData(model)
    reset(model, data)
    robot = Manipulator(model, data)
    hooks: list[Any] = []  # step hooks with a close() method
    if record is not None:
        from cnc_tending.visualization import VideoRecorder

        hooks.append(VideoRecorder(model, record))
    if viewer:
        from cnc_tending.visualization import LiveViewer

        hooks.append(LiveViewer(model, data))
    robot.arm.step_hooks.extend(hooks)
    try:
        return PickAndPlace(model, data, robot).run(part, seed)
    finally:
        for hook in hooks:
            hook.close()


def _summary(episodes: list[Episode]) -> str:
    lines = []
    for part in sorted({e.part for e in episodes}):
        rows = [e for e in episodes if e.part == part]
        good = [e for e in rows if e.success]
        errors = [e.placement_error_m * 1e3 for e in good]
        cycles = [e.cycle_time_s for e in good]
        lines.append(
            f"{part:10s} {len(good)}/{len(rows)} succeeded; placement error "
            f"mean {np.mean(errors) if errors else float('nan'):.2f} mm, max "
            f"{max(errors, default=float('nan')):.2f} mm; cycle "
            f"{np.mean(cycles) if cycles else float('nan'):.2f} s mean")
        for e in rows:
            if not e.success:
                lines.append(f"  seed {e.seed}: failed in {e.failed_state}: {e.reason}")
    total = sum(e.success for e in episodes)
    lines.append(f"overall {total}/{len(episodes)} "
                 f"({100 * total / max(1, len(episodes)):.1f} %)")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0],
                                     epilog=__doc__.split("\n", 1)[1],
                                     formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--part", choices=PARTS, default="billet")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--evaluate", type=int, metavar="N",
                        help="run seeds 0..N-1 for every part and summarise")
    parser.add_argument("--record", type=Path, help="write an MP4 of the run")
    parser.add_argument("--viewer", action="store_true",
                        help="show the run in the MuJoCo viewer")
    parser.add_argument("--out", type=Path, help="write episode records as JSON")
    args = parser.parse_args()
    if args.evaluate:
        episodes = [run_episode(part, seed) for part in PARTS
                    for seed in range(args.evaluate)]
    else:
        episodes = [run_episode(args.part, args.seed, record=args.record,
                                viewer=args.viewer)]
    print(_summary(episodes))
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps([asdict(e) for e in episodes], indent=1))


if __name__ == "__main__":
    main()
