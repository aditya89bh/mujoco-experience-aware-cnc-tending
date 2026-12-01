"""Physical safety context, eligibility and safe stopping for recovery."""

import mujoco
import pytest
from failure_helpers import cell, load

from cnc_tending.recovery.actions import RecoveryAction as A
from cnc_tending.recovery.context import EpisodeHistory, RecoveryContext, build_context
from cnc_tending.recovery.eligibility import eligibility
from cnc_tending.recovery.policy import Proposal
from cnc_tending.recovery.safety import PartControl, SafetyContext, safety_context


def test_safety_context_of_an_idle_cell() -> None:
    c = cell()
    s = safety_context(c)
    assert s.part_control is PartControl.SUPPORTED and s.part_under_control
    assert s.part_supports == ("input_tray",)
    assert s.door_closed and not s.door_open and s.machine_state == "idle"
    assert s.robot_clear_of_machine and s.robot_contacts == ()
    assert not s.machining and not s.machine_fault


def test_safety_context_while_holding_inside_the_machine() -> None:
    c = cell()
    results = load(c, (), until="enter_machine")
    assert all(r.ok for r in results)
    s = safety_context(c)
    assert s.part_control is PartControl.HELD and s.holding
    assert s.door_open and s.robot_in_machine  # the hand is inside the enclosure


def test_a_part_with_no_grasp_and_no_support_is_loose() -> None:
    c = cell()
    adr = c.model.joint("workpiece_free").qposadr[0]
    c.data.qpos[adr:adr + 3] = (-0.1, -0.35, 0.50)  # test setup: on the bare table
    mujoco.mj_forward(c.model, c.data)
    for _ in range(300):
        c.robot.arm.step()
    s = safety_context(c)
    assert s.part_control is PartControl.LOOSE and not s.part_under_control


def _safety(**changes: object) -> SafetyContext:
    base: dict[str, object] = dict(
        time_s=0.0, arm_q=(0.0,) * 7, tcp_position_m=(0.0, 0.0, 0.0),
        part_control=PartControl.SUPPORTED, part_supports=("input_tray",),
        part_position_m=(0.0, 0.0, 0.0), machine_state="idle", door_position_m=0.0,
        door_open=False, door_closed=True, vise_state="open", seated=False,
        robot_in_machine=(),
        robot_contacts=())
    return SafetyContext(**{**base, **changes})  # type: ignore[arg-type]


@pytest.fixture(scope="module")
def context() -> RecoveryContext:
    return build_context(cell(), "acquire_workpiece", "x", (), EpisodeHistory(), 3,
                         30.0)


def _check(action: A, safety: SafetyContext, context: RecoveryContext,
           **parameters: str) -> tuple[str, ...]:
    return eligibility(Proposal(action, "test", dict(parameters)), safety,
                       context).reasons


def test_grasp_retry_needs_a_supported_part(context: RecoveryContext) -> None:
    assert _check(A.RETRY_GRASP, _safety(), context) == ()
    assert _check(A.RETRY_GRASP, _safety(part_control=PartControl.LOOSE,
                                         part_supports=()), context)
    # Fingers on the part while it still rests on the tray: a retry may start.
    assert _check(A.RETRY_GRASP, _safety(part_control=PartControl.HELD), context) == ()
    assert _check(A.RETRY_GRASP, _safety(part_control=PartControl.HELD,
                                         part_supports=()), context)


def test_nothing_moves_while_machining_but_sensing_and_stopping(
        context: RecoveryContext) -> None:
    running = _safety(machine_state="machining", door_closed=True)
    for action in (A.RETRACT, A.RETRY_GRASP, A.RESEAT, A.RETRY_DOOR):
        assert any("machining" in r for r in _check(action, running, context,
                                                    direction="open"))
    for action in (A.REOBSERVE, A.WAIT_AND_REASSESS, A.SAFE_STOP, A.ESCALATE):
        assert _check(action, running, context) == ()


def test_budgets_bound_everything_except_stopping(context: RecoveryContext) -> None:
    spent = RecoveryContext(context.stage, "", (), context.observation, (), 0, 0.0)
    assert "recovery attempt budget exhausted" in _check(A.REOBSERVE, _safety(), spent)
    assert _check(A.ESCALATE, _safety(), spent) == ()
    assert _check(A.SAFE_STOP, _safety(), spent) == ()


def test_machine_actions_follow_the_machine_transition_table(
        context: RecoveryContext) -> None:
    on_fixture = _safety(part_supports=("fixture_base",), machine_state="loaded",
                         door_open=True, door_closed=False)
    assert _check(A.RETRY_CLAMP, on_fixture, context) == ()
    assert any("no legal machine transition" in r for r in _check(
        A.RETRY_CLAMP, _safety(part_supports=("fixture_base",),
                               machine_state="machining_complete"), context))
    assert _check(A.RETRY_DOOR, _safety(), context, direction="open") == ()
    assert _check(A.RETRY_DOOR, _safety(), context, direction="sideways")
