"""Fixture and seating recovery."""

import math

import numpy as np
import pytest
from failure_helpers import armed, cell, load

from cnc_tending.failures.severity import Severity
from cnc_tending.failures.taxonomy import FailureId
from cnc_tending.machine.controller import MachineState
from cnc_tending.recovery.fixture import (
    ENTRY_RAISES_M,
    recalibrate_fixture,
    reroute_entry,
    reseat,
)
from cnc_tending.recovery.results import ActionStatus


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
