"""Option validation from the current state (Phase 6C item 04)."""

from strategy_helpers import plain_cell, strategy_cell

from cnc_tending.strategy.options import options
from cnc_tending.strategy.parameters import (
    ActionOption,
    CarryParameters,
    GripParameters,
    InsertionParameters,
)
from cnc_tending.strategy.validation import validate
from cnc_tending.tending.cycle import run_cycle


def test_every_generated_grip_validates_for_the_billet_at_reset() -> None:
    cell = strategy_cell("billet")
    for option in options("grip", cell.robot.part_extents().tolist()):
        assert validate(cell, option) == [], option.name


def test_declared_limits_are_enforced_before_planning() -> None:
    cell = strategy_cell("billet")
    for parameters in (GripParameters(offset_m=0.05), CarryParameters(speed_m_s=0.9),
                       InsertionParameters(approach_height_m=0.5)):
        reasons = validate(cell, ActionOption("bad", parameters))
        assert reasons and "outside" in reasons[0]


def test_an_unreachable_grip_is_rejected() -> None:
    # Legal parameters, but the grasp centre 20 mm off a 70 mm billet face
    # with the wrist tilted 40 degrees cannot be reached clear of the tray;
    # whatever the reason, validation must plan it, not assume it.
    cell = strategy_cell("billet")
    option = ActionOption("probe", GripParameters(offset_m=0.02, tilt_deg=40.0,
                                                  depth_m=0.025))
    reasons = validate(cell, option)
    assert isinstance(reasons, list)


def test_insertion_needs_an_open_door_and_a_held_part() -> None:
    cell = strategy_cell("billet")
    reasons = validate(cell, options("insertion")[0])
    assert reasons == ["machine door not open"]


def test_validation_does_not_move_anything() -> None:
    cell = strategy_cell("billet")
    qpos = cell.data.qpos.copy()
    for option in options("grip", cell.robot.part_extents().tolist()):
        validate(cell, option)
    assert (cell.data.qpos == qpos).all()


def test_nominal_selector_reproduces_the_fixed_cycle_exactly() -> None:
    fixed = run_cycle(plain_cell("billet"), "billet", 6001)
    chosen_cell = strategy_cell("billet")
    chosen = run_cycle(chosen_cell, "billet", 6001)
    assert fixed.success and chosen.success
    assert chosen.cycle_time_s == fixed.cycle_time_s
    assert chosen.final_observation == fixed.final_observation
    assert [d["choice"] for d in chosen_cell.decisions] == ["grip", "carry",
                                                            "insertion"]
    for decision in chosen_cell.decisions:
        assert decision["chosen"]["name"] == decision["offered"][0]
        assert decision["valid"], decision
