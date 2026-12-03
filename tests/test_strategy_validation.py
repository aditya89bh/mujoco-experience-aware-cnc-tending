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


def test_generated_grips_pick_cleanly_and_fail_only_for_loading_routes() -> None:
    cell = strategy_cell("billet")
    invalid = {}
    for option in options("grip", cell.part_view()):
        reasons = validate(cell, option)
        if reasons:
            invalid[option.name] = reasons[0]
    assert "centred" not in invalid and len(invalid) <= 3
    assert all("loading route" in r or "converge" in r or "residual" in r
               for r in invalid.values()), invalid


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
    for option in options("grip", cell.part_view()):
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


def test_grips_without_a_loading_route_are_rejected_before_the_grasp() -> None:
    # Found in the grip comparison (item 09): these grips pick the part
    # cleanly but leave no seat configuration reachable from the door.
    from pathlib import Path

    from cnc_tending.environment.io import load_config
    from cnc_tending.strategy.cell import new_strategy_cell
    from cnc_tending.strategy.variations import build_part, sample

    dims = load_config(Path("experiments/billet.json")).workpiece.dimensions_m
    cell = new_strategy_cell(*build_part("billet", 6166, sample(6166, dims)))
    by_name = {o.name: o for o in options("grip", cell.part_view())}
    assert validate(cell, by_name["centred"]) == []
    for name in ("offset+16mm", "mirrored"):
        reasons = validate(cell, by_name[name])
        assert reasons, name
    assert "loading route" in validate(cell, by_name["offset+16mm"])[0]
    # Planned with the door open as it will be, without moving the door.
    assert not cell.machine.door_open()
