"""Build the cell and recovery handler for one Phase 7 episode.

Every controller's cell is built from the same model: the part's
experiment configuration with the episode seed, the configuration's
physical variation and the designed seating orientation
(``strategy.variations.build_part`` and ``designed_rotation``). Only the
cell class differs. ``fixed`` gets the original ``CncCell``, and every
other controller gets the ``StrategyCell`` with its selector.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import mujoco
import numpy as np

from cnc_tending.evaluation.controllers import spec
from cnc_tending.recovery.controller import RecoveryController, controller
from cnc_tending.strategy.cell import Selector, new_strategy_cell
from cnc_tending.strategy.controllers import selector as strategy_selector
from cnc_tending.strategy.variations import (
    PhysicalVariation,
    build_part,
    designed_rotation,
)
from cnc_tending.tending.cnc import CncCell
from cnc_tending.tending.cycle import new_cell

MACHINING_S = 5.0
_STORES: dict[str, list[Any]] = {}


def make_selector(name: str) -> Selector | None:
    s = spec(name)
    if s.cell == "plain":
        return None
    if s.selector.startswith("memory-"):
        from cnc_tending.memory.v3 import store
        from cnc_tending.memory.v3.selector import MemorySelector

        mode = s.selector.removeprefix("memory-").removesuffix("-v3")
        if not s.store:
            return MemorySelector([], mode)
        if s.store not in _STORES:
            _STORES[s.store] = store.load(Path(s.store))
        return MemorySelector(_STORES[s.store], mode)
    return strategy_selector(s.selector)


def build_cell(name: str, part: str, seed: int, variation: PhysicalVariation,
               experiments: Path = Path("experiments")
               ) -> tuple[CncCell, RecoveryController | None]:
    s = spec(name)
    model, data = build_part(part, seed, variation, experiments)
    cell: CncCell
    if s.cell == "plain":
        cell = new_cell(model, data, MACHINING_S)
    else:
        cell = new_strategy_cell(model, data, MACHINING_S, selector=make_selector(name))
    cell.expected_rotation = designed_rotation(part, experiments)
    return cell, controller(s.recovery)


def model_digest(model: mujoco.MjModel) -> str:
    """Digest of the compiled physics: options, bodies, joints, geoms,
    actuators and their limits."""
    digest = hashlib.sha256()
    fields = ("opt.timestep", "opt.gravity", "opt.cone", "opt.noslip_iterations",
              "body_mass", "body_inertia", "body_ipos", "body_pos", "jnt_range",
              "dof_damping", "dof_armature", "geom_size", "geom_friction",
              "geom_pos", "actuator_ctrlrange", "actuator_forcerange",
              "actuator_gainprm", "actuator_biasprm", "actuator_gear")
    for name in fields:
        value: Any = model
        for part in name.split("."):
            value = getattr(value, part)
        digest.update(name.encode())
        digest.update(np.ascontiguousarray(np.asarray(value, dtype=float)).tobytes())
    return digest.hexdigest()


def initial_state(cell: CncCell) -> str:
    """Digest of the compiled model and the state the episode starts from
    (time, positions, velocities, controls, mocap poses, expected seating
    orientation). Paired episodes must share it (item 18)."""
    digest = hashlib.sha256(model_digest(cell.model).encode())
    data = cell.data
    for name in ("time", "qpos", "qvel", "act", "ctrl", "mocap_pos", "mocap_quat"):
        digest.update(name.encode())
        digest.update(np.ascontiguousarray(np.asarray(getattr(data, name),
                                                      dtype=float)).tobytes())
    digest.update(np.asarray(cell.expected_rotation, dtype=float).tobytes())
    return digest.hexdigest()
