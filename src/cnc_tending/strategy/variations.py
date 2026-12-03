"""Controlled physical variations of the workpiece (Phase 6C item 08).

Four properties vary between episodes, reproducibly from the episode seed
(or set explicitly by an experiment):

- **mass** (0.2-1.2 kg: the light parts of the earlier phases up to about
  a solid aluminium part of this size; the 20 N gripper could not hold a
  2 kg part in the item 01 probe);
- **centre of mass** offset in the part frame (up to 40 % of the half-size
  horizontally and 20 % vertically: an internal pocket or insert);
- **friction** coefficient of the part's surfaces (0.3-1.0: oily to dry);
- **starting yaw** on the input tray (up to 8 degrees either way).

Mass, friction and yaw are compiled into the model through the workcell
configuration. The centre of mass is compiled in as the part body's
explicit inertial frame (``build_model(com_offset_m=...)``); it is a
fixed property of the part for the whole episode, not a force. None of
these values is available to any
controller: the strategy context (``StrategyCell.context``) exposes only
the part's model, observed pose and measured grasp. With
``PhysicalVariation.none()`` the model is identical to the unvaried one.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

import mujoco
import numpy as np

from cnc_tending.environment.builder import build_model
from cnc_tending.environment.configuration import WorkcellConfig
from cnc_tending.environment.io import load_config
from cnc_tending.environment.reset import reset
from cnc_tending.strategy.cell import Selector, StrategyCell, new_strategy_cell

VARIATIONS_VERSION = "variations/2"
PART_BODY = "raw_workpiece"
MASS_KG = (0.2, 1.2)
FRICTION = (0.3, 1.0)
COM_FRACTION_XY = 0.4
COM_FRACTION_Z = 0.2
YAW_DEG = 8.0
SALT = 6_0003
FIXTURE_OFFSET_M = 0.01       # vise placed up to 10 mm off in x and y
JAW_FRICTION = (0.5, 1.0)
FIXTURE_SALT = 6_0019


@dataclass(frozen=True)
class PhysicalVariation:
    mass_kg: float | None = None           # None: the part's configured value
    friction: float | None = None
    com_offset_m: tuple[float, float, float] = (0.0, 0.0, 0.0)
    yaw_deg: float = 0.0
    # Fixture (insertion experiments, item 19): the vise's placement on the
    # table and its jaw friction. The placement is measurable (the cell
    # plans to the vise where it is); the jaw friction is hidden.
    fixture_offset_m: tuple[float, float] = (0.0, 0.0)
    jaw_friction: float | None = None

    @classmethod
    def none(cls) -> PhysicalVariation:
        return cls()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PhysicalVariation:
        values = dict(data)
        values["com_offset_m"] = tuple(values.get("com_offset_m", (0.0, 0.0, 0.0)))
        values["fixture_offset_m"] = tuple(values.get("fixture_offset_m", (0.0, 0.0)))
        return cls(**values)


def sample(seed: int, dims_m: tuple[float, float, float]) -> PhysicalVariation:
    """The variation of one episode, reproducible from its seed."""
    rng = np.random.default_rng([SALT, seed])
    half = np.asarray(dims_m, dtype=float) / 2
    com = (rng.uniform(-1, 1) * COM_FRACTION_XY * half[0],
           rng.uniform(-1, 1) * COM_FRACTION_XY * half[1],
           rng.uniform(-1, 1) * COM_FRACTION_Z * half[2])
    return PhysicalVariation(round(float(rng.uniform(*MASS_KG)), 4),
                             round(float(rng.uniform(*FRICTION)), 4),
                             tuple(round(float(v), 5) for v in com),  # type: ignore[arg-type]
                             round(float(rng.uniform(-YAW_DEG, YAW_DEG)), 3))


def with_fixture(variation: PhysicalVariation, seed: int) -> PhysicalVariation:
    """``variation`` plus a fixture variation drawn from its own stream of
    the seed, so the part's sampled properties do not change."""
    rng = np.random.default_rng([FIXTURE_SALT, seed])
    offset = tuple(round(float(v), 5) for v in rng.uniform(
        -FIXTURE_OFFSET_M, FIXTURE_OFFSET_M, 2))
    return replace(variation, fixture_offset_m=offset,  # type: ignore[arg-type]
                   jaw_friction=round(float(rng.uniform(*JAW_FRICTION)), 4))


