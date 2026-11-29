"""Collision-aware reachability study of the tending stations.

For each workpiece and fixture offset the study defines TCP targets at the
input tray, the output tray and the vise. It solves IK from several initial
configurations and gripper orientations, checks every distinct solution for
collisions and clearance, and validates the complete Cartesian segments
around it (approach, seating and retreat, through the door for the vise).

Task contacts (the fingers around the part, the part on its tray or in the
fixture) may come within the clearance threshold but must not penetrate by
more than 1.5 mm. Every other pair must keep ``CLEARANCE_M``. Layout
alternatives are study-only edits of a compiled model; they do not change
the workcell configuration.
"""

from __future__ import annotations

import argparse
import json
import math
from collections import Counter
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import Any

import mujoco
import numpy as np

from cnc_tending.environment.builder import build_model
from cnc_tending.environment.configuration import WorkcellConfig
from cnc_tending.environment.io import load_config
from cnc_tending.environment.reset import reset
from cnc_tending.fixtures.vise import FixtureGeometry, fixture_geometry
from cnc_tending.robot.collision import CollisionChecker, CollisionReport, HeldObject
from cnc_tending.robot.ik import IKResult, IKSolver
from cnc_tending.robot.kinematics import ArmKinematics, FloatArray, Pose
from cnc_tending.robot.paths import cartesian_path

CLEARANCE_M = 0.010
TASK_PENETRATION_M = 0.0015
PAD_ENGAGEMENT_M = 0.015
APPROACH_HEIGHT_M = 0.10
PAD_FACE_OFFSET_M = 0.0015  # pad face lies this far inboard of the joint value
OPEN_FINGER_M = 0.04
DOOR_OPEN_M = 0.48
OUTPUT_TRAY_XY = (-0.48, 0.22)
TRAY_TOP_Z = 0.44
DOOR_VIA_Y = -0.42
PARKED_PART = (2.0, 2.0, 0.1)


def _down(axis: int, flipped: bool) -> FloatArray:
    """TCP z points down; the fingers close along world axis 0 (x) or 1 (y)."""
    y = np.zeros(3)
    y[axis] = -1.0 if flipped else 1.0
    z = np.array((0.0, 0.0, -1.0))
    return np.column_stack((np.cross(y, z), y, z))


def _tilted(rotation: FloatArray, degrees: float) -> FloatArray:
    """Rotate about world x (the closing axis of close_x grasps): the pads stay
    flat on the part's x faces while the wrist leans toward the door (-y)."""
    angle = math.radians(degrees)
    c, s = math.cos(angle), math.sin(angle)
    return np.array([[1.0, 0, 0], [0, c, -s], [0, s, c]]) @ rotation


ORIENTATIONS = {
    "close_x": _down(0, False), "close_x_flipped": _down(0, True),
    "close_y": _down(1, False), "close_y_flipped": _down(1, True),
    "close_x_tilt30": _tilted(_down(0, False), 30.0),
    "close_x_tilt30_flipped": _tilted(_down(0, True), 30.0),
}
# The vise clamps along y, so fingers must close along x to stay clear of jaws.
FIXTURE_ORIENTATIONS = ("close_x", "close_x_flipped", "close_x_tilt30",
                        "close_x_tilt30_flipped")


@dataclass(frozen=True)
class Layout:
    name: str
    base_shift_m: tuple[float, float, float] = (0.0, 0.0, 0.0)
    fixture_shift_m: tuple[float, float] = (0.0, 0.0)
    roof_raise_m: float = 0.0
    roof_front_opening_m: float = 0.0
    description: str = "Phase 2 default layout"


@dataclass(frozen=True)
class Segment:
    name: str
    end: Pose
    held: bool


@dataclass(frozen=True)
class Target:
    station: str
    name: str
    pose: Pose
    held: bool
    segments: tuple[Segment, ...]
    part_position: tuple[float, float, float]  # scene part position when unheld
    supports: frozenset[str]


@dataclass
class TargetResult:
    station: str
    target: str
    orientation: str
    held: bool
    seeds: int
    ik_converged: int
    max_position_error_m: float
    max_orientation_error_rad: float
    joint_limit_violations: int
    min_limit_margin_rad: float
    distinct_solutions: int
    collision_free: int
    clear: int
    path_valid: int
    best_clearance_m: float
    best_path_clearance_m: float
    obstruction: str
    path_failure: str
    open_finger_clearance_per_side_m: float


@dataclass
class ScenarioResult:
    layout: str
    workpiece: str
    fixture_offset_m: tuple[float, float]
    targets: list[TargetResult] = field(default_factory=list)


