"""Canonical failure identifiers, categories and descriptions.

The category separates what kind of perturbation a scenario is from whether
it actually causes a failure in a given episode: a controller may tolerate
an environmental variation or a disturbance, and that outcome is recorded
as such rather than forced into a failure.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class FailureId(StrEnum):
    F01 = "F01"
    F02 = "F02"
    F03 = "F03"
    F04 = "F04"
    F05 = "F05"
    F06 = "F06"
    F07 = "F07"
    F08 = "F08"
    F09 = "F09"
    F10 = "F10"
    F11 = "F11"
    F12 = "F12"
    F13 = "F13"
    F14 = "F14"
    F15 = "F15"
    F16 = "F16"


class FailureCategory(StrEnum):
    ENVIRONMENTAL_VARIATION = "environmental_variation"  # different but valid setup
    PHYSICAL_DISTURBANCE = "physical_disturbance"  # transient external physics
    MANIPULATION_FAILURE = "manipulation_failure"  # handling the part goes wrong
    MACHINE_FAULT = "machine_fault"  # CNC machine or fixture malfunction


@dataclass(frozen=True)
class FailureInfo:
    id: FailureId
    name: str
    category: FailureCategory
    description: str


def _info(fid: FailureId, name: str, category: FailureCategory,
          description: str) -> FailureInfo:
    return FailureInfo(fid, name, category, description)


E, D, M, X = (FailureCategory.ENVIRONMENTAL_VARIATION,
              FailureCategory.PHYSICAL_DISTURBANCE,
              FailureCategory.MANIPULATION_FAILURE, FailureCategory.MACHINE_FAULT)

TAXONOMY: dict[FailureId, FailureInfo] = {info.id: info for info in (
    _info(FailureId.F01, "Unexpected workpiece position", E,
          "The raw part starts displaced on the input tray."),
    _info(FailureId.F02, "Unexpected workpiece orientation", E,
          "The raw part starts rotated about the vertical axis."),
    _info(FailureId.F03, "Input tray position variation", E,
          "The input tray, with its part, is displaced on the table."),
    _info(FailureId.F04, "Fixture position offset", E,
          "The vise is displaced from the position the controller expects."),
    _info(FailureId.F05, "Missed grasp", M,
          "The part is knocked aside while the gripper descends to grasp it."),
    _info(FailureId.F06, "Workpiece slippage during transportation", M,
          "A load on the held part makes it slip in the grasp while carried."),
    _info(FailureId.F07, "Reduced contact friction", E,
          "The part's surface friction is lower than nominal (e.g. coolant film)."),
    _info(FailureId.F08, "Obstructed fixture approach", D,
          "An unexpected object blocks the path into the machine."),
    _info(FailureId.F09, "Incomplete workpiece seating", M,
          "Debris on the fixture base prevents the part from seating flat."),
    _info(FailureId.F10, "Incorrect workpiece orientation in fixture", M,
          "The held part is twisted in the hand before insertion."),
    _info(FailureId.F11, "Insufficient clamping force", X,
          "The vise delivers less force than commanded (e.g. pressure loss)."),
    _info(FailureId.F12, "Workpiece displacement during clamping", D,
          "A lateral load pushes the part while the vise closes."),
    _info(FailureId.F13, "CNC door obstruction", D,
          "An object blocks the sliding door's travel."),
    _info(FailureId.F14, "External physical disturbance", D,
          "A bounded external force acts on a chosen body."),
    _info(FailureId.F15, "Machine not ready", X,
          "The machine reports a readiness fault and refuses to load."),
    _info(FailureId.F16, "Interrupted machine operation", X,
          "The machining cycle is interrupted by a machine fault."),
)}


def describe(fid: FailureId | str) -> FailureInfo:
    """Look up a scenario's description; raises ValueError for unknown IDs."""
    try:
        return TAXONOMY[FailureId(fid)]
    except ValueError as error:
        raise ValueError(f"unknown failure identifier {fid!r}") from error
