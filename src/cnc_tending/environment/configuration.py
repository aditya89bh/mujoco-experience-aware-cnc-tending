"""Validated, immutable scene configuration in SI units."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from enum import StrEnum
from numbers import Real


def _finite(values: tuple[object, ...], label: str) -> None:
    if any(isinstance(v, bool) or not isinstance(v, Real)
           or not math.isfinite(v) for v in values):
        raise ValueError(f"{label} must contain finite numbers")


class WorkpieceShape(StrEnum):
    BILLET = "billet"
    CYLINDER = "cylinder"
    IRREGULAR = "irregular"


class Solver(StrEnum):
    NEWTON = "Newton"
    CG = "CG"


class Material(StrEnum):
    ALUMINIUM = "aluminium"
    STEEL = "steel"
    POLYMER = "polymer"


@dataclass(frozen=True)
class WorkpieceConfig:
    shape: WorkpieceShape = WorkpieceShape.BILLET
    dimensions_m: tuple[float, float, float] = (0.07, 0.07, 0.07)
    mass_kg: float = 0.25
    friction: float = 0.8
    initial_position_m: tuple[float, float, float] = (-0.48, -0.18, 0.475)
    initial_quaternion: tuple[float, float, float, float] = (1, 0, 0, 0)
    material: Material = Material.ALUMINIUM

    def __post_init__(self) -> None:
        numbers = (*self.dimensions_m, self.mass_kg, self.friction,
                   *self.initial_position_m, *self.initial_quaternion)
        _finite(numbers, "workpiece values")
        if any(v <= 0 for v in self.dimensions_m) or self.mass_kg <= 0:
            raise ValueError("dimensions and mass must be positive")
        if self.friction <= 0:
            raise ValueError("friction must be positive")
        if not isinstance(self.shape, WorkpieceShape):
            raise ValueError("unknown workpiece shape")
        if not isinstance(self.material, Material):
            raise ValueError("unknown workpiece material")
        if self.shape is WorkpieceShape.CYLINDER and not math.isclose(
            self.dimensions_m[0], self.dimensions_m[1], rel_tol=1e-6
        ):
            raise ValueError("cylinder diameter must match in x and y")
        norm = math.sqrt(sum(v * v for v in self.initial_quaternion))
        if not 0.999 <= norm <= 1.001:
            raise ValueError("orientation quaternion must be normalized")


@dataclass(frozen=True)
class FixtureConfig:
    """Vise placement and clamp behaviour.

    ``clamp_force_n`` is the actuator force limit; the jaw servo saturates at
    this value once a part blocks it, so the measured jaw contact force equals
    it at rest. ``jaw_closing_speed_m_s`` sets the free-travel speed through
    jaw damping (damping = force / speed), which prevents the jaw from striking
    the part at high speed.
    """

    offset_m: tuple[float, float] = (0.0, 0.0)
    jaw_friction: float = 0.8
    clamp_force_n: float = 200.0
    jaw_closing_speed_m_s: float = 0.02

    def __post_init__(self) -> None:
        _finite((*self.offset_m, self.jaw_friction, self.clamp_force_n,
                 self.jaw_closing_speed_m_s), "fixture values")
        if not 50.0 <= self.clamp_force_n <= 500.0:
            raise ValueError("clamp force outside validated range [50, 500] N")
        if not 0.005 <= self.jaw_closing_speed_m_s <= 0.1:
            raise ValueError("jaw closing speed outside [0.005, 0.1] m/s")
        if any(abs(v) > 0.03 for v in self.offset_m):
            raise ValueError("fixture offset exceeds validated range")
        if self.jaw_friction <= 0:
            raise ValueError("jaw friction must be positive")


@dataclass(frozen=True)
class GripperConfig:
    """Parallel-gripper squeeze model replacing the Menagerie tendon servo.

    ``force_n`` is the normal force each finger applies to a blocked part
    (the Menagerie servo gave 1.5-1.75 N). The validated range is limited
    by contact stability on the 15 g fingers, not by the real Franka Hand.
    """

    force_n: float = 20.0
    closing_speed_m_s: float = 0.05

    def __post_init__(self) -> None:
        _finite((self.force_n, self.closing_speed_m_s), "gripper values")
        if not 15.0 <= self.force_n <= 25.0:
            raise ValueError("gripper force outside validated range [15, 25] N")
        if not 0.01 <= self.closing_speed_m_s <= 0.1:
            raise ValueError("finger closing speed outside [0.01, 0.1] m/s")


@dataclass(frozen=True)
class WorkcellConfig:
    workpiece: WorkpieceConfig = field(default_factory=WorkpieceConfig)
    fixture: FixtureConfig = field(default_factory=FixtureConfig)
    gripper: GripperConfig = field(default_factory=GripperConfig)
    robot_base_m: tuple[float, float, float] = (-0.25, -0.42, 0.41)
    timestep_s: float = 0.002
    solver: Solver = Solver.NEWTON
    seed: int = 0
    spawn_jitter_m: float = 0.0
    noslip_iterations: int = 10

    def __post_init__(self) -> None:
        _finite((*self.robot_base_m, self.timestep_s, self.spawn_jitter_m),
                "workcell values")
        if not 0.0005 <= self.timestep_s <= 0.005:
            raise ValueError("timestep outside supported range")
        if not 0 <= self.spawn_jitter_m <= 0.02:
            raise ValueError("spawn jitter outside tray range")
        if isinstance(self.seed, bool) or not isinstance(self.seed, int):
            raise ValueError("seed must be an integer")
        if self.seed < 0:
            raise ValueError("seed must be non-negative")
        if (isinstance(self.noslip_iterations, bool)
                or not isinstance(self.noslip_iterations, int)
                or not 0 <= self.noslip_iterations <= 100):
            raise ValueError("noslip_iterations must be an integer in [0, 100]")
        if not isinstance(self.solver, Solver):
            raise ValueError("unknown solver")
        x, y, z = self.robot_base_m
        if not (-0.4 <= x <= -0.1 and -0.48 <= y <= -0.35 and 0.40 <= z <= 0.45):
            raise ValueError("robot base outside validated mounting region")
