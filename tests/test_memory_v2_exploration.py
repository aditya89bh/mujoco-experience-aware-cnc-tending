"""Development-only alternative-action exploration."""

from memory_helpers import context
from test_memory_policy_integration import HIGH

from cnc_tending.memory.v2.exploration import AlternativeExplorer
from cnc_tending.recovery.reactive import ReactivePolicy, variant

REACTIVE = [variant(p) for p in ReactivePolicy().propose(context())]


def test_forces_only_the_first_genuine_decision() -> None:
    explorer = AlternativeExplorer(variant(HIGH))
    first = [variant(p) for p in explorer.propose(context())]
    second = [variant(p) for p in explorer.propose(context())]
    assert first[0] == variant(HIGH) and sorted(first) == sorted(REACTIVE)
    assert second == REACTIVE
    assert explorer.forced == variant(HIGH)


def test_never_adds_an_action_and_ignores_unoffered_choices() -> None:
    explorer = AlternativeExplorer("teleport()")
    assert [variant(p) for p in explorer.propose(context())] == REACTIVE
    assert explorer.forced == ""
    assert AlternativeExplorer().propose(context()) == ReactivePolicy().propose(
        context())
