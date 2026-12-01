"""Acquisition recovery: reobservation and orientation-aware grasping."""

import math

from failure_helpers import armed, cell

from cnc_tending.failures.severity import Severity
from cnc_tending.failures.taxonomy import FailureId
from cnc_tending.recovery.grasp import estimate_part, reobserve
from cnc_tending.recovery.results import ActionStatus


def test_reobservation_measures_the_part_where_it_actually_is() -> None:
    nominal = estimate_part(cell())
    c, injector, _ = armed(FailureId.F02, Severity.MEDIUM)
    result = reobserve(c, "acquire_workpiece")
    assert result.status is ActionStatus.VERIFIED
    assert math.isclose(math.degrees(result.measurements["yaw_rad"]
                                     - nominal.yaw_rad), 15.0, abs_tol=0.1)
    assert estimate_part(c).supports == ("input_tray",)
    injector.finish()