def apply_layout(model: mujoco.MjModel, layout: Layout) -> None:
    """Study-only edit of a compiled model's base and fixture placement."""
    model.body_pos[model.body("link0").id] += layout.base_shift_m
    shift = np.array(layout.fixture_shift_m)
    for geom in ("fixture_base", "vise_fixed_jaw"):
        model.geom_pos[model.geom(geom).id, :2] += shift
    model.body_pos[model.body("vise_movable_jaw").id, :2] += shift
    roof = model.geom("machine_roof").id
    model.geom_pos[roof, 2] += layout.roof_raise_m
    # A wrap-over door: the front strip of the roof opens with the door.
    model.geom_size[roof, 1] -= layout.roof_front_opening_m / 2
    model.geom_pos[roof, 1] += layout.roof_front_opening_m / 2


def part_rotation(config: WorkcellConfig) -> FloatArray:
    matrix = np.zeros(9)
    mujoco.mju_quat2Mat(matrix, np.asarray(config.workpiece.initial_quaternion, float))
    return matrix.reshape(3, 3)


def world_extents(config: WorkcellConfig) -> FloatArray:
    """Axis-aligned world extents of the part in its tray orientation."""
    return np.asarray(np.abs(part_rotation(config)) @ config.workpiece.dimensions_m,
                      dtype=float)


def grasp_width(config: WorkcellConfig, rotation: FloatArray) -> float:
    closing = np.abs(rotation[:, 1])
    return float(closing @ world_extents(config))


def targets_for(config: WorkcellConfig, layout: Layout, orientation: str,
                vise: FixtureGeometry) -> list[Target]:
    """``vise`` is measured from the model after layout edits (fixture offset
    and any study shift already included)."""
    rotation = ORIENTATIONS[orientation]
    _, dy, dz = world_extents(config)
    rise = np.array((0.0, 0.0, dz / 2 - PAD_ENGAGEMENT_M))
    up = np.array((0.0, 0.0, APPROACH_HEIGHT_M))

    def pose(point: FloatArray) -> Pose:
        return Pose(point, rotation)

    stock = np.array(config.workpiece.initial_position_m)
    placed = np.array((*OUTPUT_TRAY_XY, TRAY_TOP_Z + dz / 2 + 0.002))
    targets = [
        Target("input_tray", "grasp", pose(stock + rise), False,
               (Segment("descend", pose(stock + rise), False),
                Segment("lift", pose(stock + rise + up), True)),
               tuple(stock), frozenset({"input_tray"})),
        Target("output_tray", "place", pose(placed + rise), True,
               (Segment("lower", pose(placed + rise), True),
                Segment("retreat", pose(placed + rise + up), False)),
               tuple(placed), frozenset({"output_tray"})),
    ]
    if orientation not in FIXTURE_ORIENTATIONS:
        return targets
    seated = np.array((vise.centre_x, vise.fixed_jaw_face_y - 0.001 - dy / 2,
                       vise.base_top_z + dz / 2 + 0.001))
    seat = seated + rise
    outside = np.array((seat[0], DOOR_VIA_Y, seat[2] + APPROACH_HEIGHT_M))
    jaws = frozenset({"fixture_base", "vise_fixed_jaw", "jaw"})
    targets += [
        Target("fixture", "seat_loaded", pose(seat), True,
               (Segment("approach_reversed", pose(seat + up), True),
                Segment("door_reversed", pose(outside), True)),
               tuple(seated), jaws),
        Target("fixture", "release_and_retreat", pose(seat), False,
               (Segment("retreat", pose(seat + up), False),
                Segment("exit_door", pose(outside), False)),
               tuple(seated), jaws),
    ]
    return targets


def _assess(report: CollisionReport,
            supports: frozenset[str]) -> tuple[float, float, str]:
    """Return (non-task clearance, worst task-pair distance, closest non-task pair)."""
    clearance, task, label = report.margin_m, math.inf, "nothing within margin"
    for pair in report.pairs:
        names = (pair.first, pair.second)
        others = [n for n in names if not n.startswith("workpiece")]
        is_task = len(others) == 1 and (
            "finger" in others[0] or others[0] in supports)
        if is_task:
            task = min(task, pair.distance_m)
        elif pair.distance_m < clearance:
            clearance, label = pair.distance_m, f"{pair.first}/{pair.second}"
    return clearance, task, label


def _ok(clearance: float, task: float) -> bool:
    return clearance >= CLEARANCE_M and task >= -TASK_PENETRATION_M


def _distinct(results: list[IKResult]) -> list[IKResult]:
    unique: list[IKResult] = []
    for candidate in results:
        if all(np.max(np.abs(candidate.q - u.q)) > 0.05 for u in unique):
            unique.append(candidate)
    return unique


