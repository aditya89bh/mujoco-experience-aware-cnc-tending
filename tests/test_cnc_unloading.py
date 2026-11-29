"""Physical retrieval after simulated machining, and premature-unclamp safety."""

from dataclasses import replace
from pathlib import Path

import mujoco
import pytest

from cnc_tending.environment.builder import build_model
from cnc_tending.environment.io import load_config
from cnc_tending.environment.reset import reset
from cnc_tending.fixtures.vise import ViseState
from cnc_tending.machine.controller import MachineSettings, MachineState
from cnc_tending.manipulation.grasping import StageResult
from cnc_tending.tending.cnc import CncCell
from cnc_tending.tending.pick_place import PLACEMENT_TOLERANCE_M


def _machined(part: str) -> tuple[CncCell, list[StageResult]]:
    """Load, clamp, withdraw and run a short machining cycle."""
    config = replace(load_config(Path("experiments") / f"{part}.json"), seed=0)
    model = build_model(config)
    data = mujoco.MjData(model)
    reset(model, data)
    cell = CncCell(model, data, settings=MachineSettings(machining_duration_s=0.5))
    results: list[StageResult] = []
    for stage in (cell.open_for_loading, cell.acquire, cell.enter_machine,
                  cell.insert, cell.verify_contact, cell.release_on_fixture,
                  cell.verify_seating, cell.clamp, cell.withdraw,
                  lambda: cell._machine_op("close_door", "close_door"),
                  lambda: cell._machine_op("start_machining", "start_machining"),
                  lambda: cell._machine_op("run_machining", "run_machining"),
                  cell.open_for_unloading):
        outcome = stage()
        results += outcome if isinstance(outcome, list) else [outcome]
        assert all(r.ok for r in results), [r.reason for r in results if not r.ok]
    assert cell.machine.state is MachineState.READY_FOR_UNLOADING
    return cell, results


@pytest.mark.parametrize("part", ["billet", "cylinder", "irregular"])
def test_physical_retrieval_to_output_tray(part: str) -> None:
    cell, _ = _machined(part)
    results: list[StageResult] = []
    for stage in (cell.reach_clamped_part, cell.regrasp, cell.unclamp, cell.extract,
                  cell.deliver, cell.finish_unloading):
        outcome = stage()
        batch = outcome if isinstance(outcome, list) else [outcome]
        results += batch
        if not all(r.ok for r in batch):
            break
    failures = [f"{r.stage}: {r.reason}" for r in results if not r.ok]
    assert not failures, failures
    stages = {r.stage: r for r in results}
    assert stages["verify_placement"].metrics["placement_error_m"] <= \
        PLACEMENT_TOLERANCE_M
    assert stages["verify_placement"].metrics["drift_m"] <= 0.001
    held = [r.metrics["slip_m"] for r in results if "slip_m" in r.metrics]
    assert max(held) <= cell.robot.settings.max_slip_m
    assert cell.machine.state is MachineState.IDLE and cell.machine.door_closed()
    assert not cell.machine.part_on_fixture()


def test_vise_is_not_released_before_the_grasp_is_verified() -> None:
    cell, _ = _machined("billet")
    assert all(r.ok for r in cell.reach_clamped_part())
    premature = cell.unclamp()  # fingers open around the part, no grasp yet
    assert not premature.ok and "grasp on the part is not verified" in premature.reason
    assert cell.machine.vise() is ViseState.CLAMPED
    assert cell.machine.state is MachineState.READY_FOR_UNLOADING
