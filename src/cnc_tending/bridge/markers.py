"""Describe the MuJoCo scene as markers attached to body frames.

``scene`` returns, for every visible geom (geom group below 3: the
Menagerie Panda keeps its collision meshes in group 3), a plain
description that a middleware adapter turns into a visualization marker:
the body frame it is attached to, its pose in that frame, its shape and
size, its colour, and for a mesh its triangles. Because markers are fixed
to body frames, they are sent once and move with the published frames.
No ROS import.
"""

from __future__ import annotations

from dataclasses import dataclass

import mujoco
import numpy as np

SPHERE, CAPSULE, ELLIPSOID, CYLINDER, BOX, MESH = (
    mujoco.mjtGeom.mjGEOM_SPHERE, mujoco.mjtGeom.mjGEOM_CAPSULE,
    mujoco.mjtGeom.mjGEOM_ELLIPSOID, mujoco.mjtGeom.mjGEOM_CYLINDER,
    mujoco.mjtGeom.mjGEOM_BOX, mujoco.mjtGeom.mjGEOM_MESH)
VISIBLE_GROUPS = 3


@dataclass(frozen=True)
class Marker:
    id: int
    name: str
    frame: str
    shape: str                       # sphere, cylinder, cube or mesh
    position: tuple[float, float, float]
    quaternion: tuple[float, float, float, float]   # w, x, y, z
    scale: tuple[float, float, float]
    rgba: tuple[float, float, float, float]
    triangles: tuple[tuple[float, float, float], ...] = ()  # 3 points each


def _rgba(model: mujoco.MjModel, g: int) -> tuple[float, float, float, float]:
    matid = int(model.geom_matid[g])
    rgba = model.mat_rgba[matid] if matid >= 0 else model.geom_rgba[g]
    return (float(rgba[0]), float(rgba[1]), float(rgba[2]), float(rgba[3]))


Point = tuple[float, float, float]


def _triangles(model: mujoco.MjModel, mesh: int) -> tuple[Point, ...]:
    v0, nv = int(model.mesh_vertadr[mesh]), int(model.mesh_vertnum[mesh])
    f0, nf = int(model.mesh_faceadr[mesh]), int(model.mesh_facenum[mesh])
    verts = np.asarray(model.mesh_vert[v0:v0 + nv], dtype=float)
    faces = np.asarray(model.mesh_face[f0:f0 + nf], dtype=int)
    return tuple((float(p[0]), float(p[1]), float(p[2])) for p in verts[faces.ravel()])


def scene(model: mujoco.MjModel) -> list[Marker]:
    out = []
    for g in range(model.ngeom):
        if model.geom_group[g] >= VISIBLE_GROUPS:
            continue
        rgba = _rgba(model, g)
        if rgba[3] <= 0:
            continue
        kind, size = int(model.geom_type[g]), model.geom_size[g]
        body = int(model.geom_bodyid[g])
        frame = model.body(body).name or "world"
        triangles: tuple[tuple[float, float, float], ...] = ()
        if kind == BOX:
            shape, scale = "cube", (2 * size[0], 2 * size[1], 2 * size[2])
        elif kind == SPHERE:
            shape, scale = "sphere", (2 * size[0],) * 3
        elif kind == ELLIPSOID:
            shape, scale = "sphere", (2 * size[0], 2 * size[1], 2 * size[2])
        elif kind in (CYLINDER, CAPSULE):      # a capsule is drawn as its cylinder
            shape, scale = "cylinder", (2 * size[0], 2 * size[0], 2 * size[1])
        elif kind == MESH:
            shape, scale = "mesh", (1.0, 1.0, 1.0)
            triangles = _triangles(model, int(model.geom_dataid[g]))
        else:                                  # planes and height fields: skipped
            continue
        p, q = model.geom_pos[g], model.geom_quat[g]
        out.append(Marker(
            g, model.geom(g).name or f"geom{g}", frame,
            shape, (float(p[0]), float(p[1]), float(p[2])),
            (float(q[0]), float(q[1]), float(q[2]), float(q[3])),
            (float(scale[0]), float(scale[1]), float(scale[2])), rgba, triangles))
    return out
