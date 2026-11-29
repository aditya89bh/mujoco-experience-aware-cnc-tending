"""Complete autonomous CNC tending cycle, safe termination, observations."""

import json
from dataclasses import asdict, fields, replace
from pathlib import Path

import mujoco
import numpy as np

from cnc_tending.analysis.benchmark import EpisodeSpec, load_matrix, summarise
from cnc_tending.environment.builder import build_model
from cnc_tending.environment.io import load_config
from cnc_tending.environment.reset import reset
from cnc_tending.machine.controller import MachineState
from cnc_tending.robot.franka import HOME_POSTURE
from cnc_tending.tending.cnc import CncCell
from cnc_tending.tending.cycle import SPECS, CycleEpisode, Stage, new_cell, run_cycle
from cnc_tending.tending.observations import GroundTruthMonitor, Observation, observe


def _cell(part: str = "billet", machining_s: float = 1.0) -> CncCell:
    config = replace(load_config(Path("experiments") / f"{part}.json"), seed=0)
    model = build_model(config)
    data = mujoco.MjData(model)
    reset(model, data)
    return new_cell(model, data, machining_s)


def test_complete_cycle_succeeds_with_every_stage_verified() -> None:
    cell = _cell()
    episode = run_cycle(cell, "billet", 0)
    assert episode.success, f"{episode.failed_stage}: {episode.reason}"
    assert [s.stage for s in episode.stages] == [spec.stage.value for spec in SPECS]
    assert all(s.ok for s in episode.stages)
    assert episode.seating_error_m <= 0.002 and episode.clamped_error_m <= 0.002
    assert episode.placement_error_m <= 0.010
    assert episode.max_tracking_error_m < 0.005
    assert not episode.unintended_contacts and not episode.dropped
    assert not episode.interlock_rejections
    assert episode.final_machine_state == MachineState.IDLE.value
    assert cell.machine.door_closed()
    machining = next(s for s in episode.stages if s.stage == Stage.MACHINING.value)
    assert machining.end_s - machining.start_s >= 1.0
    # Episode records are JSON-serialisable for later experience memory.
    record = json.loads(json.dumps(asdict(episode), default=str))
    assert record["stages"][-1]["observation"]["machine_state"] == "idle"


def test_fault_during_machining_terminates_safely() -> None:
    cell = _cell(machining_s=2.0)
    original = cell.machine.step

    def tamper() -> None:  # test setup: the door is driven open mid-cycle
        if cell.machine.state is MachineState.MACHINING:
            cell.data.ctrl[cell.model.actuator("door_position").id] = 0.48
        original()

    cell.machine.step = tamper
    episode = run_cycle(cell, "billet", 0)
    assert not episode.success
    assert episode.failed_stage == Stage.MACHINING.value
    assert "door left the closed position" in episode.reason
    assert episode.final_machine_state == MachineState.FAULT.value
    assert episode.safe_state
    assert [s.stage for s in episode.stages][-1] == Stage.MACHINING.value


def test_entry_condition_failure_stops_before_any_motion() -> None:
    cell = _cell()
    adr = cell.model.joint("workpiece_free").qposadr[0]
    cell.data.qpos[adr:adr + 3] = (0.0, -0.3, 0.45)  # test setup: no part on the tray
    mujoco.mj_forward(cell.model, cell.data)
    episode = run_cycle(cell, "billet", 0)
    assert not episode.success and episode.failed_stage == Stage.INITIALISE.value
    assert np.allclose(cell.robot.arm.q, HOME_POSTURE, atol=1e-3)
    assert cell.machine.state is MachineState.IDLE


def test_observation_is_controller_visible_only() -> None:
    cell = _cell()
    observation = observe(cell)
    names = {f.name for f in fields(Observation)}
    assert not names & {"unintended_contacts", "drops", "failure", "cause"}
    assert observation.machine_state == "idle" and observation.vise_state == "open"
    assert "input_tray" in observation.part_supports or cell.data.time == 0.0
    json.dumps(observation.summary())
    monitor = GroundTruthMonitor(cell)
    assert monitor.unintended_contacts == [] and monitor.drops == []


def test_benchmark_matrix_and_summary(tmp_path: Path) -> None:
    matrix = tmp_path / "matrix.json"
    matrix.write_text(json.dumps({"parts": ["billet", "cylinder"],
                                  "fixture_offsets_m": [[0, 0], [0.01, -0.02]],
                                  "seeds": [0, 1], "repeats": 2, "machining_s": 3}))
    _, specs = load_matrix(matrix)
    assert len(specs) == 2 * 2 * 2 * 2
    assert specs[0] == EpisodeSpec("billet", 0, (0.0, 0.0), 0, 3.0, "experiments")
    episodes = [CycleEpisode(s.part, s.seed, s.fixture_offset_m, success=s.seed == 0,
                             failed_stage="" if s.seed == 0 else "clamp",
                             reason="ok" if s.seed == 0 else "jaw force low",
                             cycle_time_s=100.0 + s.seed, placement_error_m=0.001)
                for s in specs]
    summary = summarise(specs, episodes)
    assert summary["episodes"] == 16 and summary["succeeded"] == 8
    assert summary["failure_categories"] == {"clamping": 8}
    assert summary["determinism"]["repeated_groups"] == 8
    assert summary["determinism"]["mismatched"] == []
