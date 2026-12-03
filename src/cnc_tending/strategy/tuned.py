"""A conventional selector tuned on the development comparisons (item 24b).

``TunedConventionalSelector`` is reactive-v3 with one fixed rule changed,
found in the development insertion comparison (insertion-compare-1,
``docs/PHASE6C_INSERTION.md``): **always insert in stages**. Staged
insertion seated every billet and irregular part the first time (8 / 8,
against 3 / 8 for the nominal insertion), was never worse on completion or
safety for those shapes, and made no difference on cylinders except one.
The rule uses no measurement and no record of earlier episodes; an
engineer reading the development results would set it as the default.

The development grip and carry comparisons did not support any other
fixed change. The fast carry saved about 9 s where it held but slipped on
every cylinder and on 1 in 4 billets and irregular parts, at a cost of
35-50 s or the episode, so on expected time it is not better than brisk.

reactive-v3 (``AdaptiveConventionalSelector``) is not changed. This
selector exists so that the strongest conventional controller the
development data supports is compared with memory.
"""

from __future__ import annotations

from typing import Any

from cnc_tending.strategy.conventional import AdaptiveConventionalSelector

TUNED_VERSION = "conventional-tuned/1"


class TunedConventionalSelector(AdaptiveConventionalSelector):
    name = "conventional-tuned"

    def insertion_kind(self, context: dict[str, Any]) -> str:
        return "staged"
