"""Acquisition recovery: reobservation and orientation-aware grasping."""

import math
from dataclasses import replace

import numpy as np
from failure_helpers import armed, cell

from cnc_tending.failures.severity import Severity
from cnc_tending.failures.taxonomy import FailureId
from cnc_tending.recovery.grasp import (
    _check,
    estimate_part,
    grasp_candidates,
    grasp_yaw_offset,
    oriented_grasp_rotations,
    reobserve,
)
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


def test_grasp_yaw_offset_respects_each_parts_symmetry() -> None:
    for part, yaw, expected in (("billet", 15.0, 15.0), ("billet", 80.0, -10.0),
                                ("billet", 45.0, 45.0), ("irregular", 40.0, 40.0)):
        c = cell(part)
        nominal = estimate_part(c)
        moved = replace(nominal, yaw_rad=nominal.yaw_rad + math.radians(yaw))
        assert math.isclose(math.degrees(grasp_yaw_offset(c, moved)), expected,
                            abs_tol=1e-6), (part, yaw)
    c = cell("cylinder")
    moved = replace(estimate_part(c), yaw_rad=1.0)
    assert grasp_yaw_offset(c, moved) == 0.0


def test_an_oriented_grasp_acquires_a_yawed_billet() -> None:
    # F02 broke the fixed grasp at every severity (Phase 4). Turning the
    # same tilted grasp to the observed yaw acquires the part.
    for severity in (Severity.MEDIUM, Severity.HIGH):
        c, injector, _ = armed(FailureId.F02, severity)
        rotations = oriented_grasp_rotations(c, estimate_part(c))
        robot = c.robot
        results = [robot.open_gripper(), robot.approach(rotations), robot.align(),
                   robot.close_and_verify(), robot.lift()]
        assert all(r.ok for r in results), (severity, [r.reason for r in results])
        injector.finish()


def test_expected_width_matches_the_nominal_check_for_an_unturned_grasp() -> None:
    c = cell("irregular")
    robot = c.robot
    robot.grasp_rotation = c.grasp_rotations[0]
    closing = abs(robot.grasp_rotation[:, 1])
    assert math.isclose(float(closing @ robot.part_extents()),
                        float(abs(robot.part_pose().rotation.T
                                  @ robot.grasp_rotation[:, 1])
                              @ np.asarray(robot.config.workpiece.dimensions_m)),
                        abs_tol=1e-12)


def test_grasp_candidates_are_validated_and_ordered() -> None:
    c, injector, _ = armed(FailureId.F02, Severity.HIGH)
    candidates = grasp_candidates(c, estimate_part(c))
    assert len(candidates) == 6  # three face pairs x two closing directions
    valid = [k for k in candidates if k.valid]
    assert valid and all(math.isclose(k.width_m, 0.07, abs_tol=1e-6) for k in valid)
    assert candidates == sorted(candidates,
                                key=lambda k: (not k.valid, abs(k.yaw_offset_rad)))
    assert all(k.reasons for k in candidates if not k.valid)
    injector.finish()


def test_an_unturned_grasp_on_a_yawed_part_is_rejected_for_face_alignment() -> None:
    c, injector, _ = armed(FailureId.F02, Severity.MEDIUM)
    candidate = _check(c, c.grasp_rotations[0], 0.0)
    assert not candidate.valid
    assert any("off the faces" in r for r in candidate.reasons)
    injector.finish()
