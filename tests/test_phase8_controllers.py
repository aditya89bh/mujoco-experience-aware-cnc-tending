import pytest

from cnc_tending.evaluation.controllers import CONTROLLERS as PHASE7
from cnc_tending.phase8 import controllers as c


def test_core_controllers_are_the_frozen_phase7_ones() -> None:
    for name in (*c.CORE, *c.REFERENCE):
        found = c.get(name)
        assert found.is_phase7 and found.base == name
        assert found.store == PHASE7[name].store
    assert c.PRIMARY == ("memory-hybrid-v3", "tuned-v3")
    assert c.get("memory-hybrid-v3").is_memory
    assert not c.get("memory-disabled-v3").is_memory


def test_variants_need_new_names_and_a_phase7_base() -> None:
    with pytest.raises(ValueError):
        c.register(c.Phase8Controller("tuned-v3", "memory-hybrid-v3"))
    with pytest.raises(ValueError):
        c.register(c.Phase8Controller("x-test", "no-such-base"))
    with pytest.raises(ValueError):
        c.get("unknown")
