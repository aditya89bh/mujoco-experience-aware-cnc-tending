"""Time-parameterised arm trajectories with velocity and acceleration limits.

A trajectory is a dense sequence of joint references sampled at the control
period. Segments are rest-to-rest and use a minimum-jerk time scaling
s(tau) = 10 tau^3 - 15 tau^4 + 6 tau^5, so velocity and acceleration start and
end at zero. Each segment's duration is the shortest one that keeps every
joint within its velocity and acceleration limits (and, for Cartesian lines,
the TCP within its linear-speed limit).

Geometric validity (``validate``) is separate from physical execution
(``manipulation.execution``): a trajectory can be collision-free on paper
and still fail when the actuators track it.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from cnc_tending.robot.collision import AllowedPairs, CollisionChecker, HeldObject
from cnc_tending.robot.ik import IKSolver
from cnc_tending.robot.kinematics import ArmKinematics, FloatArray, Pose
from cnc_tending.robot.paths import PathValidation, cartesian_path, validate_path

# Franka Emika Panda datasheet joint limits.
FRANKA_MAX_VELOCITY = (2.175, 2.175, 2.175, 2.175, 2.61, 2.61, 2.61)
FRANKA_MAX_ACCELERATION = (15.0, 7.5, 10.0, 12.5, 15.0, 20.0, 20.0)
PEAK_VELOCITY_GAIN = 1.875  # max ds/dtau of the minimum-jerk profile
PEAK_ACCELERATION_GAIN = 5.7735  # max d2s/dtau2 of the minimum-jerk profile


@dataclass(frozen=True)
class MotionLimits:
    """Conservative fractions of the datasheet limits by default."""

    velocity_scale: float = 0.3
    acceleration_scale: float = 0.2
    max_tcp_speed_m_s: float = 0.5
    max_tcp_acceleration_m_s2: float = 2.0
    min_segment_s: float = 0.2

    @property
    def velocity(self) -> FloatArray:
        return np.array(FRANKA_MAX_VELOCITY) * self.velocity_scale

    @property
    def acceleration(self) -> FloatArray:
        return np.array(FRANKA_MAX_ACCELERATION) * self.acceleration_scale


# Carrying a part: in the tilted grasp the part shifts in the hand roughly in
# proportion to TCP speed (8.6 mm at 0.8 m/s, 2.4 mm at 0.15 m/s).
HELD_LIMITS = MotionLimits(max_tcp_speed_m_s=0.15, max_tcp_acceleration_m_s2=0.5)


@dataclass(frozen=True)
class Trajectory:
    """Joint references q, qd, qdd at times ``times`` (seconds from start)."""

    times: FloatArray
    q: FloatArray
    qd: FloatArray
    qdd: FloatArray
    label: str

    @property
    def duration(self) -> float:
        return float(self.times[-1]) if len(self.times) else 0.0

    def then(self, other: Trajectory) -> Trajectory:
        if not np.allclose(self.q[-1], other.q[0], atol=1e-6):
            raise ValueError("trajectories are not continuous")
        return Trajectory(np.concatenate((self.times, other.times[1:] + self.duration)),
                          np.vstack((self.q, other.q[1:])),
                          np.vstack((self.qd, other.qd[1:])),
                          np.vstack((self.qdd, other.qdd[1:])),
                          f"{self.label} + {other.label}")


def _min_jerk(tau: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    s = 10 * tau**3 - 15 * tau**4 + 6 * tau**5
    ds = 30 * tau**2 - 60 * tau**3 + 30 * tau**4
    dds = 60 * tau - 180 * tau**2 + 120 * tau**3
    return s, ds, dds


def _sample(path_q: FloatArray, path_s: FloatArray, duration: float, dt: float,
            label: str) -> Trajectory:
    """Time-scale a geometric path q(s), s in [0, 1], with minimum jerk."""
    steps = max(1, math.ceil(duration / dt))
    times = np.arange(steps + 1) * (duration / steps)
    tau = times / duration
    s, ds, dds = _min_jerk(tau)
    ds /= duration
    dds /= duration**2
    q = np.column_stack([np.interp(s, path_s, path_q[:, j]) for j in range(7)])
    # Path derivatives dq/ds by finite differences on the dense geometric path.
    dq_ds = np.gradient(path_q, path_s, axis=0)
    slope = np.column_stack([np.interp(s, path_s, dq_ds[:, j]) for j in range(7)])
    d2q_ds2 = np.gradient(dq_ds, path_s, axis=0)
    curve = np.column_stack([np.interp(s, path_s, d2q_ds2[:, j]) for j in range(7)])
    qd = slope * ds[:, None]
    qdd = slope * dds[:, None] + curve * (ds**2)[:, None]
    def f64(array: np.ndarray) -> FloatArray:
        return np.asarray(array, dtype=np.float64)

    return Trajectory(f64(times), f64(q), f64(qd), f64(qdd), label)


def _duration(path_q: FloatArray, path_s: FloatArray, limits: MotionLimits,
              tcp_length_m: float = 0.0) -> float:
    dq_ds = np.abs(np.gradient(path_q, path_s, axis=0)).max(axis=0) \
        if len(path_s) > 2 else np.abs(path_q[-1] - path_q[0])
    span = np.abs(path_q[-1] - path_q[0])
    slope = np.maximum(dq_ds, span)
    t_velocity = float(np.max(PEAK_VELOCITY_GAIN * slope / limits.velocity))
    t_acceleration = float(np.max(np.sqrt(
        PEAK_ACCELERATION_GAIN * slope / limits.acceleration)))
    t_tcp = PEAK_VELOCITY_GAIN * tcp_length_m / limits.max_tcp_speed_m_s
    return max(limits.min_segment_s, t_velocity, t_acceleration, t_tcp)


def _tcp_peaks(segment: Trajectory, kin: ArmKinematics) -> tuple[float, float]:
    """Peak TCP speed and acceleration along a sampled segment."""
    tcp = np.array([kin.forward(q).position for q in segment.q])
    dt = np.diff(segment.times)
    velocity = np.diff(tcp, axis=0) / dt[:, None]
    speed = float(np.max(np.linalg.norm(velocity, axis=1), initial=0.0))
    if len(velocity) < 2:
        return speed, 0.0
    acceleration = np.diff(velocity, axis=0) / dt[1:, None]
    return speed, float(np.max(np.linalg.norm(acceleration, axis=1)))


def joint_trajectory(waypoints: Sequence[FloatArray], limits: MotionLimits,
                     dt: float, label: str = "joint",
                     kin: ArmKinematics | None = None) -> Trajectory:
    """Rest-to-rest straight joint-space segments through ``waypoints``.

    With ``kin``, each segment is also slowed until the TCP stays within the
    linear speed and acceleration limits: joint limits alone allowed TCP
    speeds of 0.8 m/s on long swings, and a held part slipped up to 8.6 mm
    in the grasp while the same grasp held still to within 0.05 mm.
    """
    if len(waypoints) < 2:
        raise ValueError("a joint trajectory needs at least two waypoints")
    result: Trajectory | None = None
    for index in range(len(waypoints) - 1):
        path = np.vstack((waypoints[index], waypoints[index + 1])).astype(float)
        path_s = np.array((0.0, 1.0))
        duration = _duration(path, path_s, limits)
        segment = _sample(path, path_s, duration, dt, f"{label}[{index}]")
        if kin is not None:
            speed, acceleration = _tcp_peaks(segment, kin)
            scale = max(1.0, speed / limits.max_tcp_speed_m_s,
                        math.sqrt(acceleration / limits.max_tcp_acceleration_m_s2))
            if scale > 1.0:  # min-jerk: speed ~ 1/T, acceleration ~ 1/T^2
                segment = _sample(path, path_s, duration * scale * 1.01, dt,
                                  f"{label}[{index}]")
        result = segment if result is None else result.then(segment)
    assert result is not None
    return result


class TrajectoryError(ValueError):
    """Raised when a trajectory cannot be generated; the message is the reason."""


def cartesian_trajectory(solver: IKSolver, start_q: FloatArray, end: Pose,
                         limits: MotionLimits, dt: float,
                         label: str = "cartesian") -> Trajectory:
    """Straight TCP line from FK(start_q) to ``end`` with a min-jerk profile."""
    path = cartesian_path(solver, start_q, end, step_m=0.002)
    if not path.solved:
        raise TrajectoryError(f"{label}: {path.reason}")
    path_q = np.array(path.configurations)
    tcp = np.array([solver.kin.forward(q).position for q in path_q])
    arc = np.concatenate(([0.0], np.cumsum(np.linalg.norm(np.diff(tcp, axis=0),
                                                          axis=1))))
    joint_arc = np.concatenate(([0.0], np.cumsum(
        np.abs(np.diff(path_q, axis=0)).max(axis=1))))
    # Parameterise by TCP arc length (by joint motion for pure rotations).
    measure = arc if arc[-1] > 1e-6 else joint_arc
    if measure[-1] <= 1e-9:
        raise TrajectoryError(f"{label}: zero-length motion")
    path_s = measure / measure[-1]
    keep = np.concatenate(([True], np.diff(path_s) > 1e-9))
    path_q, path_s = path_q[keep], path_s[keep]
    duration = _duration(path_q, path_s, limits, float(arc[-1]))
    return _sample(path_q, path_s, duration, dt, label)


@dataclass(frozen=True)
class TrajectoryCheck:
    valid: bool
    reason: str
    collision: PathValidation | None
    peak_velocity_ratio: float
    peak_acceleration_ratio: float
    min_limit_margin_rad: float


def validate(trajectory: Trajectory, checker: CollisionChecker, limits: MotionLimits,
             lower: FloatArray, upper: FloatArray, clearance_m: float = 0.01, *,
             held: HeldObject | None = None, finger_opening_m: float | None = None,
             allowed: AllowedPairs | None = None,
             resolution_rad: float = 0.01) -> TrajectoryCheck:
    """Check joint limits, dynamic limits and collisions along the samples."""
    margin = float(np.min(np.minimum(trajectory.q - lower, upper - trajectory.q)))
    velocity = float(np.max(np.abs(trajectory.qd) / limits.velocity))
    acceleration = float(np.max(np.abs(trajectory.qdd) / limits.acceleration))
    if margin < 0:
        return TrajectoryCheck(False, f"joint limit exceeded by {-margin:.4f} rad",
                               None, velocity, acceleration, margin)
    # 5 % tolerance for finite-difference derivatives of the dense path.
    if velocity > 1.05 or acceleration > 1.05:
        return TrajectoryCheck(False, f"dynamic limits exceeded (velocity "
                               f"{velocity:.2f}, acceleration {acceleration:.2f} of "
                               "limit)", None, velocity, acceleration, margin)
    # Check a sample whenever any joint has moved resolution_rad since the last.
    samples = [trajectory.q[0]]
    for q in trajectory.q[1:]:
        if np.max(np.abs(q - samples[-1])) >= resolution_rad:
            samples.append(q)
    samples.append(trajectory.q[-1])
    collision = validate_path(checker, samples, clearance_m, held=held,
                              finger_opening_m=finger_opening_m, allowed=allowed)
    return TrajectoryCheck(collision.valid, collision.reason, collision, velocity,
                           acceleration, margin)
