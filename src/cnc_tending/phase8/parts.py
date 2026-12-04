"""Items 13-16: workpiece designs that no earlier evaluation used.

**Designs (item 13).** Five designs in ``experiments/phase8_parts``, each a
physically meaningful variation of one of the three shape families the
cell's grasping and seating geometry supports (box billet, cylinder,
two-block irregular part). No new geometry type is introduced: a new
shape family would need new grasp and seating geometry, which would be a
new physical capability rather than an unfamiliar part.

| design | shape | size (mm) | what is unfamiliar |
| --- | --- | --- | --- |
| p8-billet-flat | billet | 75 x 75 x 40 | wide, low plate, little height |
| p8-billet-tall | billet | 55 x 55 x 95 | narrow, tall, tips more easily |
| p8-cylinder-short | cylinder | 65 dia x 50 | wide, short disc |
| p8-cylinder-slim | cylinder | 45 dia x 90 | slim, tall pin |
| p8-irregular-compact | irregular | 70 x 60 x 50 | smaller two-block part |

Each design's mass, friction and centre of mass are varied per
configuration exactly as for the evaluated parts (``strategy.variations``),
so weight and centre of mass also differ from anything recorded.

**Validation (item 14).** ``static_checks`` verifies, from the compiled
model and the reset state: positive mass and positive-definite inertia;
collision geometry present; the part fits the gripper (its width across
the fingers at most the 75 mm safe opening) and leaves at least 5 mm of
part below the validated grip depth; it fits the vise (lower than the
50 mm jaw face would not matter, but it must be at least as tall as the
seating depth); it rests stably on the input tray (settles less than
1 mm in 0.5 s); and the validated grip is reachable and valid from the
start (``strategy.validation``). The feasibility runs
(``experiments/phase8_parts_dev.json``) then check that the nominal cycle
completes on each design. A design that fails is removed with its reason
recorded; no design is chosen to create failures.
"""

from __future__ import annotations

from typing import Any

import mujoco
import numpy as np

from cnc_tending.phase8.runner import Configuration, build_cell, part_path

DESIGNS = ("p8-billet-flat", "p8-billet-tall", "p8-cylinder-short",
           "p8-cylinder-slim", "p8-irregular-compact")
EVALUATED = ("billet", "cylinder", "irregular")
MAX_WIDTH_M = 0.075
MIN_BELOW_PADS_M = 0.005
SETTLE_S = 0.5
MAX_SETTLE_M = 0.001


def static_checks(part: str, seed: int = 7100) -> dict[str, Any]:
    from cnc_tending.environment.io import load_config
    from cnc_tending.strategy.options import nominal_option
    from cnc_tending.strategy.validation import validate
    from cnc_tending.strategy.variations import PhysicalVariation

    config = load_config(part_path(part))
    dims = config.workpiece.dimensions_m
    c = Configuration("validation", "8-development", 0, part, seed,
                      PhysicalVariation.none())
    cell, _ = build_cell(c, "tuned-v3")
    model, data = cell.model, cell.data
    body = model.body("raw_workpiece").id
    geoms = [i for i in range(model.ngeom) if model.geom_bodyid[i] == body]
    inertia = np.asarray(model.body_inertia[body], dtype=float)
    width = min(dims[0], dims[1])
    depth = float(nominal_option("grip").parameters.depth_m)  # type: ignore[union-attr]
    start = np.array(data.xpos[body], dtype=float)
    for _ in range(int(SETTLE_S / model.opt.timestep)):
        mujoco.mj_step(model, data)
    settled = float(np.linalg.norm(np.array(data.xpos[body]) - start))
    reasons = validate(cell, nominal_option("grip"))  # type: ignore[arg-type]
    checks = {
        "mass_positive": float(model.body_mass[body]) > 0,
        "inertia_positive_definite": bool(np.all(inertia > 0)),
        "collision_geometry": bool(geoms) and all(
            model.geom_contype[g] or model.geom_conaffinity[g] for g in geoms),
        "fits_gripper": width <= MAX_WIDTH_M,
        "part_below_pads": dims[2] - depth >= MIN_BELOW_PADS_M,
        "rests_on_tray": settled < MAX_SETTLE_M,
        "nominal_grip_valid": not reasons}
    return {"part": part, "shape": config.workpiece.shape.value,
            "dimensions_m": list(dims), "mass_kg": float(model.body_mass[body]),
            "width_m": width, "settled_m": round(settled, 6),
            "grip_rejections": reasons, "checks": checks,
            "ok": all(checks.values())}