def _yawed(quaternion: tuple[float, float, float, float],
           yaw_deg: float) -> tuple[float, float, float, float]:
    half = math.radians(yaw_deg) / 2
    turn = np.array((math.cos(half), 0.0, 0.0, math.sin(half)))
    out = np.zeros(4)
    mujoco.mju_mulQuat(out, turn, np.asarray(quaternion, dtype=float))
    out /= np.linalg.norm(out)
    return (float(out[0]), float(out[1]), float(out[2]), float(out[3]))


def configure(config: WorkcellConfig, variation: PhysicalVariation) -> WorkcellConfig:
    workpiece = config.workpiece
    if variation.mass_kg is not None:
        workpiece = replace(workpiece, mass_kg=variation.mass_kg)
    if variation.friction is not None:
        workpiece = replace(workpiece, friction=variation.friction)
    if variation.yaw_deg:
        workpiece = replace(workpiece, initial_quaternion=_yawed(
            workpiece.initial_quaternion, variation.yaw_deg))
    fixture = config.fixture
    if any(variation.fixture_offset_m):
        fixture = replace(fixture, offset_m=tuple(  # type: ignore[arg-type]
            a + b for a, b in zip(fixture.offset_m, variation.fixture_offset_m,
                                  strict=True)))
    if variation.jaw_friction is not None:
        fixture = replace(fixture, jaw_friction=variation.jaw_friction)
    return replace(config, workpiece=workpiece, fixture=fixture)


def check(config: WorkcellConfig, variation: PhysicalVariation) -> None:
    half = np.asarray(config.workpiece.dimensions_m, dtype=float) / 2
    if np.any(np.abs(variation.com_offset_m) > half):
        raise ValueError("centre of mass outside the part")


def build(config: WorkcellConfig, variation: PhysicalVariation
          ) -> tuple[mujoco.MjModel, mujoco.MjData]:
    """Model and reset data for one varied episode."""
    check(config, variation)
    offset = variation.com_offset_m if any(variation.com_offset_m) else None
    model = build_model(configure(config, variation), com_offset_m=offset)
    data = mujoco.MjData(model)
    reset(model, data)
    return model, data


def build_part(part: str, seed: int, variation: PhysicalVariation,
               experiments: Path = Path("experiments")
               ) -> tuple[mujoco.MjModel, mujoco.MjData]:
    config = replace(load_config(experiments / f"{part}.json"), seed=seed)
    return build(config, variation)


def designed_rotation(part: str, experiments: Path = Path("experiments")
                      ) -> np.ndarray:
    """The part's designed orientation: the configured one, before any
    starting-yaw variation."""
    matrix = np.zeros(9)
    quaternion = load_config(experiments / f"{part}.json").workpiece.initial_quaternion
    mujoco.mju_quat2Mat(matrix, np.asarray(quaternion, dtype=float))
    return matrix.reshape(3, 3)


def varied_cell(part: str, seed: int, variation: PhysicalVariation,
                selector: Selector | None = None,
                experiments: Path = Path("experiments")) -> StrategyCell:
    """A strategy cell for one varied episode.

    ``CncCell`` takes the orientation the part has when the cell starts as
    the one to seat it in. A starting-yaw variation turns the part on the
    tray, not the design, so the cell is given the designed orientation
    (Phase 6C fix 08b: grip-compare-1 seated turned parts turned)."""
    model, data = build_part(part, seed, variation, experiments)
    cell = new_strategy_cell(model, data, selector=selector)
    cell.expected_rotation = designed_rotation(part, experiments)
    return cell
