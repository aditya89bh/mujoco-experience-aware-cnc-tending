"""Small headless physics smoke test; no robot or manufacturing policy yet."""

from __future__ import annotations

import argparse
import json
from importlib.resources import files
from pathlib import Path

import mujoco


def scene_path() -> Path:
    """Return the package-owned MJCF scene."""
    return Path(str(files("cnc_tending.models").joinpath("workcell.xml")))


def run(steps: int = 500) -> dict[str, object]:
    """Run a deterministic, uncontrolled scene and report observable state."""
    if steps < 0:
        raise ValueError("steps must be non-negative")
    model = mujoco.MjModel.from_xml_path(str(scene_path()))
    data = mujoco.MjData(model)
    for _ in range(steps):
        mujoco.mj_step(model, data)
    workpiece_id = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_BODY, "raw_workpiece")
    return {
        "model": "cnc_tending_foundation",
        "steps": steps,
        "sim_time_s": round(float(data.time), 6),
        "bodies": int(model.nbody),
        "joints": int(model.njnt),
        "actuators": int(model.nu),
        "workpiece_position_m": [round(float(v), 6) for v in data.xpos[workpiece_id]],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--steps", type=int, default=500)
    args = parser.parse_args()
    print(json.dumps(run(args.steps), sort_keys=True))


if __name__ == "__main__":
    main()

