"""Physical feature extraction."""

import math

from memory_helpers import context, observation

from cnc_tending.failures.symptoms import SymptomKind
from cnc_tending.memory.features import extract
from cnc_tending.memory.snapshot import snapshot


def test_robot_features() -> None:
    features = extract(snapshot(context(obs=observation(tcp_yaw_rad=math.pi / 2))))
    assert features.get("robot.q3_rad") == -2.2
    assert features.get("robot.tcp_z_m") == 0.9
    assert abs(features.values["robot.tcp_yaw_sin"] - 1.0) < 1e-9
    assert features.categories["stage"] == "align_with_fixture"
    assert features.get("robot.tracking_error_m") is None     # not observed


def test_tracking_error_from_symptoms() -> None:
    ctx = context(kinds=(SymptomKind.TRACKING_ERROR,))
    symptom = ctx.symptoms[0]
    measured = type(symptom)(symptom.kind, symptom.time_s, symptom.source,
                             symptom.message, {"max_tracking_error_m": 0.02})
    from dataclasses import replace
    features = extract(snapshot(replace(ctx, symptoms=(measured,))))
    assert features.get("robot.tracking_error_m") == 0.02


def test_workpiece_symmetry() -> None:
    def yaw_features(shape: str, yaw: float) -> tuple[float | None, float | None]:
        f = extract(snapshot(context(obs=observation(part_shape=shape,
                                                     part_yaw_rad=yaw))))
        return f.get("part.yaw_sin"), f.get("part.yaw_cos")

    a, b = yaw_features("billet", 0.2), yaw_features("billet", 0.2 + math.pi / 2)
    assert all(abs(x - y) < 1e-6 for x, y in zip(a, b, strict=True))   # type: ignore
    assert yaw_features("cylinder", 0.7) == (None, None)
    c, d = yaw_features("irregular", 0.2), yaw_features("irregular", 0.2 + math.pi / 2)
    assert abs(c[0] - d[0]) > 0.5   # type: ignore[operator]


def test_part_relative_to_gripper() -> None:
    f = extract(snapshot(context()))
    assert abs(f.values["part.rel_tcp_z_m"] - (0.83 - 0.9)) < 1e-9
    assert f.categories["part_shape"] == "billet"
    assert f.categories["part_control"] == "held"


def test_contact_and_grasp_features() -> None:
    held = extract(snapshot(context()))
    assert held.get("grasp.stability") == 1.0
    assert held.get("grasp.left_contact") == 1.0
    assert abs(held.values["grasp.width_error_m"]) < 1e-9
    assert held.get("contact.depth_m") == 0.0001        # from the contact symptom
    loose = extract(snapshot(context(obs=observation(finger_forces_n=(6.0, 0.0)))))
    assert loose.get("grasp.right_contact") == 0.0
    assert loose.get("grasp.stability") == 0.0
    assert loose.get("grasp.width_error_m") is None
    assert loose.get("grasp.slip_m") is None


def test_machine_and_fixture_features() -> None:
    obs = observation(jaw_forces_n=(101.6, 100.1), vise_state="clamped",
                      machine_state="loaded", seating_error_m=0.0006, machined_s=2.5)
    f = extract(snapshot(context(stage="clamp", obs=obs, seated=True)))
    assert abs(f.values["fixture.clamp_fraction"] - 100.1 / 200) < 1e-9
    assert f.get("fixture.seated") == 1.0
    assert f.get("fixture.seating_error_m") == 0.0006
    assert f.get("machine.machined_s") == 2.5
    assert f.categories["vise_state"] == "clamped"
