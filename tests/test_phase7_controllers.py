"""Phase 7 controller registry (item 02): exact versions, no aliases."""

import pytest

from cnc_tending.evaluation.controllers import (
    CONTROLLERS,
    PRIMARY,
    RECOVERY_ENABLED,
    spec,
)
from cnc_tending.memory.v3.selector import MemorySelector
from cnc_tending.recovery.controller import controller
from cnc_tending.recovery.v2.coordinator import RecoveryControllerV2
from cnc_tending.strategy import controllers as strategy
from cnc_tending.strategy.tuned import TunedConventionalSelector


def test_exactly_the_five_controllers() -> None:
    assert list(CONTROLLERS) == ["fixed", "tuned-v3", "memory-structured-v3",
                                 "memory-hybrid-v3", "memory-disabled-v3"]
    assert PRIMARY == ("memory-hybrid-v3", "tuned-v3")
    assert set(RECOVERY_ENABLED) == set(CONTROLLERS) - {"fixed"}
    with pytest.raises(ValueError, match="not a Phase 7 controller"):
        spec("hybrid")          # no aliases


def test_names_resolve_to_the_frozen_implementations() -> None:
    assert controller(spec("fixed").recovery) is None
    for name in RECOVERY_ENABLED:
        assert isinstance(controller(spec(name).recovery), RecoveryControllerV2)
    assert isinstance(strategy.selector("tuned-v3"), TunedConventionalSelector)
    for name in ("memory-structured-v3", "memory-hybrid-v3", "memory-disabled-v3"):
        mode = name.removeprefix("memory-").removesuffix("-v3")
        assert MemorySelector([], mode).name == name
    assert spec("memory-disabled-v3").store == ""
    assert spec("memory-hybrid-v3").store == spec("memory-structured-v3").store
