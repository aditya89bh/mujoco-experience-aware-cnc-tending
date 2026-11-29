"""Headless Franka workcell smoke test; no manufacturing policy yet."""

from __future__ import annotations

import argparse
import json
from importlib.resources import files
from pathlib import Path

import mujoco

from cnc_tending.environment.builder import build_model
from cnc_tending.environment.configuration import WorkcellConfig
from cnc_tending.environment.io import load_config
from cnc_tending.environment.reset import reset


def scene_path() -> Path:
    """Return the package-owned MJCF scene."""
    return Path(str(files("cnc_tending.models").joinpath("workcell.xml")))


def run(steps: int = 500, config: WorkcellConfig | None = None) -> dict[str, object]:
    """Run a deterministic, uncontrolled scene and report observable state."""
    if steps < 0:
        raise ValueError("steps must be non-negative")
    config = config or WorkcellConfig()
    model = build_model(config)
    data = mujoco.MjData(model)
    reset(model, data, config)
    for _ in range(steps):
        mujoco.mj_step(model, data)
    workpiece_id = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_BODY, "raw_workpiece")
    return {
        "model": "cnc_tending_franka_workcell",
        "steps": steps,
        "sim_time_s": round(float(data.time), 6),
        "bodies": int(model.nbody),
        "joints": int(model.njnt),
        "actuators": int(model.nu),
        "seed": config.seed,
        "workpiece_shape": config.workpiece.shape.value,
        "timestep_s": config.timestep_s,
        "solver": config.solver.value,
        "mujoco_version": mujoco.__version__,
        "workpiece_position_m": [round(float(v), 6) for v in data.xpos[workpiece_id]],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--steps", type=int, default=500)
    parser.add_argument(
        "--config", type=Path, help="validated JSON workcell configuration"
    )
    args = parser.parse_args()
    config = load_config(args.config) if args.config else WorkcellConfig()
    print(json.dumps(run(args.steps, config), sort_keys=True))


if __name__ == "__main__":
    main()

