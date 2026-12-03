"""Carrying speed and acceleration options (Phase 6C items 11-15)."""

from strategy_helpers import strategy_cell

from cnc_tending.recovery.transport import CAREFUL_LIMITS
from cnc_tending.strategy.options import options


def carry(name: str) -> object:
    return next(o for o in options("carry") if o.name == name)


def test_chosen_carry_limits_are_applied_to_held_motions() -> None:
    cell = strategy_cell("billet")
    cell.apply(carry("brisk"))  # type: ignore[arg-type]
    assert cell.robot.held_limits.max_tcp_speed_m_s == 0.20
    assert cell.robot.held_limits.max_tcp_acceleration_m_s2 == 0.75
    assert cell.robot._held_context().limits == cell.robot.held_limits


def test_a_choice_never_raises_limits_recovery_lowered() -> None:
    cell = strategy_cell("billet")
    cell.robot.held_limits = CAREFUL_LIMITS          # as after a slip
    cell.apply(carry("fast"))  # type: ignore[arg-type]
    assert cell.robot.held_limits == CAREFUL_LIMITS
    assert cell.capped_by_recovery
