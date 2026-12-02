"""Synthetic, controller-visible recovery contexts for memory tests."""

from __future__ import annotations

from dataclasses import replace

from cnc_tending.failures.symptoms import Symptom, SymptomKind
from cnc_tending.recovery.context import RecoveryContext
from cnc_tending.recovery.safety import PartControl, SafetyContext
from cnc_tending.tending.observations import Observation

ARM_Q = (0.0, -0.6, 0.0, -2.2, 0.0, 1.6, 0.8)


def observation(**overrides: object) -> Observation:
    base = Observation(
        time_s=12.0, machine_state="ready_for_loading", door_position_m=0.38,
        vise_state="open", jaw_forces_n=(0.0, 0.0), part_on_fixture_base=False,
        part_position_m=(0.42, -0.1, 0.83), part_tilt_rad=0.0,
        part_extents_m=(0.05, 0.05, 0.04), part_supports=(),
        finger_forces_n=(20.0, 20.0), finger_separation_m=0.05, arm_q=ARM_Q,
        tcp_position_m=(0.42, -0.1, 0.9), part_yaw_rad=0.1, part_shape="billet",
        tcp_yaw_rad=0.1)
    return replace(base, **overrides)  # type: ignore[arg-type]


def safety(obs: Observation, **overrides: object) -> SafetyContext:
    base = SafetyContext(
        time_s=obs.time_s, arm_q=obs.arm_q, tcp_position_m=obs.tcp_position_m,
        part_control=PartControl.HELD, part_supports=obs.part_supports,
        part_position_m=obs.part_position_m, machine_state=obs.machine_state,
        door_position_m=obs.door_position_m, door_open=True, door_closed=False,
        vise_state=obs.vise_state, seated=False, robot_in_machine=(),
        robot_contacts=())
    return replace(base, **overrides)  # type: ignore[arg-type]


def context(stage: str = "align_with_fixture",
            reason: str = "enter_machine: unexpected contact fault_obstacle/workpiece",
            kinds: tuple[SymptomKind, ...] = (SymptomKind.UNEXPECTED_CONTACT,),
            obs: Observation | None = None, **safety_overrides: object
            ) -> RecoveryContext:
    obs = obs or observation()
    symptoms = tuple(Symptom(k, obs.time_s, f"{stage}/step", reason,
                             {"depth_m": 0.0001}) for k in kinds)
    return RecoveryContext(stage, reason, symptoms, obs, (), 8, 300.0,
                           safety(obs, **safety_overrides))
