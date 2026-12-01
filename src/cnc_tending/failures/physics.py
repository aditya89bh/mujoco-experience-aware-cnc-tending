"""Simulator operations used by failure injections.

``PhysicsOps`` is the narrow, simulator-independent interface scenarios use
(time, body forces, restorable model overrides, and setup-only initial
poses and props). ``MuJoCoPhysics`` implements it for MuJoCo with
``xfrc_applied``, a real external wrench integrated by the solver, never a
state overwrite.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

import mujoco
import numpy as np


class PhysicsOps(Protocol):
    @property
    def time_s(self) -> float: ...

    def apply_wrench(self, body: str, force: Sequence[float],
                     torque: Sequence[float] = (0.0, 0.0, 0.0)) -> None: ...

    def clear_wrench(self, body: str) -> None: ...

    def override(self, field: str, entity: str | int,
                 value: Sequence[float] | float) -> None: ...

    def restore(self) -> None: ...

    def place_free_body(self, joint: str, position: Sequence[float],
                        quaternion: Sequence[float]) -> None: ...

    def place_box(self, geom: str, position: Sequence[float],
                  half_sizes: Sequence[float]) -> None: ...


# Geom fields that change where a geom can make contact.
GEOM_EXTENT_FIELDS = frozenset({"geom_pos", "geom_size", "geom_aabb"})


class MuJoCoPhysics:
    # Model arrays a scenario may override, and the name lookup for each.
    FIELDS = {"geom_friction": "geom", "geom_pos": "geom", "geom_size": "geom",
              "geom_rbound": "geom", "geom_aabb": "geom",
              "body_pos": "body", "actuator_forcerange": "actuator"}

    def __init__(self, model: mujoco.MjModel, data: mujoco.MjData) -> None:
        self.model = model
        self.data = data
        self._saved: list[tuple[str, int, np.ndarray]] = []
        self._wrenched: set[int] = set()
        self._setup_time_s = float(data.time)

    @property
    def time_s(self) -> float:
        return float(self.data.time)

    def body_id(self, body: str) -> int:
        return int(self.model.body(body).id)

    def apply_wrench(self, body: str, force: Sequence[float],
                     torque: Sequence[float] = (0.0, 0.0, 0.0)) -> None:
        """External force (N) and torque (N m) at the body's centre of mass,
        world frame, held until cleared."""
        wrench = np.concatenate((np.asarray(force, float), np.asarray(torque, float)))
        if wrench.shape != (6,) or not np.all(np.isfinite(wrench)):
            raise ValueError("force and torque must be finite 3-vectors")
        self.data.xfrc_applied[self.body_id(body)] = wrench
        self._wrenched.add(self.body_id(body))

    def clear_wrench(self, body: str) -> None:
        self.data.xfrc_applied[self.body_id(body)] = 0.0
        self._wrenched.discard(self.body_id(body))

    def override(self, field: str, entity: str | int,
                 value: Sequence[float] | float) -> None:
        """Change one model parameter (for example a geom's friction), keeping
        the original for ``restore``. ``entity`` is a name or an index (for
        unnamed geoms such as the Panda's finger pads)."""
        if field not in self.FIELDS:
            raise ValueError(f"field {field!r} may not be overridden")
        kind = self.FIELDS[field]
        index = int(getattr(self.model, kind)(entity).id)
        array = getattr(self.model, field)
        self._saved.append((field, index, array[index].copy()))
        array[index] = value
        if field in GEOM_EXTENT_FIELDS:
            self._refit_bvh(int(self.model.geom_bodyid[index]))

    def _refit_bvh(self, body: int) -> None:
        """Recompute the body's bounding volume hierarchy after one of its
        geoms moved or changed size.

        MuJoCo compiles each body's BVH (``bvh_aabb``, in the body's
        inertial frame) once; the collision midphase prunes with it, so a
        geom moved outside its compiled node would silently stop making
        contacts. Nodes are refitted bottom-up from the geoms' current
        bounds; the tree topology is unchanged. The originals are saved for
        ``restore``.
        """
        model = self.model
        start, count = int(model.body_bvhadr[body]), int(model.body_bvhnum[body])
        flat = np.zeros(9)
        mujoco.mju_quat2Mat(flat, model.body_iquat[body])
        frame = flat.reshape(3, 3).copy()
        lower: dict[int, np.ndarray] = {}
        upper: dict[int, np.ndarray] = {}
        for node in reversed(range(start, start + count)):
            children = [start + int(c) for c in model.bvh_child[node] if c >= 0]
            if children:
                lower[node] = np.min([lower[c] for c in children], axis=0)
                upper[node] = np.max([upper[c] for c in children], axis=0)
                continue
            geom = int(model.bvh_nodeid[node])
            mujoco.mju_quat2Mat(flat, model.geom_quat[geom])
            rotation = frame.T @ flat.reshape(3, 3).copy()
            centre = (frame.T @ (model.geom_pos[geom] - model.body_ipos[body])
                      + rotation @ model.geom_aabb[geom][:3])
            half = np.abs(rotation) @ model.geom_aabb[geom][3:]
            lower[node], upper[node] = centre - half, centre + half
        for node in range(start, start + count):
            self._saved.append(("bvh_aabb", node, model.bvh_aabb[node].copy()))
            model.bvh_aabb[node] = np.concatenate(
                ((lower[node] + upper[node]) / 2, (upper[node] - lower[node]) / 2))

    def place_free_body(self, joint: str, position: Sequence[float],
                        quaternion: Sequence[float]) -> None:
        """Episode setup only: set a free body's initial pose, at rest.

        Refused once simulated time has advanced past the moment this
        interface was created (the episode start), so a scenario cannot
        teleport a part during execution.
        """
        if float(self.data.time) != self._setup_time_s:
            raise RuntimeError("direct pose changes are allowed only at episode "
                               "setup, before the first simulation step")
        free = self.model.joint(joint)
        if free.type[0] != mujoco.mjtJoint.mjJNT_FREE:
            raise ValueError(f"{joint} is not a free joint")
        quat = np.asarray(quaternion, float)
        pos = np.asarray(position, float)
        if pos.shape != (3,) or quat.shape != (4,) or not (
                np.all(np.isfinite(pos)) and np.all(np.isfinite(quat))):
            raise ValueError("position must be a 3-vector, quaternion a 4-vector")
        adr, vadr = int(free.qposadr[0]), int(free.dofadr[0])
        self.data.qpos[adr:adr + 3] = pos
        self.data.qpos[adr + 3:adr + 7] = quat / np.linalg.norm(quat)
        self.data.qvel[vadr:vadr + 6] = 0.0
        mujoco.mj_forward(self.model, self.data)

    def place_box(self, geom: str, position: Sequence[float],
                  half_sizes: Sequence[float]) -> None:
        """Episode setup only: move a static box geom (a parked prop) and set
        its size, keeping the collision bounds (bounding sphere and box)
        consistent so the broadphase cannot miss its contacts. Restorable."""
        if float(self.data.time) != self._setup_time_s:
            raise RuntimeError("props may only be placed at episode setup")
        index = int(self.model.geom(geom).id)
        if self.model.geom_type[index] != mujoco.mjtGeom.mjGEOM_BOX:
            raise ValueError(f"{geom} is not a box")
        if self.model.body_weldid[self.model.geom_bodyid[index]] != 0:
            raise ValueError(f"{geom} is not static")
        size = np.asarray(half_sizes, float)
        if size.shape != (3,) or not np.all(size > 0) or not np.all(np.isfinite(size)):
            raise ValueError("half sizes must be three positive numbers")
        self.override("geom_pos", index, tuple(position))
        self.override("geom_size", index, tuple(size))
        self.override("geom_rbound", index, float(np.linalg.norm(size)))
        self.override("geom_aabb", index, (0.0, 0.0, 0.0, *size))
        mujoco.mj_kinematics(self.model, self.data)

    def restore(self) -> None:
        """Undo every override (newest first) and clear every applied wrench.
        Safe to call more than once and after an interrupted episode."""
        while self._saved:
            field, index, original = self._saved.pop()
            getattr(self.model, field)[index] = original
        for body in self._wrenched:
            self.data.xfrc_applied[body] = 0.0
        self._wrenched.clear()
