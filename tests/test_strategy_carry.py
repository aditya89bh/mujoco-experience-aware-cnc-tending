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


def test_gentle_variants_change_acceleration_at_the_same_speed() -> None:
    levels = {o.name: o.parameters for o in options("carry")}
    for name in ("brisk", "fast"):
        fast, gentle = levels[name], levels[f"{name}-gentle"]
        assert fast.speed_m_s == gentle.speed_m_s  # type: ignore[union-attr]
        assert gentle.acceleration_m_s2 < fast.acceleration_m_s2  # type: ignore[union-attr]


def test_lower_acceleration_lengthens_a_short_held_move() -> None:
    import numpy as np

    from cnc_tending.manipulation.trajectory import MotionLimits, joint_trajectory

    cell = strategy_cell("billet")
    q = cell.robot.arm.q
    goal = q + np.array((0.15, 0, 0, 0, 0, 0, 0))
    durations = []
    for acceleration in (1.0, 0.5):
        limits = MotionLimits(max_tcp_speed_m_s=0.25,
                              max_tcp_acceleration_m_s2=acceleration)
        trajectory = joint_trajectory([q, goal], limits, 0.002,
                                      kin=cell.robot.arm.kin)
        durations.append(trajectory.duration)
    assert durations[1] > durations[0]


def test_carry_stability_is_measured_from_lift_to_release() -> None:
    from cnc_tending.memory.v3.experience import experiences
    from cnc_tending.tending.cycle import run_cycle

    cell = strategy_cell("billet", seed=6002)
    episode = run_cycle(cell, "billet", 6002)
    stability = cell.stop_monitor()
    assert episode.success
    assert stability["stability_samples"] > 100
    assert 0.0 <= stability["in_hand_translation_m"] < 0.005
    assert stability["finger_force_min_n"] > 10.0
    assert stability["lost_contact_s"] == 0.0
    assert cell.monitor is not None and cell.monitor not in cell.robot.arm.step_hooks
    carry = next(e for e in experiences(episode, cell.decisions, "e", "c", 6002)
                 if e.choice == "carry")
    assert carry.execution["in_hand_rotation_rad"] >= 0.0
    assert carry.execution["max_tracking_error_m"] > 0.0
