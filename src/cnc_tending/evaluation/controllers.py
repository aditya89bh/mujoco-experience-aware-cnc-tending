"""The five Phase 7 controllers, by exact version (item 02).

Each controller is a cell, a strategy selector, a recovery handler and,
for the memory selectors, a read-only experience store. There are no
aliases: every name here is the exact identifier used in Phase 6C.

- ``fixed``: the original ``CncCell`` with its validated nominal actions
  and no recovery (the Phase 5 ``fixed`` controller); no selector, no store.
- ``tuned-v3``: ``StrategyCell`` with ``TunedConventionalSelector`` and
  ``reactive-v2`` recovery.
- ``memory-structured-v3`` / ``memory-hybrid-v3``: ``StrategyCell`` with
  ``MemorySelector`` (structured / hybrid) reading the population store
  read-only, and ``reactive-v2`` recovery.
- ``memory-disabled-v3``: the same ``MemorySelector`` with retrieval off,
  no store, ``reactive-v2`` recovery.

``fixed`` is the original nominal cycle without recovery. It uses the
plain cell, not the strategy cell with a nominal selector. The strategy
cell would offer a yaw-aligned grip when the centred grip is invalid,
which the original cycle never does.

The memory selectors fall back to ``reactive-v3`` (the adaptive
conventional selector). ``memory-disabled-v3`` must reproduce
``reactive-v3``, which is not one of the five. ``memory-hybrid-v3``
retrieves exactly as structured does: same features, scales and
cut-off. Only where an option has evidence from fewer than 3 similar
independent configurations does it add the same-shape experiences of
that option's exact parameters from dissimilar contexts, at a fixed
weight of 0.3 (``memory.v3.selector``). It is not the Phase 6 or 6B
hybrid, which combined structured and embedding-style similarity over
recovery experiences.
"""

from __future__ import annotations

from dataclasses import dataclass

STORE_PATH = "docs/data/phase6c_store_population_1.sqlite"
PRIMARY = ("memory-hybrid-v3", "tuned-v3")


@dataclass(frozen=True)
class ControllerSpec:
    name: str
    cell: str                 # "plain" (CncCell) or "strategy" (StrategyCell)
    selector: str             # strategy or memory selector name; "" for plain
    recovery: str             # recovery.controller mode
    store: str = ""           # read-only strategy store (memory with retrieval)


CONTROLLERS: dict[str, ControllerSpec] = {c.name: c for c in (
    ControllerSpec("fixed", "plain", "", "fixed"),
    ControllerSpec("tuned-v3", "strategy", "tuned-v3", "reactive-v2"),
    ControllerSpec("memory-structured-v3", "strategy", "memory-structured-v3",
                   "reactive-v2", STORE_PATH),
    ControllerSpec("memory-hybrid-v3", "strategy", "memory-hybrid-v3",
                   "reactive-v2", STORE_PATH),
    ControllerSpec("memory-disabled-v3", "strategy", "memory-disabled-v3",
                   "reactive-v2"),
)}
RECOVERY_ENABLED = tuple(n for n, c in CONTROLLERS.items() if c.recovery != "fixed")


def spec(name: str) -> ControllerSpec:
    try:
        return CONTROLLERS[name]
    except KeyError:
        raise ValueError(f"not a Phase 7 controller: {name!r} "
                         f"(one of {sorted(CONTROLLERS)})") from None
