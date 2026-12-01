"""Physical safety context, eligibility and safe stopping for recovery."""

import mujoco
from failure_helpers import cell, load

from cnc_tending.recovery.safety import PartControl, safety_context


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
