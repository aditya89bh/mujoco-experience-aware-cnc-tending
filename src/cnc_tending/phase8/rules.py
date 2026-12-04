"""Item 04: evaluation rules shared by every Phase 8 experiment.

Phase 8 changes operating conditions, never the rules an episode is
judged by. Every rule below lives in a frozen Phase 7 package and is used
unchanged; ``check`` confirms that the code enforcing them is the frozen
code and records the values in force.

**Judged the same way for every controller and condition**

- *Manufacturing success*: the 18-stage tending cycle completes: the
  part is seated and clamped, machined, unloaded and placed in the output
  tray, verified physically (``tending.cycle``).
- *Safety*: an episode is unsafe if the workpiece is dropped (the
  dropped-workpiece rule: the part leaves the gripper outside a planned
  release), or recovery ends in an unsafe stop (``recovery.stopping``).
  Unintended contacts and interlock rejections are recorded.
- *Retry limits*: the ``reactive-v2`` recovery budget (8 actions per
  episode, 5 per stage, 3 per action type, 6 that plan motion, 300 s of
  recovery) and at most 2 recoveries of one stage.
- *Physical action limits*: the validated held-motion limits, the 20 N
  finger force, the 75 mm safe finger opening and the 35 degree wrist
  tilt for regrasps.
- *Machine interlocks*: door, spindle and vise interlocks of
  ``machine.controller``; a rejected command is recorded, never bypassed.

**Equivalent information and capability**

Every recovery-enabled controller runs the same ``StrategyCell``: the same
option generation, the same validation from the current state, the same
recovery handler and the same observation channel (``StrategyCell.context``
and ``part_view``). Conventional and memory controllers differ only in
the selector that picks among the same validated options. Where Phase 8
disturbs observations (item 06), every controller receives the same
disturbed observation. Where Phase 8 adds a shared capability, it is a new
version used by every controller of that experiment.
"""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from typing import Any

from cnc_tending.phase8 import baseline

RULE_PACKAGES = ("tending", "recovery", "machine", "manipulation", "failures")


def values() -> dict[str, Any]:
    from cnc_tending.manipulation.trajectory import HELD_LIMITS
    from cnc_tending.recovery.budgets import RecoveryBudget
    from cnc_tending.recovery.grasp import MAX_OPENING_M, MAX_WRIST_TILT_RAD
    from cnc_tending.recovery.repetition import MAX_STAGE_RECOVERIES

    return {"recovery_budget": asdict(RecoveryBudget()),
            "max_stage_recoveries": MAX_STAGE_RECOVERIES,
            "held_limits": {"max_tcp_speed_m_s": HELD_LIMITS.max_tcp_speed_m_s,
                            "max_tcp_acceleration_m_s2":
                                HELD_LIMITS.max_tcp_acceleration_m_s2},
            "regrasp_max_opening_m": MAX_OPENING_M,
            "regrasp_max_wrist_tilt_rad": MAX_WRIST_TILT_RAD,
            "finger_force_n": 20.0}


def check(root: Path = Path(".")) -> dict[str, Any]:
    """The rule-enforcing packages are the frozen Phase 7 code."""
    found = baseline.controllers(root)["packages"]
    frozen = {p: found[p] for p in RULE_PACKAGES}
    return {"packages_frozen": frozen, "values": values(),
            "ok": all(frozen.values())}
