"""Collision and clearance validation on a private copy of the model.

The checker owns a deep copy of the compiled model with an enlarged geom
margin, so MuJoCo's narrow phase reports every relevant pair closer than the
margin together with its signed distance (negative = penetration). It only
runs kinematics and collision detection; the live model and data are never
modified, and no dynamics are stepped.

Pairs are categorised as robot self-collision, robot-to-workcell, robot to an
unheld workpiece, and held workpiece to workcell. Allowed pairs are explicit
and matched by geom or body name.
"""

from __future__ import annotations

import copy
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from enum import StrEnum

import mujoco
import numpy as np

from cnc_tending.robot.franka import ARM_JOINTS, TCP_SITE
from cnc_tending.robot.kinematics import FloatArray, Pose

ROBOT_ROOT = "link0"
WORKPIECE_BODY = "raw_workpiece"
FINGER_BODIES = ("left_finger", "right_finger")
DEFAULT_MARGIN_M = 0.05


class PairCategory(StrEnum):
    SELF = "self"
    ENVIRONMENT = "environment"
    WORKPIECE = "workpiece"
    HELD_OBJECT = "held_object"


@dataclass(frozen=True)
class ProximityPair:
    category: PairCategory
    first: str
    second: str
    distance_m: float


@dataclass(frozen=True)
class CollisionReport:
    pairs: tuple[ProximityPair, ...]
    margin_m: float

    @property
    def collision_free(self) -> bool:
        return all(pair.distance_m >= 0.0 for pair in self.pairs)

    @property
    def min_clearance_m(self) -> float:
        """Smallest signed distance; the margin when nothing is within it."""
        return min((p.distance_m for p in self.pairs), default=self.margin_m)

    @property
    def closest(self) -> ProximityPair | None:
        return min(self.pairs, key=lambda p: p.distance_m, default=None)

    def clear(self, clearance_m: float) -> bool:
        return self.collision_free and self.min_clearance_m >= clearance_m


@dataclass(frozen=True)
class HeldObject:
    """The workpiece rigidly attached to the TCP at ``tcp_from_object``."""

    tcp_from_object: Pose


@dataclass(frozen=True)
class AllowedPairs:
    """Unordered (name, name) pairs; a name matches a geom or its body."""

    pairs: frozenset[frozenset[str]] = field(default_factory=frozenset)

    @classmethod
    def of(cls, *pairs: tuple[str, str]) -> AllowedPairs:
        return cls(frozenset(frozenset(pair) for pair in pairs))

    def union(self, other: AllowedPairs) -> AllowedPairs:
        return AllowedPairs(self.pairs | other.pairs)

    def allows(self, names_a: Iterable[str], names_b: Iterable[str]) -> bool:
        return any(frozenset((a, b)) in self.pairs
                   for a in names_a for b in names_b)


# Closed fingers touch each other by design.
DEFAULT_ALLOWED = AllowedPairs.of(FINGER_BODIES)


