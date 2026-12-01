"""Acquisition recovery: reobservation and orientation-aware grasping."""

import math
from dataclasses import replace

import mujoco
import numpy as np
from failure_helpers import armed, cell

from cnc_tending.failures.severity import Severity
from cnc_tending.failures.taxonomy import FailureId
from cnc_tending.recovery.grasp import (
    TriedGrasp,
    _check,
    estimate_part,
    grasp_candidates,
    grasp_yaw_offset,
    oriented_grasp_rotations,
    reobserve,
    retry_grasp,
    verify_grasp_hold,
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


def test_missed_grasp_recovery_with_a_new_grasp() -> None:
    # A failed fixed-grasp attempt on a billet yawed 15 degrees (F02
    # medium), then recovery: clear, reobserve and grasp with a new
    # validated candidate turned to the part.
    c, injector, hooks = armed(FailureId.F02, Severity.MEDIUM)
    first = c.acquire()
    assert not all(r.ok for r in first)
    tried: list[TriedGrasp] = []
    result = retry_grasp(c, "acquire_workpiece", tried)
    assert result.status is ActionStatus.VERIFIED, result.reason
    assert result.resume_stage == "verify_grasp" and len(tried) == 1
    assert c.robot.gripper.contact().both and not c.robot.touching("input_tray")
    assert abs(math.degrees(result.measurements["yaw_offset_rad"])) > 5.0
    injector.finish()


def test_a_part_knocked_onto_its_side_is_not_grasped_for_seating() -> None:
    c = cell()
    adr = c.model.joint("workpiece_free").qposadr[0]
    # Test setup: the billet lies on a side face (90 deg about x) on the tray.
    c.data.qpos[adr + 3:adr + 7] = (math.cos(math.pi / 4), math.sin(math.pi / 4),
                                    0.0, 0.0)
    mujoco.mj_forward(c.model, c.data)
    for _ in range(300):
        c.robot.arm.step()
    candidates = grasp_candidates(c, estimate_part(c))
    assert all(any("not upright" in r for r in k.reasons) for k in candidates)
    result = retry_grasp(c, "acquire_workpiece", [])
    assert result.status is ActionStatus.ATTEMPTED
    assert "no untried valid grasp" in result.reason


def test_a_retry_never_repeats_a_failed_grasp_on_an_unmoved_part() -> None:
    c = cell()
    estimate = estimate_part(c)
    position = np.asarray(estimate.position_m)
    every = [TriedGrasp(k.rotation, position)
             for k in grasp_candidates(c, estimate) if k.valid]
    result = retry_grasp(c, "acquire_workpiece", every)
    assert result.status is ActionStatus.ATTEMPTED
    assert "no untried valid grasp" in result.reason


def test_grasp_hold_verification_measures_contact_width_lift_and_slip() -> None:
    c = cell()
    assert all(r.ok for r in c.acquire())
    good = verify_grasp_hold(c, 0.07)
    assert good.ok, good.problems
    assert good.measurements["hold_slip_m"] < 0.001
    wrong_width = verify_grasp_hold(c, 0.06)
    assert any("separation" in p for p in wrong_width.problems)
    c.robot.gripper.open()  # let go: no longer a grasp
    released = verify_grasp_hold(c, 0.07)
    assert "part not touched by both fingers" in released.problems
