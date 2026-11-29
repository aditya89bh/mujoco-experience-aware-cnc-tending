"""Reachability study structure and invariants on a reduced sample."""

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
)
from cnc_tending.environment.builder import build_model
from cnc_tending.environment.io import load_config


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
        stations = {t.station for t in targets_for(config, Layout("baseline"), name)}
        assert ("fixture" in stations) == (name in FIXTURE_ORIENTATIONS)


def test_grasp_width_follows_the_closing_axis() -> None:
    config = load_config(Path("experiments") / "irregular.json")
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
