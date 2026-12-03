"""Insertion options are executed, checked and verified (Phase 6C item 20).

Each test drives the real cycle stages on a nominal billet: the chosen
insertion option is the only change.
"""

import numpy as np

from cnc_tending.analysis.strategy_compare import FixedSelector
from cnc_tending.robot.kinematics import Pose
from cnc_tending.strategy.cell import StrategyCell
from cnc_tending.strategy.variations import PhysicalVariation, varied_cell
from cnc_tending.tending.cycle import SPECS, CycleEpisode, Stage, _run_stage, observe

UP_TO_ALIGN = [s for s in SPECS[:SPECS.index(next(
    s for s in SPECS if s.stage is Stage.SEAT_WORKPIECE))]]


def above_the_seat(option: str) -> tuple[StrategyCell, CycleEpisode]:
    cell = varied_cell("billet", 6001, PhysicalVariation.none(),
                       FixedSelector("insertion", option))
    episode = CycleEpisode("billet", 6001, (0.0, 0.0))
    for spec in UP_TO_ALIGN:
        assert _run_stage(cell, spec, episode, terminate=False), episode.stages[-1]
    return cell, episode


def spec(stage: Stage):  # noqa: ANN201
    return next(s for s in SPECS if s.stage is stage)


def test_staged_insertion_is_executed_as_chosen_and_seats_the_part() -> None:
    cell, episode = above_the_seat("staged")
    chosen = [d for d in cell.decisions if d["choice"] == "insertion"][-1]
    assert chosen["chosen"]["name"] == "staged"
    start = float(cell.data.time)
    assert _run_stage(cell, spec(Stage.SEAT_WORKPIECE), episode, terminate=False), \
        episode.stages[-1]
    moves = chosen["moves"]
    # Corrected at the entry height, lowered, settled, re-aligned, descended.
    assert [m["move"] for m in moves] == ["insert_align", "insert_lower",
                                          "insert_realign", "insert"]
    assert all(m["ok"] for m in moves)
    assert moves[2]["start_s"] - moves[1]["end_s"] >= 0.3    # the settle happened
    assert float(cell.data.time) > start
    observation = observe(cell)
    assert spec(Stage.CLAMP).entry(observation) is None     # seated on the base


def test_collision_checks_stay_active_near_the_jaws() -> None:
    cell, _ = above_the_seat("low-align")
    robot = cell.robot
    height = float(robot.tcp_pose().position[2])
    aligned, _ = cell.insertion_waypoints(height)
    level = Pose(np.array((aligned.position[0], aligned.position[1], height)),
                 aligned.rotation)
    assert robot.move_linear(level, "probe_level").ok
    q = robot.arm.q.copy()
    # Without the jaw contact allowance the same lowering is refused by the
    # clearance check before anything moves (the ins-probe failure).
    refused = robot.move_linear(aligned, "probe_lower")
    assert not refused.ok and "clearance" in refused.reason
    assert np.allclose(robot.arm.q, q, atol=1e-4)


def test_nothing_is_clamped_or_machined_while_the_part_is_not_seated() -> None:
    cell, _ = above_the_seat("angled-20")
    observation = observe(cell)              # held above the jaws, not seated
    assert spec(Stage.CLAMP).entry(observation) is not None
    assert spec(Stage.MACHINING).entry(observation) is not None
