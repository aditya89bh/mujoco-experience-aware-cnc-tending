"""Damped least-squares inverse kinematics for the Panda TCP.

Each iteration solves ``dq = J^T (J J^T + lambda^2 I)^-1 e`` for the 6-D
pose error ``e`` (position; world rotation vector), adds a null-space step
toward a preferred posture, limits the step norm, and clamps to joint
limits. Several initial configurations are tried; every attempt is reported
with its residuals and a failure reason.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import StrEnum

import numpy as np

from cnc_tending.robot.kinematics import (
    HOME_POSTURE,
    ArmKinematics,
    FloatArray,
    Pose,
    orientation_error,
)


class IKStatus(StrEnum):
    CONVERGED = "converged"
    MAX_ITERATIONS = "max_iterations"
    STALLED = "stalled"


@dataclass(frozen=True)
class IKSettings:
    position_tolerance_m: float = 1e-4
    orientation_tolerance_rad: float = 1e-3
    max_iterations: int = 300
    damping: float = 0.05
    max_step_rad: float = 0.4
    nullspace_gain: float = 0.05
    stall_iterations: int = 40
    orientation_weight: float = 1.0


@dataclass(frozen=True)
class IKResult:
    status: IKStatus
    q: FloatArray
    position_error_m: float
    orientation_error_rad: float
    iterations: int
    seed_index: int
    limit_margin_rad: float

    @property
    def success(self) -> bool:
        return self.status is IKStatus.CONVERGED

    @property
    def reason(self) -> str:
        if self.success:
            return "converged"
        return (f"{self.status.value}: residual {self.position_error_m * 1e3:.2f} mm, "
                f"{self.orientation_error_rad:.4f} rad after {self.iterations} "
                "iterations")


class IKSolver:
    def __init__(self, kinematics: ArmKinematics,
                 settings: IKSettings | None = None,
                 posture: Sequence[float] | FloatArray = HOME_POSTURE) -> None:
        self.kin = kinematics
        self.settings = settings or IKSettings()
        self.posture = np.asarray(posture, dtype=float)

    def _errors(self, target: Pose, q: FloatArray) -> tuple[FloatArray, FloatArray]:
        pose = self.kin.forward(q)
        return (target.position - pose.position,
                orientation_error(target.rotation, pose.rotation))

    def solve_from(self, target: Pose, seed: Sequence[float] | FloatArray,
                   seed_index: int = 0) -> IKResult:
        cfg = self.settings
        q = np.clip(np.asarray(seed, dtype=float), self.kin.lower, self.kin.upper)
        weights = np.array([1.0] * 3 + [cfg.orientation_weight] * 3)
        best = np.inf
        since_best = 0
        status = IKStatus.MAX_ITERATIONS
        iterations = 0
        for _ in range(cfg.max_iterations):
            iterations += 1
            ep, er = self._errors(target, q)
            if (np.linalg.norm(ep) < cfg.position_tolerance_m
                    and np.linalg.norm(er) < cfg.orientation_tolerance_rad):
                status = IKStatus.CONVERGED
                break
            residual = float(np.linalg.norm(ep) + 0.1 * np.linalg.norm(er))
            if residual < best - 1e-9:
                best, since_best = residual, 0
            else:
                since_best += 1
                if since_best >= cfg.stall_iterations:
                    status = IKStatus.STALLED
                    break
            jac = self.kin.jacobian(q) * weights[:, None]
            error = np.concatenate((ep, er)) * weights
            inverse = jac.T @ np.linalg.inv(jac @ jac.T + cfg.damping**2 * np.eye(6))
            step = inverse @ error
            # Project the posture term with the exact pseudo-inverse: the
            # damped inverse is not a true null-space projector and lets the
            # posture pull leak into the task, leaving a residual.
            nullspace = np.eye(7) - np.linalg.pinv(jac) @ jac
            step += nullspace @ (cfg.nullspace_gain * (self.posture - q))
            norm = float(np.linalg.norm(step))
            if norm > cfg.max_step_rad:
                step *= cfg.max_step_rad / norm
            q = np.clip(q + step, self.kin.lower, self.kin.upper)
        ep, er = self._errors(target, q)
        margin = float(np.min(np.minimum(q - self.kin.lower, self.kin.upper - q)))
        return IKResult(status, q, float(np.linalg.norm(ep)),
                        float(np.linalg.norm(er)), iterations, seed_index, margin)

    def solve_all(self, target: Pose,
                  seeds: Iterable[Sequence[float] | FloatArray]) -> list[IKResult]:
        return [self.solve_from(target, seed, index)
                for index, seed in enumerate(seeds)]

    def seeds(self, count: int, rng: np.random.Generator) -> list[FloatArray]:
        """The preferred posture followed by uniform samples within limits."""
        samples = [self.posture.copy()]
        samples += [rng.uniform(self.kin.lower, self.kin.upper)
                    for _ in range(max(0, count - 1))]
        return samples
