"""Seeded RRT-Connect in the arm's joint space, with shortcut smoothing.

Used only when a straight joint-space move between two validated
configurations collides (for example, swinging a held part from the tray
side to the machine door sweeps the hand through the machine's walls).
States and edges are checked with ``CollisionChecker`` at a fixed joint
resolution and the requested clearance, including a held part. A seeded
generator makes the result deterministic.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from cnc_tending.robot.kinematics import FloatArray

Validity = Callable[[FloatArray], bool]


@dataclass(frozen=True)
class RRTSettings:
    step_rad: float = 0.25
    edge_resolution_rad: float = 0.02
    max_iterations: int = 4000
    goal_bias: float = 0.1
    shortcut_attempts: int = 150


def edge_valid(a: FloatArray, b: FloatArray, valid: Validity,
               resolution: float) -> bool:
    count = max(1, int(np.ceil(np.max(np.abs(b - a)) / resolution)))
    return all(valid(a + (b - a) * (i / count)) for i in range(1, count + 1))


class _Tree:
    def __init__(self, root: FloatArray) -> None:
        self.nodes = [root]
        self.parents = [-1]

    def nearest(self, q: FloatArray) -> int:
        return int(np.argmin(np.linalg.norm(np.array(self.nodes) - q, axis=1)))

    def add(self, q: FloatArray, parent: int) -> int:
        self.nodes.append(q)
        self.parents.append(parent)
        return len(self.nodes) - 1

    def path_to(self, index: int) -> list[FloatArray]:
        path = []
        while index >= 0:
            path.append(self.nodes[index])
            index = self.parents[index]
        return path[::-1]


def rrt_connect(start: FloatArray, goal: FloatArray, lower: FloatArray,
                upper: FloatArray, valid: Validity, rng: np.random.Generator,
                settings: RRTSettings | None = None) -> list[FloatArray] | None:
    """Return a collision-free waypoint path from start to goal, or None."""
    cfg = settings or RRTSettings()
    if not (valid(start) and valid(goal)):
        return None
    if edge_valid(start, goal, valid, cfg.edge_resolution_rad):
        return [start, goal]
    trees = (_Tree(start), _Tree(goal))

    def extend(tree: _Tree, target: FloatArray) -> int | None:
        near = tree.nearest(target)
        origin = tree.nodes[near]
        delta = target - origin
        distance = float(np.linalg.norm(delta))
        new = target if distance <= cfg.step_rad else origin + delta * (
            cfg.step_rad / distance)
        if edge_valid(origin, new, valid, cfg.edge_resolution_rad):
            return tree.add(new, near)
        return None

    def connect(tree: _Tree, target: FloatArray) -> int | None:
        index = None
        while True:
            added = extend(tree, target)
            if added is None:
                return index
            index = added
            if np.allclose(tree.nodes[added], target):
                return added

    for iteration in range(cfg.max_iterations):
        grow, other = (trees if iteration % 2 == 0 else trees[::-1])
        sample = (other.nodes[0] if rng.random() < cfg.goal_bias
                  else rng.uniform(lower, upper))
        added = extend(grow, sample)
        if added is None:
            continue
        joined = connect(other, grow.nodes[added])
        if joined is not None and np.allclose(other.nodes[joined], grow.nodes[added]):
            first = grow.path_to(added)
            second = other.path_to(joined)[::-1]
            path = first + second[1:]
            if grow is trees[1]:
                path = path[::-1]
            return shortcut(path, valid, rng, cfg)
    return None


def shortcut(path: list[FloatArray], valid: Validity, rng: np.random.Generator,
             settings: RRTSettings) -> list[FloatArray]:
    """Remove waypoints wherever a straight joint segment is valid."""
    path = list(path)
    for _ in range(settings.shortcut_attempts):
        if len(path) <= 2:
            break
        i, j = sorted(rng.choice(len(path), size=2, replace=False))
        if j - i < 2:
            continue
        if edge_valid(path[i], path[j], valid, settings.edge_resolution_rad):
            path = path[:i + 1] + path[j:]
    return path
