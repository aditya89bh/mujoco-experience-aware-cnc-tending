"""Fixture and seating recovery."""

import math

import numpy as np
import pytest
from failure_helpers import armed, cell, load

from cnc_tending.failures.severity import Severity
from cnc_tending.failures.taxonomy import FailureId
from cnc_tending.machine.controller import InterlockError, MachineState
from cnc_tending.recovery.fixture import (
    ENTRY_RAISES_M,
    recalibrate_fixture,
    recover_clamp_displacement,
    reorient_seat_target,
    reroute_entry,
    reseat,
)
from cnc_tending.recovery.grasp import estimate_part, grasp_candidates, retry_grasp
from cnc_tending.recovery.results import ActionStatus
from cnc_tending.recovery.transport import carry_rotation, replan_transport


def test_a_fixture_as_calibrated_is_left_alone() -> None:
    c = cell()
    before = c.vise
    result = recalibrate_fixture(c, "seat_workpiece")
    assert result.status is ActionStatus.VERIFIED and c.vise == before
    assert result.reason == "fixture as calibrated"


@pytest.mark.parametrize("severity", [Severity.MEDIUM, Severity.HIGH])
def test_a_moved_vise_is_measured_and_loading_succeeds(severity: Severity) -> None:
    c, injector, hooks = armed(FailureId.F04, severity, direction_deg=0.0)
    result = recalibrate_fixture(c, "seat_workpiece")
    shift = {Severity.MEDIUM: 0.006, Severity.HIGH: 0.015}[severity]
    assert result.status is ActionStatus.VERIFIED
    assert math.isclose(result.measurements["offset_x_m"], shift, abs_tol=1e-9)
    assert c.machine._fixture == c.vise
    checker = c.robot.checker.model
    base = c.model.geom("fixture_base").id
    assert np.array_equal(checker.geom_pos[base], c.model.geom_pos[base])
    results = load(c, hooks)
    assert all(r.ok for r in results), [r.reason for r in results if not r.ok]
    assert c.machine.state is MachineState.CLAMPED
    injector.finish()


def test_a_blocked_entry_is_rerouted_over_the_obstacle() -> None:
    c, injector, hooks = armed(FailureId.F08, Severity.HIGH)
    results = load(c, hooks, until="enter_machine")
    assert not results[-1].ok and "fault_obstacle" in results[-1].reason
    outcome = None
    for raise_m in ENTRY_RAISES_M:
        outcome = reroute_entry(c, "align_with_fixture", raise_m)
        if outcome.verified:
            break
    assert outcome is not None and outcome.status is ActionStatus.VERIFIED, \
        outcome.reason if outcome else ""
    assert outcome.resume_stage == "seat_workpiece"
    # The obstacle is still there, untouched by recovery.
    geom = c.model.geom("fault_obstacle").id
    assert c.data.geom_xpos[geom][2] > 0.4
    rest = [c.insert(), c.verify_contact(), c.release_on_fixture(),
            c.verify_seating(), c.clamp()]
    assert all(r.ok for r in rest), [r.reason for r in rest if not r.ok]
    injector.finish()


def test_a_part_released_yawed_is_regrasped_and_reseated() -> None:
    # F10 high: a 1.5 N m twist during insertion leaves the billet yawed
    # 3.8 deg in the open vise and seating verification fails.
    c, injector, hooks = armed(FailureId.F10, Severity.HIGH)
    results = load(c, hooks)
    assert results[-1].stage == "verify_seating" and not results[-1].ok
    first = reseat(c, "seat_workpiece")
    # The first reseat passes the robot's check but not the machine's own
    # (2.8 mm against the jaw face), so it is not verified; a second
    # attempt converges.
    assert first.status is ActionStatus.COMPLETED and "machine" in first.reason
    result = reseat(c, "seat_workpiece")
    assert result.status is ActionStatus.VERIFIED, result.reason
    assert result.resume_stage == "clamp"
    assert c.machine.correctly_seated()
    assert result.measurements["yaw_rad"] <= c.tolerance.yaw_rad
    assert c.clamp().ok
    injector.finish()


