"""Physical execution of arm trajectories through the Panda position actuators.

Each control step sets the arm actuator targets and advances the simulation
with ``mj_step``; joint positions are never written. To track a moving
reference with stiff-but-finite position servos, the target includes an
inverse-dynamics feedforward computed on a scratch ``MjData``:

    ctrl = q_ref + (tau_ref + kv * qd_ref) / kp

where ``tau_ref`` is the generalised force (gravity, inertia, Coriolis, joint
damping) needed to follow the reference. This is the position-actuator
equivalent of the gravity and dynamics compensation in Franka's controller.

During execution the monitor stops the motion and holds the current
position when the TCP tracking error, a joint limit, or an unexpected contact
crosses its threshold, or when the motion does not settle within a bounded
time.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum

import mujoco
import numpy as np

from cnc_tending.manipulation.trajectory import Trajectory
from cnc_tending.robot.collision import (
    DEFAULT_ALLOWED,
    ROBOT_ROOT,
    WORKPIECE_BODY,
    AllowedPairs,
)
from cnc_tending.robot.franka import ARM_JOINTS, TCP_SITE
from cnc_tending.robot.kinematics import ArmKinematics, FloatArray


class ExecutionStatus(StrEnum):
    SUCCEEDED = "succeeded"
    REJECTED = "rejected"
    TRACKING_ERROR = "tracking_error"
    UNEXPECTED_CONTACT = "unexpected_contact"
    JOINT_LIMIT = "joint_limit"
    TIMEOUT = "timeout"
    CONDITION_FAILED = "condition_failed"


@dataclass(frozen=True)
class ExecutionLimits:
    max_tcp_error_m: float = 0.02
    joint_limit_tolerance_rad: float = 0.005
    start_tolerance_rad: float = 0.02
    settle_tcp_error_m: float = 0.002
    settle_speed_rad_s: float = 0.02
    settle_timeout_s: float = 1.0


@dataclass(frozen=True)
class ExecutionResult:
    status: ExecutionStatus
    reason: str
    label: str
    start_time_s: float
    duration_s: float
    max_tcp_error_m: float
    rms_tcp_error_m: float
    final_tcp_error_m: float

    @property
    def succeeded(self) -> bool:
        return self.status is ExecutionStatus.SUCCEEDED


def _descendants(model: mujoco.MjModel, root: int) -> frozenset[int]:
    found = set()
    for body in range(model.nbody):
        walk = body
        while walk != 0:
            if walk == root:
                found.add(body)
                break
            walk = int(model.body_parentid[walk])
    return frozenset(found)


class ArmController:
    """Executes trajectories on the live simulation through actuators only."""

    def __init__(self, model: mujoco.MjModel, data: mujoco.MjData) -> None:
        self.model = model
        self.data = data
        self.kin = ArmKinematics(model)
        self._scratch = mujoco.MjData(model)
        actuators = [model.actuator(f"actuator{i}") for i in range(1, 8)]
        self._ctrl = np.array([a.id for a in actuators])
        self._kp = np.array([model.actuator_gainprm[a.id, 0] for a in actuators])
        self._kv = np.array([-model.actuator_biasprm[a.id, 2] for a in actuators])
        joints = [model.joint(name) for name in ARM_JOINTS]
        self._qpos = np.array([j.qposadr[0] for j in joints])
        self._dof = np.array([j.dofadr[0] for j in joints])
        self._site = model.site(TCP_SITE).id
        self.robot_bodies = _descendants(model, model.body(ROBOT_ROOT).id)
        self.workpiece_body = model.body(WORKPIECE_BODY).id
        self._part_qpos = model.joint("workpiece_free").qposadr[0]
        # Called after every simulation step (for example by a recorder).
        self.step_hooks: list[Callable[[mujoco.MjData], None]] = []

    def step(self) -> None:
        """Advance the simulation one step; all control loops step through here."""
        mujoco.mj_step(self.model, self.data)
        for hook in self.step_hooks:
            hook(self.data)

    @property
    def q(self) -> FloatArray:
        return np.asarray(self.data.qpos[self._qpos], dtype=float).copy()

    def _command(self, q: FloatArray, qd: FloatArray, qdd: FloatArray) -> None:
        scratch = self._scratch
        scratch.qpos[:] = self.data.qpos
        scratch.qvel[:] = 0.0
        scratch.qacc[:] = 0.0
        scratch.qpos[self._qpos] = q
        # Park the part far away: otherwise mj_inverse adds the contact forces
        # of a gripped (or touched) part at rest as if the arm had to supply
        # them. The part's own weight is left to the position feedback.
        scratch.qpos[self._part_qpos:self._part_qpos + 3] = (10.0, 10.0, 10.0)
        scratch.qvel[self._dof] = qd
        scratch.qacc[self._dof] = qdd
        mujoco.mj_inverse(self.model, scratch)
        torque = scratch.qfrc_inverse[self._dof]
        self.data.ctrl[self._ctrl] = q + (torque + self._kv * qd) / self._kp

    def hold(self) -> None:
        """Stop safely: command the current measured position, at rest."""
        zero = np.zeros(7)
        self._command(self.q, zero, zero)

    def unexpected_contact(self, allowed: AllowedPairs,
                           monitor_workpiece: bool) -> str | None:
        """Describe the first contact involving the robot (or, if monitored, the
        workpiece) that ``allowed`` does not permit."""
        model = self.model
        for contact in self.data.contact[:self.data.ncon]:
            b1 = int(model.geom_bodyid[contact.geom1])
            b2 = int(model.geom_bodyid[contact.geom2])
            robot = b1 in self.robot_bodies or b2 in self.robot_bodies
            part = monitor_workpiece and self.workpiece_body in (b1, b2)
            if not (robot or part):
                continue
            names1 = (model.geom(contact.geom1).name, model.body(b1).name)
            names2 = (model.geom(contact.geom2).name, model.body(b2).name)
            if allowed.allows(names1, names2):
                continue
            label1 = names1[0] or names1[1]
            label2 = names2[0] or names2[1]
            return f"{label1}/{label2} (depth {max(0.0, -contact.dist) * 1e3:.1f} mm)"
        return None

    def execute(self, trajectory: Trajectory, *,
                allowed: AllowedPairs = DEFAULT_ALLOWED,
                monitor_workpiece: bool = False,
                limits: ExecutionLimits | None = None,
                observer: Callable[[], str | None] | None = None) -> ExecutionResult:
        """Run ``trajectory``; ``observer`` (called after every step) may stop the
        motion by returning a reason, for example when a held part slips."""
        limits = limits or ExecutionLimits()
        model, data = self.model, self.data
        start_time = float(data.time)
        reference_tcp = np.array([self.kin.forward(q).position for q in trajectory.q])
        errors: list[float] = []

        def finish(status: ExecutionStatus, reason: str) -> ExecutionResult:
            if status is not ExecutionStatus.SUCCEEDED:
                self.hold()
            final = errors[-1] if errors else float("nan")
            return ExecutionResult(
                status, reason, trajectory.label, start_time,
                float(data.time) - start_time,
                max(errors, default=float("nan")),
                float(np.sqrt(np.mean(np.square(errors)))) if errors else float("nan"),
                final)

        offset = float(np.max(np.abs(trajectory.q[0] - self.q)))
        if offset > limits.start_tolerance_rad:
            return finish(ExecutionStatus.REJECTED,
                          f"trajectory starts {offset:.3f} rad from the current "
                          "configuration")
        lower = model.jnt_range[[model.joint(n).id for n in ARM_JOINTS], 0]
        upper = model.jnt_range[[model.joint(n).id for n in ARM_JOINTS], 1]

        def monitor(target_tcp: FloatArray) -> tuple[ExecutionStatus, str] | None:
            error = float(np.linalg.norm(data.site_xpos[self._site] - target_tcp))
            errors.append(error)
            if error > limits.max_tcp_error_m:
                return (ExecutionStatus.TRACKING_ERROR,
                        f"TCP tracking error {error * 1e3:.1f} mm at "
                        f"t={data.time - start_time:.3f} s")
            q = self.q
            beyond = float(np.max(np.maximum(lower - q, q - upper)))
            if beyond > limits.joint_limit_tolerance_rad:
                return (ExecutionStatus.JOINT_LIMIT,
                        f"joint limit exceeded by {beyond:.4f} rad")
            contact = self.unexpected_contact(allowed, monitor_workpiece)
            if contact is not None:
                return (ExecutionStatus.UNEXPECTED_CONTACT,
                        f"unexpected contact {contact} at "
                        f"t={data.time - start_time:.3f} s")
            if observer is not None:
                reason = observer()
                if reason is not None:
                    return ExecutionStatus.CONDITION_FAILED, reason
            return None

        dt = model.opt.timestep
        steps = int(np.ceil(trajectory.duration / dt))
        for step in range(1, steps + 1):
            t = min(step * dt, trajectory.duration)
            q_ref = np.array([np.interp(t, trajectory.times, trajectory.q[:, j])
                              for j in range(7)])
            qd_ref = np.array([np.interp(t, trajectory.times, trajectory.qd[:, j])
                               for j in range(7)])
            qdd_ref = np.array([np.interp(t, trajectory.times, trajectory.qdd[:, j])
                                for j in range(7)])
            self._command(q_ref, qd_ref, qdd_ref)
            self.step()
            target = np.array([np.interp(t, trajectory.times, reference_tcp[:, k])
                               for k in range(3)])
            failure = monitor(target)
            if failure is not None:
                return finish(*failure)
        # Settle at the final reference within a bounded time.
        final_q, zero = trajectory.q[-1], np.zeros(7)
        for _ in range(int(np.ceil(limits.settle_timeout_s / dt))):
            self._command(final_q, zero, zero)
            self.step()
            failure = monitor(reference_tcp[-1])
            if failure is not None:
                return finish(*failure)
            speed = float(np.max(np.abs(data.qvel[self._dof])))
            if (errors[-1] < limits.settle_tcp_error_m
                    and speed < limits.settle_speed_rad_s):
                return finish(ExecutionStatus.SUCCEEDED, "ok")
        return finish(ExecutionStatus.TIMEOUT,
                      f"did not settle within {limits.settle_timeout_s:.1f} s "
                      f"(TCP error {errors[-1] * 1e3:.1f} mm)")
