"""Physical CNC loading and clamping, and detection of failed seating/clamping."""

import math
from dataclasses import replace
from pathlib import Path

import mujoco
import pytest

from cnc_tending.environment.builder import build_model
from cnc_tending.environment.io import load_config
from cnc_tending.environment.reset import reset
from cnc_tending.machine.controller import MachineState
from cnc_tending.manipulation.grasping import StageResult
from cnc_tending.tending.cnc import CncCell


def _cell(part: str, seed: int = 0) -> CncCell:
    config = replace(load_config(Path("experiments") / f"{part}.json"), seed=seed)
    model = build_model(config)
    data = mujoco.MjData(model)
    reset(model, data)
    return CncCell(model, data)


def _run(cell: CncCell, *stages: object) -> list[StageResult]:
    results: list[StageResult] = []
    for stage in stages:
        outcome = stage()  # type: ignore[operator]
        batch = outcome if isinstance(outcome, list) else [outcome]
        results += batch
        if not all(r.ok for r in batch):
            break
    return results


def _until_released(cell: CncCell) -> list[StageResult]:
    return _run(cell, cell.open_for_loading, cell.acquire, cell.enter_machine,
                cell.insert, cell.verify_contact, cell.release_on_fixture)


@pytest.mark.parametrize("part", ["billet", "cylinder", "irregular"])
def test_physical_loading_and_clamping(part: str) -> None:
    cell = _cell(part)
    results = _until_released(cell)
    results += _run(cell, cell.verify_seating, cell.clamp, cell.withdraw,
                    cell.verify_stable)
    failures = [f"{r.stage}: {r.reason}" for r in results if not r.ok]
    assert not failures, failures
    stages = {r.stage: r for r in results}
    tol = cell.tolerance
    for name in ("verify_seating", "clamp"):
        metrics = stages[name].metrics
        assert metrics["position_error_m"] <= tol.position_m
        assert metrics["tilt_rad"] <= tol.tilt_rad
        assert metrics["yaw_rad"] <= tol.yaw_rad
    clamp = stages["clamp"].metrics
    assert min(clamp["movable_jaw_n"], clamp["fixed_jaw_n"]) >= 180.0
    assert stages["verify_stable"].metrics["drift_m"] <= tol.stable_m
    assert cell.machine.state is MachineState.CLAMPED
    assert not cell.machine.hazard_intrusions()
    tracking = [r.metrics["max_tracking_error_m"] for r in results
                if "max_tracking_error_m" in r.metrics]
    assert max(tracking) < 0.005
    assert math.isfinite(stages["clamp"].metrics["clamp_motion_m"])


def test_misplaced_part_fails_seating_verification() -> None:
    cell = _cell("billet")
    assert all(r.ok for r in _until_released(cell))
    # Test setup: the part is displaced 4 mm along the jaws after release.
    adr = cell.model.joint("workpiece_free").qposadr[0]
    cell.data.qpos[adr] += 0.004
    mujoco.mj_forward(cell.model, cell.data)
    result = cell.verify_seating()
    assert not result.ok and "from the seat" in result.reason


def test_missing_part_fails_clamping_without_closing_the_vise() -> None:
    cell = _cell("billet")
    assert all(r.ok for r in _until_released(cell))
    # Test setup: the part disappears from the fixture before clamping.
    adr = cell.model.joint("workpiece_free").qposadr[0]
    cell.data.qpos[adr:adr + 3] = (-0.48, 0.22, 0.48)
    mujoco.mj_forward(cell.model, cell.data)
    for _ in range(100):
        cell.robot.arm.step()
    result = cell.clamp()
    assert not result.ok and "no part resting on the fixture base" in result.reason
    assert cell.machine.state is MachineState.READY_FOR_LOADING
    assert cell.machine.vise().value == "open"


def test_clamped_cylinder_carried_by_the_jaws_counts_as_seated() -> None:
    # Regression: in the nominal benchmark the 200 N jaws carried the
    # cylinder's whole weight by friction (base force exactly zero) at
    # x = -30 mm, and the machine's seating interlock faulted although the
    # seating error was 1.6 mm. Once clamped, base seating is geometric.
    config = replace(load_config(Path("experiments") / "cylinder.json"), seed=102)
    config = replace(config, fixture=replace(config.fixture, offset_m=(-0.03, -0.03)))
    model = build_model(config)
    data = mujoco.MjData(model)
    reset(model, data)
    cell = CncCell(model, data)
    results = _until_released(cell) + _run(cell, cell.verify_seating, cell.clamp)
    assert all(r.ok for r in results), [r.reason for r in results if not r.ok]
    assert cell.machine.state is MachineState.CLAMPED
    assert cell.machine.seating_problem() is None
    # A clamped part held off the base is still rejected (test setup).
    adr = model.joint("workpiece_free").qposadr[0]
    data.qpos[adr + 2] += 0.002
    mujoco.mj_kinematics(model, data)
    problem = cell.machine.seating_problem()
    assert problem is not None and "above the fixture base" in problem
