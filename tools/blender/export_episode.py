"""Export a real simulated episode for photoreal rendering in Blender.

Runs one episode in MuJoCo (the same physics, controllers and showcase
dress as everywhere else) and writes, to an output folder:

- ``scene.json``: every visible geom (type, size, colour, surface finish,
  mesh file) with its pose at the first frame, the moving geoms' indices,
  the frame rate and the showcase camera;
- ``motion.npy``: per frame, the world position and quaternion
  (w, x, y, z) of every moving geom (float32, frames x moving x 7);
- ``meshes/*.obj``: the robot's visual meshes, in their geom frames;
- ``episode.json``: the episode's stage timeline and recovery events.

``--speed`` samples simulated time faster than real time, so a 120 s cycle
exported at speed 4 plays in 30 s. Nothing here changes the simulation.

    python tools/blender/export_episode.py --out results/blender/cycle --speed 4
    python tools/blender/export_episode.py --scenario F02 --severity high \\
        --controller reactive --out results/blender/f02 --speed 3
"""

from __future__ import annotations

import argparse
import json
from dataclasses import replace
from pathlib import Path

import mujoco
import numpy as np

from cnc_tending.environment.builder import build_model
from cnc_tending.environment.io import load_config
from cnc_tending.environment.reset import reset
from cnc_tending.failures.configuration import FailureScenarioConfig
from cnc_tending.failures.engine import FailureInjector, run_injected_cycle
from cnc_tending.failures.scenarios import plan
from cnc_tending.failures.severity import Severity
from cnc_tending.failures.taxonomy import FailureId
from cnc_tending.recovery.controller import controller
from cnc_tending.tending.cycle import new_cell, run_cycle
from cnc_tending.visualization import showcase_camera

TYPES = {int(mujoco.mjtGeom.mjGEOM_PLANE): "plane",
         int(mujoco.mjtGeom.mjGEOM_BOX): "box",
         int(mujoco.mjtGeom.mjGEOM_CYLINDER): "cylinder",
         int(mujoco.mjtGeom.mjGEOM_SPHERE): "sphere",
         int(mujoco.mjtGeom.mjGEOM_CAPSULE): "capsule",
         int(mujoco.mjtGeom.mjGEOM_MESH): "mesh"}
DEFAULT_RGBA = np.array([0.5, 0.5, 0.5, 1.0], dtype=np.float32)


def quat(xmat: np.ndarray) -> np.ndarray:
    q = np.zeros(4)
    mujoco.mju_mat2Quat(q, xmat)
    return q


def visible(model: mujoco.MjModel) -> list[int]:
    """Geoms the showcase renderer draws: alpha > 0 and not collision-only
    (the Panda's collision meshes are group 3)."""
    return [g for g in range(model.ngeom)
            if colour(model, g)[3] > 0.0 and model.geom_group[g] < 3
            and model.geom_type[g] in TYPES]


def colour(model: mujoco.MjModel, g: int) -> np.ndarray:
    mat = model.geom_matid[g]
    if mat >= 0 and np.allclose(model.geom_rgba[g], DEFAULT_RGBA):
        return np.asarray(model.mat_rgba[mat])
    return np.asarray(model.geom_rgba[g])


def finish(model: mujoco.MjModel, g: int) -> str:
    mat = model.geom_matid[g]
    name = model.material(mat).name if mat >= 0 else ""
    if name.startswith("show_"):
        return name[5:]
    body = model.body(model.geom_bodyid[g]).name
    if model.geom(g).name == "workpiece" or body == "raw_workpiece":
        return "workpiece"
    if model.geom_type[g] == mujoco.mjtGeom.mjGEOM_MESH:
        return "robot"
    return "satin"