def test_a_held_part_stopped_by_a_moved_vise_is_reseated() -> None:
    # F04 medium: the vise is 6 mm from its calibration and insertion is
    # stopped with the part in the hand; reseating measures the vise first.
    c, injector, hooks = armed(FailureId.F04, Severity.MEDIUM)
    results = load(c, hooks)
    assert results[-1].stage == "insert" and not results[-1].ok
    result = reseat(c, "seat_workpiece")
    assert result.status is ActionStatus.VERIFIED, result.reason
    assert c.clamp().ok
    injector.finish()


def test_debris_under_the_seat_defeats_reseating() -> None:
    # F09: debris stays under the seat (recovery does not remove it), so
    # reseating touches it again and is not verified.
    c, injector, hooks = armed(FailureId.F09, Severity.MEDIUM)
    results = load(c, hooks)
    assert results[-1].stage == "insert" and "fault_debris" in results[-1].reason
    result = reseat(c, "seat_workpiece")
    assert result.status is ActionStatus.COMPLETED
    assert "fault_debris" in result.reason
    injector.finish()


def test_a_yawed_billet_regrasped_turned_is_carried_and_seated_squarely() -> None:
    # F02 high: the billet lies 45 deg yawed. The recovered grasp is turned
    # 45 deg; the carry turns the wrist back to the nominal orientation (the
    # part stays 45 deg in the hand), and the seat target is recalculated
    # so the part is seated square to the jaws.
    c, injector, hooks = armed(FailureId.F02, Severity.HIGH)
    assert c.open_for_loading().ok
    assert retry_grasp(c, "acquire_workpiece", []).verified
    carried = replan_transport(c, "transport_to_machine")
    assert carried.verified, carried.reason
    assert c.robot.move_linear(c.above_seat(carry_rotation(c)), "enter_machine").ok
    rest = [c.insert(), c.verify_contact(), c.release_on_fixture(),
            c.verify_seating()]
    assert all(s.ok for s in rest), [s.reason for s in rest if not s.ok]
    assert c.machine.correctly_seated() and c.clamp().ok
    injector.finish()


def test_a_billet_held_across_its_other_faces_cannot_be_loaded() -> None:
    # A limitation of this cell, measured: grasping across the billet's
    # other face pair holds it with the hand turned so that no symmetric
    # seat orientation leaves a reachable path out of the vise.
    c = cell()
    assert c.open_for_loading().ok
    robot = c.robot
    assert robot.open_gripper().ok
    others = [k for k in grasp_candidates(c, estimate_part(c))
              if k.valid and abs(abs(k.yaw_offset_rad) - math.pi / 2) < 1e-6]
    assert any(robot.approach([k.rotation]).ok for k in others)
    steps = [robot.align(), robot.close_and_verify(), robot.lift()]
    assert all(s.ok for s in steps), [s.reason for s in steps if not s.ok]
    carried = replan_transport(c, "transport_to_machine")
    assert not carried.verified and "planning" in carried.reason


def test_the_irregular_part_keeps_its_designed_seat_orientation() -> None:
    c = cell("irregular")
    assert all(r.ok for r in c.acquire())
    designed = c.expected_rotation.copy()
    turn = reorient_seat_target(c, "seat_workpiece")
    assert turn.measurements["turn_rad"] == 0.0
    assert np.array_equal(c.expected_rotation, designed)


def test_a_part_pushed_out_of_tolerance_while_clamping_is_reseated() -> None:
    # F12 medium: a 2 N push as the vise closes clamps the billet 5 mm out
    # of tolerance and the machine faults. Recovery grasps it, the machine
    # opens the vise once it measures the grasp, and the part is reseated.
    c, injector, hooks = armed(FailureId.F12, Severity.MEDIUM)
    results = load(c, hooks)
    assert results[-1].stage == "clamp" and not results[-1].ok
    assert c.machine.state is MachineState.FAULT
    result = recover_clamp_displacement(c, "clamp")
    assert result.status is ActionStatus.VERIFIED, result.reason
    assert c.machine.state is MachineState.READY_FOR_LOADING
    assert result.resume_stage == "clamp" and c.clamp().ok
    injector.finish()


def test_the_machine_releases_a_clamp_only_for_a_measured_grasp() -> None:
    c, injector, hooks = armed(FailureId.F12, Severity.MEDIUM)
    load(c, hooks)
    with pytest.raises(InterlockError, match="grasp"):
        c.machine.release_for_reseat()  # the robot is not holding the part
    assert c.machine.state is MachineState.FAULT
    injector.finish()