def _check(checker: CollisionChecker, q: FloatArray, held: HeldObject | None,
           width: float, supports: frozenset[str]) -> tuple[float, float, str]:
    opening = width / 2 - PAD_FACE_OFFSET_M if held else OPEN_FINGER_M
    return _assess(checker.check(q, held=held, finger_opening_m=opening), supports)


def _validate_segments(q: FloatArray, target: Target, solver: IKSolver,
                       checker: CollisionChecker, held: HeldObject,
                       width: float) -> tuple[bool, float, str]:
    worst = math.inf
    current = q
    for segment in target.segments:
        path = cartesian_path(solver, current, segment.end)
        if not path.solved:
            return False, worst, f"{segment.name}: {path.reason.split(':')[0]}"
        for sample in path.configurations:
            clearance, task, label = _check(checker, sample,
                                            held if segment.held else None, width,
                                            target.supports)
            worst = min(worst, clearance)
            if not _ok(clearance, task):
                kind = "collision" if min(clearance, task) < 0 else "clearance"
                return False, worst, f"{segment.name}: {kind} {label}"
        current = path.configurations[-1]
    return True, worst, "ok"


def _evaluate_target(config: WorkcellConfig, target: Target, orientation: str,
                     solver: IKSolver, checker: CollisionChecker, seeds: int,
                     rng_seed: int) -> TargetResult:
    rotation = target.pose.rotation
    attempts = solver.solve_all(
        target.pose, solver.seeds(seeds, np.random.default_rng(rng_seed)))
    converged = [r for r in attempts if r.success]
    distinct = _distinct(converged)
    # The part stays world-aligned; express its centre in the TCP frame.
    rise = config.workpiece.dimensions_m[2] / 2 - PAD_ENGAGEMENT_M
    below = np.array((0.0, 0.0, -rise))
    held = HeldObject(Pose(rotation.T @ below, rotation.T @ part_rotation(config)))
    width = grasp_width(config, rotation)
    obstructions: Counter[str] = Counter()
    failures: Counter[str] = Counter()
    collision_free = clear = valid = 0
    best = best_path = -math.inf
    for solution in distinct:
        clearance, task, label = _check(checker, solution.q,
                                        held if target.held else None, width,
                                        target.supports)
        best = max(best, clearance)
        collision_free += int(clearance >= 0 and task >= -TASK_PENETRATION_M)
        if not _ok(clearance, task):
            obstructions[label] += 1
            continue
        clear += 1
        ok, worst, reason = _validate_segments(solution.q, target, solver, checker,
                                               held, width)
        best_path = max(best_path, worst)
        valid += int(ok)
        if not ok:
            failures[reason] += 1

    def worst_of(values: list[float]) -> float:
        return max(values, default=math.nan)

    return TargetResult(
        station=target.station, target=target.name, orientation=orientation,
        held=target.held, seeds=len(attempts), ik_converged=len(converged),
        max_position_error_m=worst_of([r.position_error_m for r in converged]),
        max_orientation_error_rad=worst_of(
            [r.orientation_error_rad for r in converged]),
        joint_limit_violations=sum(int(r.limit_margin_rad < 0) for r in converged),
        min_limit_margin_rad=min((r.limit_margin_rad for r in converged),
                                 default=math.nan),
        distinct_solutions=len(distinct), collision_free=collision_free, clear=clear,
        path_valid=valid,
        best_clearance_m=best if best > -math.inf else math.nan,
        best_path_clearance_m=best_path if best_path > -math.inf else math.nan,
        obstruction=obstructions.most_common(1)[0][0] if obstructions else "",
        path_failure=failures.most_common(1)[0][0] if failures else "",
        open_finger_clearance_per_side_m=OPEN_FINGER_M + PAD_FACE_OFFSET_M - width / 2,
    )


def evaluate_scenario(config: WorkcellConfig, layout: Layout, seeds: int,
                      rng_seed: int, name: str | None = None,
                      stations: frozenset[str] | None = None) -> ScenarioResult:
    model = build_model(config)
    apply_layout(model, layout)
    data = mujoco.MjData(model)
    reset(model, data)
    part = model.joint("workpiece_free").qposadr[0]
    data.qpos[model.joint("door_slide").qposadr[0]] = DOOR_OPEN_M
    solver = IKSolver(ArmKinematics(model))
    checker = CollisionChecker(model)
    vise = fixture_geometry(model)
    result = ScenarioResult(layout.name, name or config.workpiece.shape.value,
                            config.fixture.offset_m)
    for orientation in ORIENTATIONS:
        for target in targets_for(config, layout, orientation, vise):
            if stations is not None and target.station not in stations:
                continue
            scene = data.qpos.copy()
            scene[part:part + 3] = PARKED_PART if target.held else target.part_position
            checker.set_scene(scene)
            result.targets.append(_evaluate_target(
                config, target, orientation, solver, checker, seeds, rng_seed))
    return result