def write_obj(path: Path, model: mujoco.MjModel, mesh: int) -> None:
    v0, nv = model.mesh_vertadr[mesh], model.mesh_vertnum[mesh]
    f0, nf = model.mesh_faceadr[mesh], model.mesh_facenum[mesh]
    lines = [f"v {x:.6f} {y:.6f} {z:.6f}" for x, y, z in model.mesh_vert[v0:v0 + nv]]
    lines += [f"f {a + 1} {b + 1} {c + 1}" for a, b, c in model.mesh_face[f0:f0 + nf]]
    path.write_text("\n".join(lines) + "\n")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--part", default="billet")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--scenario", help="failure scenario, e.g. F02 (default: none)")
    parser.add_argument("--severity", default="medium")
    parser.add_argument("--controller", default="reactive")
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--speed", type=float, default=1.0,
                        help="simulated seconds per real second of video")
    parser.add_argument("--machining-s", type=float, default=5.0)
    args = parser.parse_args(argv)

    config = replace(load_config(Path("experiments") / f"{args.part}.json"),
                     seed=args.seed)
    model = build_model(config, showcase=True)
    data = mujoco.MjData(model)
    reset(model, data)
    mujoco.mj_forward(model, data)
    cell = new_cell(model, data, args.machining_s)
    geoms = visible(model)
    moving = [g for g in geoms if model.body_weldid[model.geom_bodyid[g]] != 0]
    index = {g: i for i, g in enumerate(moving)}
    out = args.out
    (out / "meshes").mkdir(parents=True, exist_ok=True)

    frames: list[np.ndarray] = []
    interval = args.speed / args.fps
    next_t = [0.0]

    def capture(d: mujoco.MjData) -> None:
        if d.time + 1e-9 < next_t[0]:
            return
        next_t[0] += interval
        frame = np.empty((len(moving), 7), dtype=np.float32)
        for i, g in enumerate(moving):
            frame[i, :3] = d.geom_xpos[g]
            frame[i, 3:] = quat(d.geom_xmat[g])
        frames.append(frame)

    capture(data)
    cell.robot.arm.step_hooks.append(capture)
    if args.scenario:
        injector = FailureInjector([plan(FailureScenarioConfig(
            FailureId(args.scenario), Severity(args.severity)), args.part)])
        episode, _ = run_injected_cycle(cell, args.part, args.seed, injector,
                                        controller(args.controller))
    else:
        episode = run_cycle(cell, args.part, args.seed)

    meshes: dict[int, str] = {}
    records = []
    for g in geoms:
        kind = TYPES[int(model.geom_type[g])]
        entry: dict[str, object] = {
            "name": model.geom(g).name or f"geom{g}", "type": kind,
            "size": [float(v) for v in model.geom_size[g]],
            "rgba": [float(v) for v in colour(model, g)], "finish": finish(model, g),
            "body": model.body(model.geom_bodyid[g]).name,
            "moving": index.get(g, -1)}
        if kind == "mesh":
            mesh = int(model.geom_dataid[g])
            if mesh not in meshes:
                meshes[mesh] = f"meshes/mesh{mesh}.obj"
                write_obj(out / meshes[mesh], model, mesh)
            entry["mesh"] = meshes[mesh]
        records.append(entry)
    # Static poses come from the initial state (re-derived after the run).
    reset(model, data)
    mujoco.mj_forward(model, data)
    for entry, g in zip(records, geoms, strict=True):
        entry["pos"] = [float(v) for v in data.geom_xpos[g]]
        entry["quat"] = [float(v) for v in quat(data.geom_xmat[g])]
    camera = showcase_camera()
    (out / "scene.json").write_text(json.dumps({
        "fps": args.fps, "speed": args.speed, "frames": len(frames),
        "camera": {"lookat": [float(v) for v in camera.lookat],
                   "azimuth": camera.azimuth, "elevation": camera.elevation,
                   "distance": camera.distance, "fovy": float(model.vis.global_.fovy)},
        "geoms": records}, indent=1))
    np.save(out / "motion.npy", np.stack(frames))
    (out / "episode.json").write_text(json.dumps({
        "success": episode.success, "failed_stage": episode.failed_stage,
        "cycle_time_s": episode.cycle_time_s,
        "stages": [{"stage": s.stage, "start_s": s.start_s, "end_s": s.end_s,
                    "ok": s.ok, "reason": s.reason} for s in episode.stages],
        "recovery_events": episode.recovery_events}, indent=1, default=str))
    print(f"{len(frames)} frames, {len(geoms)} geoms ({len(moving)} moving), "
          f"{len(meshes)} meshes -> {out}")


if __name__ == "__main__":
    main()
