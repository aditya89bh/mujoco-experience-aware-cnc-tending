"""Injection lifecycle states and transitions."""

import pytest

from cnc_tending.failures.lifecycle import ALLOWED, Lifecycle, LifecycleState


def test_activated_path() -> None:
    life = Lifecycle()
    life.move(LifecycleState.ARMED, 0.0)
    assert not life.activated and not life.finished
    life.move(LifecycleState.ACTIVE, 12.0, "transporting")
    life.move(LifecycleState.COMPLETED, 12.5, "duration elapsed")
    assert life.activated and life.finished
    assert [h[1] for h in life.history] == ["armed", "active", "completed"]


def test_scheduled_but_never_triggered_is_not_activated() -> None:
    life = Lifecycle()
    life.move(LifecycleState.ARMED, 0.0)
    life.move(LifecycleState.NOT_TRIGGERED, 80.0, "episode ended at clamp")
    assert life.finished and not life.activated


@pytest.mark.parametrize("state", list(LifecycleState))
def test_illegal_transitions_are_rejected(state: LifecycleState) -> None:
    for target in LifecycleState:
        if target in ALLOWED[state]:
            continue
        life = Lifecycle(state)
        with pytest.raises(ValueError, match="illegal lifecycle transition"):
            life.move(target, 1.0)