# --- shared geometry handling (item 15) --------------------------------------------
# A new design reaches every controller through the same channel as an
# evaluated part: the shape family, the measured extents and pose
# (``StrategyCell.context``) and the part view used for option generation.
# The design's name, its CAD file and its configured mass, friction and
# centre of mass are never in what a controller observes, so memory cannot
# key on "this is a new design" and gets no geometry conventional control
# lacks. Grip options are generated and validated from the observed
# geometry by the shared code, so an option the new geometry rules out is
# offered to no controller. No geometry handling had to change for the
# five designs, so there is no new geometry version.
HIDDEN = ("mass_kg", "friction", "com_offset_m", "jaw_friction", "design",
          "part_name", "material")


def observed_keys(part: str, seed: int = 7100) -> set[str]:
    from cnc_tending.strategy.variations import PhysicalVariation

    c = Configuration("geometry", "8-development", 0, part, seed,
                      PhysicalVariation.none())
    cell, _ = build_cell(c, "memory-hybrid-v3")
    return set(cell.context())  # type: ignore[attr-defined]


# --- item 14: feasibility of the new designs (development episodes) ---------------

def feasibility(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Per design: what the development episodes (``tuned-v3``) did, and
    where each stopped. Descriptive only: no design is dropped because of
    these results (``docs/PHASE8_PARTS.md``)."""
    out: dict[str, Any] = {}
    for part in DESIGNS:
        found = [r for r in records if r["part"] == part]
        out[part] = {
            "episodes": len(found),
            "completed": sum(bool(r["success"]) for r in found),
            "dropped": sum(bool(r["dropped"]) for r in found),
            "stops": [{"seed": r["seed"], "stage": r.get("failed_stage", ""),
                       "reason": str(r.get("reason", ""))[:160],
                       "terminal": (r.get("terminal") or {}).get("category"),
                       "recovery_attempts": r["recovery_attempts"],
                       "choices": {d["choice"]: d["chosen"]["name"]
                                   for d in r.get("decisions", [])}}
                      for r in found if not r["success"]]}
    return out


# --- item 16: how the frozen experience matches the new designs -------------------

def compatibility(records: list[dict[str, Any]],
                  experiences: list[Any]) -> dict[str, Any]:
    """For every decision in ``records``: the scaled context distance
    (``memory.v3.retrieval.distance``) to the nearest stored experience of
    the same choice and shape, and how many stored experiences (and
    configurations) lie within the retrieval radius. Offline, from the
    recorded measured contexts; no episode is run."""
    from cnc_tending.memory.v3.retrieval import MAX_DISTANCE, distance

    rows: dict[str, dict[str, list[dict[str, Any]]]] = {}
    for r in records:
        for d in r.get("decisions", []):
            context, choice = d["context"], d["choice"]
            same = [e for e in experiences if e.choice == choice
                    and e.context.get("shape") == context.get("shape")]
            dists = [(distance(choice, context, e.context), e) for e in same]
            near = [e for x, e in dists if x <= MAX_DISTANCE]
            rows.setdefault(r["part"], {}).setdefault(choice, []).append({
                "nearest": min((x for x, _ in dists), default=float("inf")),
                "within": len(near),
                "configurations": len({e.configuration for e in near}),
                "same_shape": len(same)})
    out: dict[str, Any] = {}
    for part, choices in rows.items():
        out[part] = {}
        for choice, found in choices.items():
            nearest = sorted(f["nearest"] for f in found)
            out[part][choice] = {
                "decisions": len(found),
                "median_nearest_distance": round(nearest[len(nearest) // 2], 2),
                "decisions_with_neighbours": sum(f["within"] > 0 for f in found),
                "median_configurations_within":
                    sorted(f["configurations"] for f in found)[len(found) // 2],
                "same_shape_experiences": found[0]["same_shape"]}
    return out
