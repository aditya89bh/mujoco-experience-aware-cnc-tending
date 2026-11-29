"""Reachability study structure and invariants on a reduced sample."""

from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from cnc_tending.analysis.reachability import (
    FIXTURE_ORIENTATIONS,
    ORIENTATIONS,
    Layout,
    ScenarioResult,
    apply_layout,
    evaluate_scenario,
    grasp_width,
    summarise,
    targets_for,
    world_extents,
)
from cnc_tending.environment.builder import build_model
from cnc_tending.environment.configuration import FixtureConfig, WorkcellConfig
from cnc_tending.environment.io import load_config
from cnc_tending.fixtures.vise import fixture_geometry


@pytest.fixture(scope="module")
def billet() -> ScenarioResult:
    config = load_config(Path("experiments") / "billet.json")
    return evaluate_scenario(config, Layout("baseline"), seeds=8, rng_seed=0,
                             name="billet")


def test_orientations_tilt_and_close_along_the_named_axis() -> None:
    for name, rotation in ORIENTATIONS.items():
        assert np.allclose(rotation @ rotation.T, np.eye(3))
        assert np.isclose(np.linalg.det(rotation), 1.0)
        tilt = np.degrees(np.arccos(-rotation[2, 2]))
        assert tilt == pytest.approx(30.0 if "tilt30" in name else 0.0, abs=1e-9)
        if "tilt" in name:
            assert rotation[1, 2] > 0  # tool leans into the machine, wrist out
        axis = 0 if "close_x" in name else 1
        assert abs(rotation[axis, 1]) == pytest.approx(1.0)


def test_fixture_targets_only_use_fingers_clear_of_the_jaws() -> None:
    config = load_config(Path("experiments") / "billet.json")
    for name in ORIENTATIONS:
        vise = fixture_geometry(build_model(config))
        stations = {t.station
                    for t in targets_for(config, Layout("baseline"), name, vise)}
        assert ("fixture" in stations) == (name in FIXTURE_ORIENTATIONS)


def test_grasp_width_follows_the_closing_axis() -> None:
    config = load_config(Path("experiments") / "irregular.json")
    config = replace(config, workpiece=replace(config.workpiece,
                                               initial_quaternion=(1, 0, 0, 0)))
    assert grasp_width(config, ORIENTATIONS["close_x"]) == pytest.approx(0.08)
    assert grasp_width(config, ORIENTATIONS["close_y"]) == pytest.approx(0.07)


def test_layout_edit_moves_base_and_whole_vise() -> None:
    model = build_model()
    base = model.body_pos[model.body("link0").id].copy()
    jaw = model.body_pos[model.body("vise_movable_jaw").id].copy()
    apply_layout(model, Layout("t", (0.1, 0.0, 0.05), (0.0, -0.1)))
    assert np.allclose(model.body_pos[model.body("link0").id] - base, (0.1, 0, 0.05))
    assert np.allclose(model.body_pos[model.body("vise_movable_jaw").id] - jaw,
                       (0, -0.1, 0))


def test_study_reports_consistent_counts(billet: ScenarioResult) -> None:
    assert billet.targets
    for row in billet.targets:
        assert row.seeds == 8
        assert row.path_valid <= row.clear <= row.collision_free
        assert row.collision_free <= row.distinct_solutions <= row.ik_converged
        assert row.joint_limit_violations == 0
        if row.ik_converged:
            assert row.max_position_error_m < 1e-3
            assert row.max_orientation_error_rad < 1e-2
    trays = [r for r in billet.targets if r.station == "input_tray"]
    assert sum(r.path_valid for r in trays) > 0
    assert "| baseline | billet |" in summarise([billet])


def test_world_extents_follow_tray_yaw() -> None:
    config = load_config(Path("experiments") / "irregular.json")
    turned = replace(config, workpiece=replace(
        config.workpiece, initial_quaternion=(0.7071067811865476, 0.0, 0.0,
                                              0.7071067811865476)))
    assert np.allclose(world_extents(turned), (0.07, 0.08, 0.06))
    assert grasp_width(turned, ORIENTATIONS["close_x"]) == pytest.approx(0.07)


def test_roof_opening_shortens_roof_from_the_front() -> None:
    model = build_model()
    roof = model.geom("machine_roof").id
    front = model.geom_pos[roof, 1] - model.geom_size[roof, 1]
    back = model.geom_pos[roof, 1] + model.geom_size[roof, 1]
    apply_layout(model, Layout("t", roof_front_opening_m=0.2))
    pos, size = model.geom_pos[roof, 1], model.geom_size[roof, 1]
    assert pos - size == pytest.approx(front + 0.2)
    assert pos + size == pytest.approx(back)


def test_fixture_geometry_tracks_offsets_and_layout_edits() -> None:
    nominal = fixture_geometry(build_model())
    shifted = build_model(WorkcellConfig(fixture=FixtureConfig(offset_m=(0.01, -0.02))))
    apply_layout(shifted, Layout("t", fixture_shift_m=(0.0, -0.05)))
    moved = fixture_geometry(shifted)
    assert moved.centre_x == pytest.approx(nominal.centre_x + 0.01)
    assert moved.fixed_jaw_face_y == pytest.approx(nominal.fixed_jaw_face_y - 0.07)
    assert moved.open_jaw_face_y == pytest.approx(nominal.open_jaw_face_y - 0.07)
    assert moved.base_top_z == pytest.approx(nominal.base_top_z)


@pytest.mark.parametrize("name", ["billet", "cylinder", "irregular"])
def test_adopted_layout_has_vise_load_and_unload_paths(name: str) -> None:
    # Regression gate for the Phase 3.2 layout: every part must have complete
    # collision-free loading and unloading paths with >= 10 mm clearance.
    config = load_config(Path("experiments") / f"{name}.json")
    result = evaluate_scenario(replace(config, spawn_jitter_m=0.0),
                               Layout("baseline"), seeds=24, rng_seed=0, name=name,
                               stations=frozenset({"fixture"}))
    for target in ("seat_loaded", "release_and_retreat"):
        rows = [r for r in result.targets if r.target == target]
        assert sum(r.path_valid for r in rows) >= 1
        assert max(r.best_path_clearance_m for r in rows
                   if r.path_valid) >= 0.010
        assert all(r.joint_limit_violations == 0 for r in rows)
