"""Validated action-parameter grids (shared by all v2 recovery policies).

Only parameters that the shared primitives already accept as values can
be explored without changing a primitive:

- ``raise_m`` (raised re-entry over an unknown obstacle): v1 offers 5 and
  10 cm. v2 adds 7.5 cm, inside the validated range; the primitive plans
  the raised path with the normal collision checks, so an infeasible
  height fails safely and is reported.

Grasp orientation, carry speed and approach waypoints are computed inside
the shared primitives from the current observation; exposing them would
need new or changed primitives (a separate engineering decision, which
would also have to be given to every policy). No force, speed or
acceleration limit is raised.
"""

from __future__ import annotations

from collections.abc import Sequence

from cnc_tending.recovery.actions import RecoveryAction as A
from cnc_tending.recovery.context import RecoveryContext
from cnc_tending.recovery.policy import Proposal
from cnc_tending.recovery.reactive import ReactivePolicy

RAISE_M_V2: tuple[float, ...] = (0.05, 0.075, 0.10)
PARAMETER_BOUNDS_V2 = {"raise_m": (min(RAISE_M_V2), max(RAISE_M_V2))}


def reroute(raise_m: float) -> Proposal:
    return Proposal(A.REPLAN, f"approach blocked: re-enter {raise_m * 100:.1f} cm "
                    "higher", {"mode": "reroute", "raise_m": raise_m})


def with_raise_grid(context: RecoveryContext, proposals: Sequence[Proposal],
                    grid: tuple[float, ...] = RAISE_M_V2) -> list[Proposal]:
    """The proposals with the re-entry heights replaced by the v2 grid
    (ascending, before any other replan), each subject to the v1 repeat
    limits for its own variant."""
    proposals = list(proposals)
    reroutes = [p for p in proposals if p.action is A.REPLAN
                and p.parameters.get("mode") == "reroute"]
    if not reroutes:
        return proposals
    first = proposals.index(reroutes[0])
    rest = [p for p in proposals if p not in reroutes]
    heights = [reroute(h) for h in grid]
    allowed = [p for p in heights if ReactivePolicy._allowed(p, context)]
    return rest[:first] + allowed + rest[first:]
