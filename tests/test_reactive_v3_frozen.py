"""reactive-v3 is frozen before the Phase 6C pilot (item 24).

reactive-v3 is the conventional baseline the v3 memory selectors are
compared with: the strategy cell (option generation, validation, safety
checks, choice points) plus the adaptive conventional selector, with the
frozen reactive-v2 recovery. Every memory selector uses the same cell, so
the comparison cannot drift while the strategy sources match this digest.
If any of it must change, version it (reactive-v4) and re-run the pilot.
reactive-v1 and reactive-v2 stay frozen by their own tests.

Item 24b added ``tuned.py`` and its registry entry. The files reactive-v3
executes (everything but ``controllers.py`` and ``tuned.py``) still match
the item 24 digest (``REACTIVE_V3_SOURCE_SHA256``), so reactive-v3 is
unchanged; ``STRATEGY_SOURCE_SHA256`` now freezes the whole package with
the tuned selector, before the population run and the pilot.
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
    "724dd9d534fa67999287c6a96a293ef3fedf8d112284ec5256b6cf79137b0b5b")
# Item 24 (commit 5ed7bbf), without controllers.py and tuned.py.
REACTIVE_V3_SOURCE_SHA256 = (
    "135a084f236bca59033362c882726ec6329f4cf7a4f2f6a789614d502122064d")


def strategy_source_digest(exclude: tuple[str, ...] = ("__init__.py",)) -> str:
    digest = hashlib.sha256()
    for path in sorted(Path(strategy.__file__).parent.glob("*.py")):
        if path.name in exclude:
            continue
        digest.update(path.name.encode())
        digest.update(path.read_bytes().replace(b"\r\n", b"\n"))
    return digest.hexdigest()


def test_strategy_source_is_frozen() -> None:
    assert strategy_source_digest() == STRATEGY_SOURCE_SHA256


def test_reactive_v3_sources_unchanged_since_item_24() -> None:
    assert strategy_source_digest(("__init__.py", "controllers.py", "tuned.py")) \
        == REACTIVE_V3_SOURCE_SHA256


def test_reactive_v3_is_the_adaptive_conventional_selector_on_reactive_v2() -> None:
    assert controllers.BASELINE_V3 == "reactive-v3"
    assert isinstance(controllers.selector("reactive-v3"), AdaptiveConventionalSelector)
    assert CONVENTIONAL_VERSION == "conventional/1"
    assert controllers.RECOVERY == "reactive-v2"
    handler = controller(controllers.RECOVERY)
    assert isinstance(handler.coordinator, RecoveryCoordinatorV2)  # type: ignore[union-attr]
    assert set(controllers.SELECTORS) == {"nominal-v3", "conventional-v3",
                                          "reactive-v3", "tuned-v3"}


def test_tuned_differs_from_reactive_v3_only_at_insertion() -> None:
    from cnc_tending.strategy.tuned import TunedConventionalSelector

    tuned, base = TunedConventionalSelector(), AdaptiveConventionalSelector()
    for context in ({"part_tilt_rad": 0.0}, {"part_tilt_rad": 0.1},
                    {"grasp_closures": 2}):
        assert tuned.insertion_kind(context) == "staged"
    for slip in (0.0005, 0.0015, 0.003, float("nan")):
        context = {"lift_slip_m": slip, "finger_force_n": 40.0, "grasp_closures": 1}
        assert tuned.carry_level(context) == base.carry_level(context)
