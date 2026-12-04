"""Item 02: the Phase 8 comparison controllers.

Phase 8 compares the strongest frozen Phase 7 controllers, unchanged:

- ``tuned-v3``: the conventional baseline (reactive-v3 rules plus always
  staged insertion);
- ``memory-hybrid-v3``: the primary memory controller;
- ``memory-structured-v3``: memory with similar-context evidence only;
- ``memory-disabled-v3``: the same selector with retrieval off (it equals
  reactive-v3), which isolates the effect of stored experience from the
  code path.

The primary comparison remains ``memory-hybrid-v3`` against ``tuned-v3``.
``fixed`` (no recovery) is included only where it adds information: as a
reference for how hard a new condition is without recovery.

Phase 8 variants (other stores, memory restricted to one choice point, an
across-cycle conventional controller and an updating memory) are added by
later items as *new* names. Each names the Phase 7 controller it derives
from and states exactly what differs; the Phase 7 names always mean the
frozen Phase 7 controllers.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from cnc_tending.evaluation.controllers import CONTROLLERS as PHASE7
from cnc_tending.evaluation.controllers import STORE_PATH

PRIMARY = ("memory-hybrid-v3", "tuned-v3")
CORE = ("tuned-v3", "memory-structured-v3", "memory-hybrid-v3", "memory-disabled-v3")
REFERENCE = ("fixed",)
SECONDARY = (("memory-structured-v3", "tuned-v3"),
             ("memory-hybrid-v3", "memory-disabled-v3"),
             ("memory-structured-v3", "memory-disabled-v3"),
             ("memory-hybrid-v3", "memory-structured-v3"))


@dataclass(frozen=True)
class Phase8Controller:
    """A Phase 8 controller: a frozen Phase 7 controller plus, for a
    variant, what differs from it."""

    name: str
    base: str                        # the Phase 7 controller it runs
    store: str = ""                  # memory store read (read-only)
    choices: tuple[str, ...] = ("grip", "carry", "insertion")  # memory may act on
    note: str = ""
    extra: tuple[tuple[str, str], ...] = field(default=())

    @property
    def is_memory(self) -> bool:
        return self.base.startswith("memory-") and self.base != "memory-disabled-v3"

    @property
    def is_phase7(self) -> bool:
        return self.name == self.base


def _phase7(name: str) -> Phase8Controller:
    s = PHASE7[name]
    return Phase8Controller(name, name, s.store, note="frozen Phase 7 controller")


CONTROLLERS: dict[str, Phase8Controller] = {n: _phase7(n) for n in (*CORE, *REFERENCE)}


def register(c: Phase8Controller) -> Phase8Controller:
    if c.name in CONTROLLERS and CONTROLLERS[c.name] != c:
        raise ValueError(f"{c.name} is already a different controller")
    if c.base not in PHASE7:
        raise ValueError(f"{c.name}: base {c.base!r} is not a Phase 7 controller")
    if c.name in PHASE7 and not c.is_phase7:
        raise ValueError(f"{c.name} is a Phase 7 name; a variant needs a new name")
    CONTROLLERS[c.name] = c
    return c


# Modules that register variants, imported on first use of their prefix.
VARIANT_MODULES = {"memory-hybrid-p8-": "cnc_tending.phase8.stores",
                   "conventional-online-p8": "cnc_tending.phase8.adaptive",
                   "memory-hybrid-updating-p8": "cnc_tending.phase8.adaptive"}


def get(name: str) -> Phase8Controller:
    if name not in CONTROLLERS:
        import importlib

        for prefix, module in VARIANT_MODULES.items():
            if name.startswith(prefix):
                importlib.import_module(module)
    try:
        return CONTROLLERS[name]
    except KeyError:
        raise ValueError(f"not a Phase 8 controller: {name!r}") from None


assert CONTROLLERS["memory-hybrid-v3"].store == STORE_PATH
