"""Autonomous physical pick-and-place: integration, determinism and safe stops."""

import json
import os
from dataclasses import replace
from pathlib import Path

import mujoco
import numpy as np
import pytest

from cnc_tending.environment.builder import build_model
from cnc_tending.environment.io import load_config
from cnc_tending.environment.reset import reset
from cnc_tending.manipulation.grasping import Manipulator
from cnc_tending.robot.franka import HOME_POSTURE
from cnc_tending.tending.cli import run_episode
from cnc_tending.tending.pick_place import (
    PLACEMENT_TOLERANCE_M,
    PickAndPlace,
    State,
)


@pytest.mark.parametrize("part", ["billet", "cylinder", "irregular"])
def test_complete_pick_and_place(part: str) -> None:
    episode = run_episode(part, seed=5)
    assert episode.success, f"{episode.failed_state}: {episode.reason}"
    assert [s.state for s in episode.stages] == [s.value for s in State]
    assert all(s.ok for s in episode.stages)
    assert episode.placement_error_m <= PLACEMENT_TOLERANCE_M
    assert 5.0 < episode.cycle_time_s < 60.0
    tracking = [s.metrics["max_tracking_error_m"] for s in episode.stages
                if "max_tracking_error_m" in s.metrics]
    assert max(tracking) < 0.005
    slips = [s.metrics["slip_m"] for s in episode.stages if "slip_m" in s.metrics]
    assert max(slips) < 0.003


def test_episodes_are_repeatable() -> None:
    first = run_episode("billet", seed=2)
    second = run_episode("billet", seed=2)
    assert first.success and second.success
    assert first.final_position_m == second.final_position_m
    assert first.cycle_time_s == second.cycle_time_s


def _setup(part: str = "billet") -> tuple[mujoco.MjModel, mujoco.MjData, Manipulator]:
    config = replace(load_config(Path("experiments") / f"{part}.json"), seed=0)
    model = build_model(config)
    data = mujoco.MjData(model)
    reset(model, data)
    return model, data, Manipulator(model, data)


def test_missing_part_stops_before_any_motion() -> None:
    model, data, robot = _setup()
    adr = model.joint("workpiece_free").qposadr[0]
    data.qpos[adr:adr + 3] = (0.0, -0.3, 0.45)  # test setup: part on the table
    mujoco.mj_forward(model, data)
    episode = PickAndPlace(model, data, robot).run("billet", 0)
    assert not episode.success and episode.failed_state == "identify"
    assert np.allclose(robot.arm.q, HOME_POSTURE, atol=1e-3)


def test_fault_during_transport_stops_and_holds() -> None:
    model, data, robot = _setup()
    original = robot.transport
    part = model.body("raw_workpiece").id

    def disturbed(target: np.ndarray):  # type: ignore[no-untyped-def]
        data.xfrc_applied[part, 2] = -80.0  # test setup: external pull
        return original(target)

    robot.transport = disturbed  # type: ignore[method-assign]
    episode = PickAndPlace(model, data, robot).run("billet", 0)
    assert not episode.success and episode.failed_state == "transport"
    assert "slipped" in episode.reason or "contact" in episode.reason
    stopped = robot.arm.q
    data.xfrc_applied[part] = 0.0
    for _ in range(250):
        robot.arm.step()
    assert np.max(np.abs(robot.arm.q - stopped)) < 0.01


def test_cli_writes_episode_records(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                    capsys: pytest.CaptureFixture[str]) -> None:
    from cnc_tending.tending import cli

    out = tmp_path / "episode.json"
    monkeypatch.setattr("sys.argv", ["cnc-pick-place", "--part", "irregular",
                                     "--seed", "1", "--out", str(out)])
    cli.main()
    assert "irregular  1/1 succeeded" in capsys.readouterr().out
    record = json.loads(out.read_text())[0]
    assert record["success"] and record["config"]["seed"] == 1


@pytest.mark.skipif(os.environ.get("MUJOCO_GL") not in ("egl", "osmesa"),
                    reason="offscreen rendering needs MUJOCO_GL=egl or osmesa")
def test_recording_captures_the_simulated_run(tmp_path: Path) -> None:
    video = tmp_path / "run.mp4"
    episode = run_episode("billet", seed=0, record=video)
    assert episode.success and video.stat().st_size > 10_000
