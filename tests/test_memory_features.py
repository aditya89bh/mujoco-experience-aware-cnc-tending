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
