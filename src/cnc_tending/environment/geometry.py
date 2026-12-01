"""Model geometry utilities shared by every layer."""

from __future__ import annotations

import mujoco
import numpy as np


def refit_body_bvh(model: mujoco.MjModel, body: int) -> np.ndarray:
    """Recompute a body's bounding volume hierarchy after one of its geoms
    moved or changed size, and return the previous node bounds.

    MuJoCo compiles each body's BVH (``bvh_aabb``, in the body's inertial
    frame) once, and the collision midphase prunes with it. A geom moved
    outside its compiled node would silently stop making contacts. Nodes
    are refitted bottom-up from the geoms' current bounds; the tree
    topology is unchanged.
    """
    start, count = int(model.body_bvhadr[body]), int(model.body_bvhnum[body])
    previous = np.array(model.bvh_aabb[start:start + count], dtype=float)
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
        model.bvh_aabb[node] = np.concatenate(
            ((lower[node] + upper[node]) / 2, (upper[node] - lower[node]) / 2))
    return previous
