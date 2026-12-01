"""Recovery action taxonomy."""

from cnc_tending.recovery.actions import ACTIONS, ActionKind, RecoveryAction, describe


def test_every_action_is_registered_once_with_a_description() -> None:
    assert set(ACTIONS) == set(RecoveryAction)
    assert len({a.value for a in RecoveryAction}) == len(RecoveryAction) == 15
    for action, info in ACTIONS.items():
        assert info.action is action and info.description
        assert describe(action) is info


def test_only_stop_and_escalate_end_recovery() -> None:
    terminal = {a for a, info in ACTIONS.items() if info.terminal}
    assert terminal == {RecoveryAction.SAFE_STOP, RecoveryAction.ESCALATE}
    assert ACTIONS[RecoveryAction.RETRY_CLAMP].kind is ActionKind.MACHINE


def test_actions_are_independent_of_failure_identifiers() -> None:
    names = " ".join(a.value for a in RecoveryAction)
    assert "F0" not in names and "F1" not in names
