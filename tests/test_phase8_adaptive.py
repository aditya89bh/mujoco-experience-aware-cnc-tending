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
    updating = registry.get(adaptive.UPDATING)
    assert online.base == "tuned-v3" and updating.base == "memory-hybrid-v3"
    assert updating.store == registry.get("memory-hybrid-v3").store
    for name in (adaptive.ONLINE, adaptive.UPDATING):
        assert name in sequences.HISTORY_SELECTORS
    frozen = len(adaptive.frozen_store())
    selector = adaptive.updating_selector([])
    assert len(selector.experiences) + selector.outdated == frozen


def test_updating_memory_grows_only_from_earlier_cycles() -> None:
    from cnc_tending.memory.v3 import store

    frozen = adaptive.frozen_store()
    payload = frozen[0].to_entry().payload
    earlier = {**_cycle(0, 0.0005), "experiences": [payload]}
    failed = {**_cycle(1, 0.0005), "exception": "LookupError: x",
              "experiences": [payload]}
    found = adaptive.earlier_experiences([earlier, failed])
    expected = store.from_payload(payload).experience_id
    assert [e.experience_id for e in found] == [expected]
    grown = adaptive.updating_selector([earlier])
    base = adaptive.updating_selector([])
    assert len(grown.experiences) + grown.outdated == len(base.experiences) \
        + base.outdated + 1
    assert len(frozen) == len(adaptive.frozen_store())       # frozen list unchanged
