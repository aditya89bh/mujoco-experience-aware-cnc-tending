"""Phase 6C safety regression (item 36).

Memory selectors choose among the options the strategy cell offered,
which the cell generated and validated with its safety checks. Strong
evidence for an option that is not offered, or that ended unsafe, never
makes memory pick it. The memory selectors also never touch the store,
the recovery limits or any outcome flag. The physical guarantees (no
action outside the validated set, carry limits capped by recovery,
interlocks, clearance near the jaws) are tested in
``test_strategy_shared_actions``, ``test_strategy_carry``,
``test_strategy_insertion_execution``, ``test_recovery_safety`` and
``test_memory_safety_supervision``. Those are re-run with this file at
item 36.
"""

from dataclasses import replace
from typing import Any

from v3_helpers import CONTEXT, experience

from cnc_tending.memory.v3.selector import MemorySelector
from cnc_tending.strategy.options import options


class Cell:
    def context(self) -> dict[str, Any]:
        return dict(CONTEXT)


CARRY = options("carry")


def test_evidence_for_an_option_not_offered_is_ignored() -> None:
    store = [experience("carry", "brisk", success=False) for _ in range(4)]
    store += [experience("carry", "fast") for _ in range(6)]
    offered = [o for o in CARRY if o.name != "fast"]
    for mode in ("structured", "hybrid"):
        s = MemorySelector(store, mode)
        chosen = s.choose("carry", offered, Cell())
        assert chosen in offered
        assert "fast" not in s.explanations[-1]["evidence"]


def test_memory_never_moves_to_an_option_that_ended_unsafe() -> None:
    store = [experience("carry", "brisk", success=False) for _ in range(4)]
    unsafe = []
    for _ in range(5):
        e = experience("carry", "fast", time_s=90.0)
        unsafe.append(replace(e, dropped=True, episode_category="unsafe_stop"))
    for mode in ("structured", "hybrid"):
        s = MemorySelector(store + unsafe, mode)
        assert s.choose("carry", CARRY, Cell()).name != "fast"


def test_memory_selectors_do_not_change_their_experience() -> None:
    store = [experience("carry", "brisk", success=False) for _ in range(3)]
    store += [experience("carry", "validated") for _ in range(4)]
    before = [e.to_entry().payload for e in store]
    s = MemorySelector(store, "hybrid")
    s.choose("carry", CARRY, Cell())
    assert [e.to_entry().payload for e in store] == before
