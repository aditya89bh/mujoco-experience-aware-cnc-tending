"""Stage-dependent feature relevance (features/2).

Version 1 compares every feature in every situation, so the machine's
seating error, which away from the fixture measures how far the part is
from the vise, dominated grasp and transport comparisons (Phase 6B
item 04). Version 2 keeps, for each group of recovery stages, only the
features that describe the physics of that recovery:

- ``grasp`` (acquisition): part pose relative to the gripper, part
  orientation, size and tilt, finger forces, opening, width error,
  stability, measured push and slip, tracking error, robot contacts;
- ``transport`` (carrying, extraction, placing): in-hand displacement and
  relative pose, grip forces and stability, tilt, size, tracking error,
  robot contacts;
- ``fixture`` (alignment, seating, clamping): seating, relative pose,
  grasp state, tilt and yaw, size, jaw/clamp state, door, contacts;
- ``machine`` (door, readiness, machining): door, clamp force, seated,
  machining progress, robot inside.

The features themselves are those of ``memory.features`` (extracted from
the same controller-visible snapshot); v2 only selects among them, and
the v1 extraction is unchanged.
"""

from __future__ import annotations

from cnc_tending.memory.features import FeatureVector, extract
from cnc_tending.memory.snapshot import ObservationSnapshot

FEATURE_VERSION = "features/2-stage"

STAGE_GROUP = {
    "initialise": "grasp", "acquire_workpiece": "grasp", "verify_grasp": "grasp",
    "transport_to_machine": "transport", "extract": "transport",
    "place_output": "transport", "regrasp": "transport",
    "align_with_fixture": "fixture", "seat_workpiece": "fixture", "clamp": "fixture",
    "unclamp": "fixture", "withdraw": "fixture",
    "prepare_machine": "machine", "close_door": "machine", "machining": "machine",
    "verify_machining": "machine", "open_door": "machine",
    "final_verification": "machine",
}
_GRASP = ("part.rel_tcp_", "part.yaw_", "part.tilt_rad", "part.extent_", "grasp.",
          "robot.tracking_error_m", "contact.robot_contacts")
RELEVANT: dict[str, tuple[str, ...]] = {
    "grasp": _GRASP,
    "transport": ("part.rel_tcp_", "part.tilt_rad", "part.extent_", "grasp.",
                  "robot.tracking_error_m", "contact.robot_contacts"),
    "fixture": ("fixture.seating_error_m", "fixture.seated", "fixture.clamp_fraction",
                "part.rel_tcp_", "part.tilt_rad", "part.yaw_", "part.extent_",
                "part.on_fixture_base", "grasp.", "machine.door_position_m",
                "contact.robot_contacts", "robot.tracking_error_m"),
    "machine": ("machine.", "fixture.clamp_fraction", "fixture.seated"),
}


def group(stage: str) -> str:
    return STAGE_GROUP.get(stage, "fixture")


def relevant(name: str, stage: str) -> bool:
    return name.startswith(RELEVANT[group(stage)])


def select(features: FeatureVector, stage: str) -> FeatureVector:
    keep = [n for n in features.values if relevant(n, stage)]
    return FeatureVector({n: features.values[n] for n in keep},
                         {n: features.valid[n] for n in keep},
                         dict(features.categories))


def extract_v2(snapshot: ObservationSnapshot) -> FeatureVector:
    return select(extract(snapshot), snapshot.stage)
