"""reactive-v3 is frozen before the Phase 6C pilot (item 24).

reactive-v3 is the conventional baseline the v3 memory selectors are
compared with: the strategy cell (option generation, validation, safety
checks, choice points) plus the adaptive conventional selector, with the
frozen reactive-v2 recovery. Every memory selector uses the same cell, so
the comparison cannot drift while the strategy sources match this digest.
If any of it must change, version it (reactive-v4) and re-run the pilot.
reactive-v1 and reactive-v2 stay frozen by their own tests.
"""

import hashlib
from pathlib import Path

from cnc_tending import strategy
from cnc_tending.recovery.controller import controller
from cnc_tending.recovery.v2.coordinator import RecoveryCoordinatorV2
from cnc_tending.strategy import controllers
from cnc_tending.strategy.conventional import (
    CONVENTIONAL_VERSION,
    AdaptiveConventionalSelector,
)

STRATEGY_SOURCE_SHA256 = (
    "2659fb280925dafedb64d35ce5fab7389e39144edaa7bba7f84d31170abc8093")


def strategy_source_digest() -> str:
    digest = hashlib.sha256()
    for path in sorted(Path(strategy.__file__).parent.glob("*.py")):
        if path.name == "__init__.py":
            continue
        digest.update(path.name.encode())
        digest.update(path.read_bytes().replace(b"\r\n", b"\n"))
    return digest.hexdigest()


def test_strategy_source_is_frozen() -> None:
    assert strategy_source_digest() == STRATEGY_SOURCE_SHA256


def test_reactive_v3_is_the_adaptive_conventional_selector_on_reactive_v2() -> None:
    assert controllers.BASELINE_V3 == "reactive-v3"
    assert isinstance(controllers.selector("reactive-v3"), AdaptiveConventionalSelector)
    assert CONVENTIONAL_VERSION == "conventional/1"
    assert controllers.RECOVERY == "reactive-v2"
    handler = controller(controllers.RECOVERY)
    assert isinstance(handler.coordinator, RecoveryCoordinatorV2)  # type: ignore[union-attr]
    assert set(controllers.SELECTORS) == {"nominal-v3", "conventional-v3",
                                          "reactive-v3"}
