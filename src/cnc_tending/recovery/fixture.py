"""Fixture and seating recovery.

The fixture is a known object whose pose the cell measures the same way
it measures the part: from exact simulator state, standing in for a
fixture probe. Unknown objects (an obstacle, debris) are not measured;
the controller only learns of them through contact.
"""

from __future__ import annotations

import numpy as np

from cnc_tending.environment.geometry import refit_body_bvh
from cnc_tending.fixtures.vise import (
    FIXED_JAW_GEOM,
    FIXTURE_BASE_GEOM,
    MOVABLE_JAW_GEOM,
    FixtureGeometry,
    fixture_geometry,
)
from cnc_tending.recovery.actions import RecoveryAction
from cnc_tending.recovery.results import ActionResult, ActionStatus
from cnc_tending.tending.cnc import CncCell

RECALIBRATE_M = 0.0005


def fixture_offset(old: FixtureGeometry, new: FixtureGeometry) -> np.ndarray:
    return np.array((new.centre_x - old.centre_x,
                     new.fixed_jaw_face_y - old.fixed_jaw_face_y,
                     new.base_top_z - old.base_top_z))


def recalibrate_fixture(cell: CncCell, stage: str) -> ActionResult:
    """Measure the vise and, if it is away from the cell's calibration,
    update the robot's seat targets, the machine's seating reference and
    the planning model's copy of the vise (with its collision hierarchy
    refitted). Verified when calibration and measurement agree."""
    start = float(cell.data.time)
    measured = fixture_geometry(cell.model)
    offset = fixture_offset(cell.vise, measured)
    measurements = {"offset_x_m": float(offset[0]), "offset_y_m": float(offset[1]),
                    "offset_z_m": float(offset[2])}
    if float(np.max(np.abs(offset))) > RECALIBRATE_M:
        cell.vise = measured
        cell.machine._fixture = measured
        checker = cell.robot.checker.model
        bodies = set()
        for name in (FIXTURE_BASE_GEOM, FIXED_JAW_GEOM):
            geom = cell.model.geom(name).id
            checker.geom_pos[geom] = cell.model.geom_pos[geom]
            bodies.add(int(cell.model.geom_bodyid[geom]))
        jaw = int(cell.model.geom_bodyid[cell.model.geom(MOVABLE_JAW_GEOM).id])
        checker.body_pos[jaw] = cell.model.body_pos[jaw]
        for body in bodies:
            refit_body_bvh(checker, body)
    agreed = float(np.max(np.abs(fixture_offset(cell.vise, measured)))) <= RECALIBRATE_M
    return ActionResult(RecoveryAction.REOBSERVE, stage,
                        ActionStatus.VERIFIED if agreed else ActionStatus.COMPLETED,
                        "fixture recalibrated" if np.max(np.abs(offset)) >
                        RECALIBRATE_M else "fixture as calibrated", start_s=start,
                        end_s=float(cell.data.time), measurements=measurements)