class CollisionChecker:
    def __init__(self, model: mujoco.MjModel, margin_m: float = DEFAULT_MARGIN_M,
                 allowed: AllowedPairs = DEFAULT_ALLOWED) -> None:
        self.model = copy.deepcopy(model)
        collidable = (self.model.geom_contype | self.model.geom_conaffinity) > 0
        # MuJoCo adds the two geom margins of a pair.
        self.model.geom_margin[collidable] = margin_m / 2
        self.data = mujoco.MjData(self.model)
        self.margin_m = margin_m
        self.allowed = allowed
        root = self.model.body(ROBOT_ROOT).id
        self.robot_bodies = frozenset(
            b for b in range(self.model.nbody) if self._descends(b, root))
        self.workpiece_body = self.model.body(WORKPIECE_BODY).id
        self.finger_bodies = frozenset(self.model.body(n).id for n in FINGER_BODIES)
        joints = [self.model.joint(n) for n in ARM_JOINTS]
        self._arm_qpos = np.array([j.qposadr[0] for j in joints])
        self._fingers = [self.model.joint(n).qposadr[0]
                         for n in ("finger_joint1", "finger_joint2")]
        self._free = self.model.joint("workpiece_free").qposadr[0]
        self._tcp = self.model.site(TCP_SITE).id
        self._scene = self.data.qpos.copy()

    def _descends(self, body: int, root: int) -> bool:
        while body != 0:
            if body == root:
                return True
            body = int(self.model.body_parentid[body])
        return False

    def set_scene(self, qpos: Sequence[float] | FloatArray) -> None:
        """Copy door, jaw, finger and workpiece positions from a live state."""
        self._scene = np.array(qpos, dtype=float, copy=True)

    def _names(self, geom: int) -> tuple[str, str]:
        return (self.model.geom(geom).name,
                self.model.body(self.model.geom_bodyid[geom]).name)

    def _category(self, b1: int, b2: int, held: bool) -> PairCategory | None:
        robot1, robot2 = b1 in self.robot_bodies, b2 in self.robot_bodies
        part1, part2 = b1 == self.workpiece_body, b2 == self.workpiece_body
        if robot1 and robot2:
            return PairCategory.SELF
        if (robot1 and part2) or (robot2 and part1):
            if held and (b1 in self.finger_bodies or b2 in self.finger_bodies):
                return None  # the grasp itself
            return PairCategory.HELD_OBJECT if held else PairCategory.WORKPIECE
        if robot1 or robot2:
            return PairCategory.ENVIRONMENT
        if held and (part1 or part2):
            return PairCategory.HELD_OBJECT
        return None

    def check(self, q: Sequence[float] | FloatArray, *,
              held: HeldObject | None = None,
              finger_opening_m: float | None = None,
              allowed: AllowedPairs | None = None) -> CollisionReport:
        data = self.data
        data.qpos[:] = self._scene
        data.qpos[self._arm_qpos] = q
        if finger_opening_m is not None:
            data.qpos[self._fingers] = finger_opening_m
        if held is not None:
            mujoco.mj_kinematics(self.model, data)
            rotation = data.site_xmat[self._tcp].reshape(3, 3)
            position = (data.site_xpos[self._tcp]
                        + rotation @ held.tcp_from_object.position)
            quat = np.zeros(4)
            mujoco.mju_mat2Quat(
                quat, (rotation @ held.tcp_from_object.rotation).reshape(9))
            data.qpos[self._free:self._free + 3] = position
            data.qpos[self._free + 3:self._free + 7] = quat
        mujoco.mj_kinematics(self.model, data)
        mujoco.mj_collision(self.model, data)
        rules = self.allowed if allowed is None else self.allowed.union(allowed)
        candidates = sorted({(min(int(c.geom1), int(c.geom2)),
                              max(int(c.geom1), int(c.geom2)))
                             for c in data.contact[:data.ncon]})
        pairs = []
        normal = np.zeros(6)
        for g1, g2 in candidates:
            b1, b2 = int(self.model.geom_bodyid[g1]), int(self.model.geom_bodyid[g2])
            category = self._category(b1, b2, held is not None)
            if category is None:
                continue
            names1, names2 = self._names(g1), self._names(g2)
            if rules.allows(names1, names2):
                continue
            label1 = names1[0] or f"{names1[1]}[{g1}]"
            label2 = names2[0] or f"{names2[1]}[{g2}]"
            # Contact points only nominate pairs: their distances can exceed
            # the true minimum by millimetres (box-mesh), so use the exact
            # signed distance between the two convex geoms.
            distance = mujoco.mj_geomDistance(self.model, data, g1, g2,
                                              self.margin_m, normal)
            if distance < self.margin_m:
                pairs.append(ProximityPair(category, label1, label2, float(distance)))
        pairs.sort(key=lambda p: p.distance_m)
        return CollisionReport(tuple(pairs), self.margin_m)
