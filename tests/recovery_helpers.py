"""Shared recovery test helpers: a fixed recovery chain for fixture faults.

The reactive policy (Milestone G) chooses actions itself; this chain only
exercises the fixture recovery primitives in the order a loading failure
calls for them, with bounded attempts.
"""

from __future__ import annotations

from cnc_tending.machine.controller import MachineState
from cnc_tending.manipulation.grasping import StageResult
from cnc_tending.recovery.fixture import (
    ENTRY_RAISES_M,
    recover_clamp_displacement,
    reroute_entry,
    reseat,
)
from cnc_tending.tending.cnc import CncCell

SEATING_STEPS = ("insert", "verify_contact", "release_on_fixture", "verify_seating")


def recover_loading(c: CncCell, failed: StageResult) -> str:
    """Apply fixture recovery after a failed loading step; returns
    'recovered' (part clamped and seated) or 'unrecoverable'."""
    if failed.stage == "enter_machine":
        if not any(reroute_entry(c, "align_with_fixture", h).verified
                   for h in ENTRY_RAISES_M):
            return "unrecoverable"
        seat = [c.insert(), c.verify_contact(), c.release_on_fixture(),
                c.verify_seating()]
        if not all(s.ok for s in seat) and not any(
                reseat(c, "seat_workpiece").verified for _ in range(2)):
            return "unrecoverable"
    elif failed.stage in SEATING_STEPS or (
            failed.stage == "clamp" and c.machine.state in (
                MachineState.READY_FOR_LOADING, MachineState.LOADED)
            and not c.machine.correctly_seated()):
        if not any(reseat(c, "seat_workpiece").verified for _ in range(2)):
            return "unrecoverable"
    elif failed.stage == "clamp":
        if not any(recover_clamp_displacement(c, "clamp").verified
                   for _ in range(2)):
            return "unrecoverable"
        return "recovered" if c.clamp().ok else "unrecoverable"
    else:
        return "unrecoverable"
    return "recovered" if c.clamp().ok else "unrecoverable"
