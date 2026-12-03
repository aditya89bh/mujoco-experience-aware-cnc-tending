"""Named Phase 6C controllers: a strategy selector plus shared recovery.

Every controller runs the same ``StrategyCell`` (same option generation,
validation and safety checks) with the frozen ``reactive-v2`` recovery.
They differ only in the selector that picks among the validated options:

- ``nominal-v3``: always the validated nominal option (behaves exactly as
  the fixed cycle with reactive-v2 recovery);
- ``conventional-v3``: the conventional rules from current measurements
  (``strategy.conventional.ConventionalSelector``);
- ``reactive-v3``: the conventional rules with in-episode adaptation
  (``AdaptiveConventionalSelector``); frozen as the Phase 6C conventional
  baseline (item 24). reactive-v1 and reactive-v2 are unchanged;
- ``tuned-v3``: reactive-v3 with the fixed rule the development
  comparisons support (always staged insertion,
  ``strategy.tuned.TunedConventionalSelector``; item 24b).

Memory selectors (``memory.v3``) are added by name with their store.
"""

from __future__ import annotations

from collections.abc import Callable

from cnc_tending.strategy.cell import NominalSelector, Selector
from cnc_tending.strategy.conventional import (
    AdaptiveConventionalSelector,
    ConventionalSelector,
)
from cnc_tending.strategy.tuned import TunedConventionalSelector

RECOVERY = "reactive-v2"
BASELINE_V3 = "reactive-v3"

SELECTORS: dict[str, Callable[[], Selector]] = {
    "nominal-v3": NominalSelector,
    "conventional-v3": ConventionalSelector,
    BASELINE_V3: AdaptiveConventionalSelector,
    "tuned-v3": TunedConventionalSelector,
}


def selector(name: str) -> Selector:
    """A fresh selector for one episode."""
    try:
        return SELECTORS[name]()
    except KeyError:
        raise ValueError(f"unknown strategy controller {name!r}") from None
