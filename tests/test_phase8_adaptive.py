"""Items 33-34: the across-cycle controllers."""

from __future__ import annotations

from cnc_tending.phase8 import adaptive, sequences
from cnc_tending.phase8 import controllers as registry


def _cycle(n: int, slip: float, carry_ok: bool = True, dropped: bool = False) -> dict:
    return {"cycle": n, "exception": "", "dropped": dropped,
            "local": {"carry": {"success": carry_ok, "reason": ""}},
            "decisions": [{"choice": "carry", "context": {"lift_slip_m": slip}}],
            "experiences": []}


def test_carry_cap_rules() -> None:
    assert adaptive.carry_cap([])[0] is None
    assert adaptive.carry_cap([_cycle(0, 0.0005)])[0] is None
    assert adaptive.carry_cap([_cycle(0, 0.0015), _cycle(1, 0.0012)])[0] == "validated"
    assert adaptive.carry_cap([_cycle(0, 0.0005, carry_ok=False)])[0] == "careful"
    assert adaptive.carry_cap([_cycle(0, 0.0005, dropped=True)])[0] == "careful"
    # only the last WINDOW cycles count
    old = [_cycle(0, 0.0005, carry_ok=False)] + [_cycle(i, 0.0004) for i in (1, 2, 3)]
    assert adaptive.carry_cap(old)[0] is None


def test_online_selector_only_lowers_carry() -> None:
    capped = adaptive.OnlineAdaptiveSelector([_cycle(0, 0.0005, carry_ok=False)])
    assert capped.carry_level({"lift_slip_m": 0.0005}) == "careful"
    trend = adaptive.OnlineAdaptiveSelector([_cycle(0, 0.002)])
    assert trend.carry_level({"lift_slip_m": 0.0005}) == "validated"
    assert trend.carry_level({"lift_slip_m": 0.003}) == "careful"   # never raised
    plain = adaptive.OnlineAdaptiveSelector([])
    assert plain.carry_level({"lift_slip_m": 0.0005}) == "brisk"
    assert plain.insertion_kind({}) == "staged"


def test_registered_with_history() -> None:
    online = registry.get(adaptive.ONLINE)
    assert online.base == "tuned-v3"
    assert adaptive.ONLINE in sequences.HISTORY_SELECTORS
