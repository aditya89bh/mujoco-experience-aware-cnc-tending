"""Revised memory selection with fallback (Phase 6C item 28)."""

from typing import Any

from v3_helpers import CONTEXT, experience, option, outdated

from cnc_tending.memory.v3.selector import MemorySelector
from cnc_tending.strategy.conventional import AdaptiveConventionalSelector
from cnc_tending.strategy.options import options


class Cell:
    def __init__(self, **measured: Any) -> None:
        self.measured = {**CONTEXT, **measured}

    def context(self) -> dict[str, Any]:
        return dict(self.measured)


CARRY = options("carry")


def pick(selector: MemorySelector, **measured: Any) -> str:
    return selector.choose("carry", CARRY, Cell(**measured)).name


def test_without_memory_every_variant_is_the_conventional_choice() -> None:
    conventional = AdaptiveConventionalSelector().choose("carry", CARRY, Cell()).name
    assert conventional == "brisk"
    for mode in ("structured", "hybrid", "disabled"):
        s = MemorySelector([], mode)
        assert pick(s) == conventional
        assert s.explanations[-1]["changed"] is False


def test_switches_when_the_conventional_choice_fails_in_similar_contexts() -> None:
    store = [experience("carry", "brisk", success=False) for _ in range(3)]
    store += [experience("carry", "validated") for _ in range(4)]
    s = MemorySelector(store, "structured")
    assert pick(s) == "validated"
    assert "more reliable" in s.explanations[-1]["reason"]
    # The control with memory disabled keeps the conventional choice.
    assert pick(MemorySelector(store, "disabled")) == "brisk"


def test_does_not_switch_on_thin_dissimilar_or_outdated_evidence() -> None:
    thin = [experience("carry", "brisk", success=False) for _ in range(3)]
    thin += [experience("carry", "validated") for _ in range(2)]        # 2 configs
    assert pick(MemorySelector(thin, "structured")) == "brisk"
    far = [experience("carry", "brisk", success=False, lift_slip_m=0.004)
           for _ in range(3)]
    far += [experience("carry", "validated", lift_slip_m=0.004) for _ in range(4)]
    assert pick(MemorySelector(far, "structured")) == "brisk"
    old = [outdated(experience("carry", "brisk", success=False)) for _ in range(3)]
    old += [outdated(experience("carry", "validated")) for _ in range(4)]
    s = MemorySelector(old, "structured")
    assert pick(s) == "brisk" and s.outdated == 7


def test_hybrid_borrows_same_shape_evidence_where_local_evidence_is_scarce() -> None:
    far = [experience("carry", "brisk", success=False, lift_slip_m=0.004)
           for _ in range(6)]
    far += [experience("carry", "validated", lift_slip_m=0.004) for _ in range(12)]
    assert pick(MemorySelector(far, "structured")) == "brisk"
    assert pick(MemorySelector(far, "hybrid")) == "validated"


def test_faster_option_only_at_no_loss_of_success() -> None:
    store = [experience("carry", "brisk", time_s=112.0) for _ in range(4)]
    store += [experience("carry", "fast", time_s=104.0) for _ in range(4)]
    s = MemorySelector(store, "structured")
    assert pick(s) == "fast" and "faster" in s.explanations[-1]["reason"]
    risky = store[:4] + [experience("carry", "fast", time_s=104.0,
                                    success=i < 3) for i in range(4)]
    assert pick(MemorySelector(risky, "structured")) == "brisk"
    assert option("carry", "fast").parameters.speed_m_s == 0.25


def test_time_rule_is_not_blocked_by_failures_no_carry_affects() -> None:
    # Half the episodes fail later in the cycle for both options alike.
    store = [experience("carry", "brisk", time_s=104.0, completed=i % 2 == 0)
             for i in range(6)]
    store += [experience("carry", "fast", time_s=95.0, completed=i % 2 == 0)
              for i in range(6)]
    s = MemorySelector(store, "structured")
    assert pick(s) == "fast" and "faster" in s.explanations[-1]["reason"]
    # ...but not when the faster option's own step fails more often.
    worse = store[:6] + [experience("carry", "fast", time_s=95.0,
                                    success=i % 3 != 0, completed=i % 2 == 0)
                         for i in range(6)]
    assert pick(MemorySelector(worse, "structured")) == "brisk"