DEFAULT_LAYOUTS = (
    Layout("baseline"),
    Layout("base_toward_machine", (0.15, 0.0, 0.0),
           description="robot base 150 mm toward the machine (+x)"),
    Layout("vise_toward_door", fixture_shift_m=(0.0, -0.10),
           description="vise 100 mm toward the door opening (-y)"),
    Layout("base_pedestal", (0.0, 0.0, 0.15),
           description="robot base raised 150 mm"),
    Layout("combined", (0.15, 0.0, 0.0), (0.0, -0.10),
           description="base 150 mm toward machine and vise 100 mm toward door"),
    Layout("roof_raised", roof_raise_m=0.20,
           description="machine roof raised 200 mm (enclosure only)"),
    Layout("roof_raised_vise_toward_door", fixture_shift_m=(0.0, -0.10),
           roof_raise_m=0.20,
           description="roof raised 200 mm and vise 100 mm toward door"),
)
FIXTURE_OFFSETS = ((0.0, 0.0), (0.03, 0.0), (-0.03, 0.0), (0.0, 0.03), (0.0, -0.03))


def run_study(configs: dict[str, WorkcellConfig], layouts: tuple[Layout, ...],
              seeds: int, rng_seed: int) -> list[ScenarioResult]:
    """Baseline at every fixture offset; alternatives at the nominal offset."""
    results = []
    for layout in layouts:
        offsets = FIXTURE_OFFSETS if layout.name == "baseline" else ((0.0, 0.0),)
        for name, config in configs.items():
            for offset in offsets:
                variant = replace(config, spawn_jitter_m=0.0,
                                  fixture=replace(config.fixture, offset_m=offset))
                results.append(
                    evaluate_scenario(variant, layout, seeds, rng_seed, name))
    return results


def summarise(results: list[ScenarioResult]) -> str:
    lines = [
        "| Layout | Part | Fixture offset (mm) | Station / target | IK converged | "
        "Distinct | Collision-free | Clear ≥ 10 mm | Path valid | "
        "Best clearance (mm) | Most frequent limitation |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for scenario in results:
        grouped: dict[str, list[TargetResult]] = {}
        for row in scenario.targets:
            grouped.setdefault(f"{row.station} / {row.target}", []).append(row)
        dx, dy = scenario.fixture_offset_m
        for key, rows in grouped.items():
            limits = Counter(r.obstruction or r.path_failure for r in rows
                             if r.obstruction or r.path_failure)
            best = [r.best_clearance_m for r in rows
                    if not math.isnan(r.best_clearance_m)]
            best_text = f"{max(best) * 1e3:.1f}" if best else "n/a"
            lines.append(
                f"| {scenario.layout} | {scenario.workpiece} | {dx * 1e3:+.0f}, "
                f"{dy * 1e3:+.0f} | {key} | {sum(r.ik_converged for r in rows)}/"
                f"{sum(r.seeds for r in rows)} | "
                f"{sum(r.distinct_solutions for r in rows)} | "
                f"{sum(r.collision_free for r in rows)} | "
                f"{sum(r.clear for r in rows)} | "
                f"{sum(r.path_valid for r in rows)} | {best_text} | "
                f"{limits.most_common(1)[0][0] if limits else ''} |")
    return "\n".join(lines)


def _jsonable(value: Any) -> Any:
    if isinstance(value, float) and math.isnan(value):
        return None
    if isinstance(value, dict):
        return {k: _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    return value


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=Path("results/reachability"))
    parser.add_argument("--seeds", type=int, default=24)
    parser.add_argument("--rng-seed", type=int, default=0)
    parser.add_argument("--experiments", type=Path, default=Path("experiments"))
    parser.add_argument("--layouts", action="store_true",
                        help="also evaluate the study-only layout alternatives")
    args = parser.parse_args()
    configs = {name: load_config(args.experiments / f"{name}.json")
               for name in ("billet", "cylinder", "irregular")}
    layouts = DEFAULT_LAYOUTS if args.layouts else DEFAULT_LAYOUTS[:1]
    results = run_study(configs, layouts, args.seeds, args.rng_seed)
    args.out.mkdir(parents=True, exist_ok=True)
    payload = {
        "mujoco_version": mujoco.__version__, "seeds": args.seeds,
        "rng_seed": args.rng_seed, "clearance_m": CLEARANCE_M,
        "layouts": [asdict(layout) for layout in layouts],
        "scenarios": [asdict(result) for result in results],
    }
    (args.out / "reachability.json").write_text(
        json.dumps(_jsonable(payload), indent=1))
    summary = summarise(results)
    (args.out / "reachability.md").write_text(summary + "\n")
    print(summary)


if __name__ == "__main__":
    main()
