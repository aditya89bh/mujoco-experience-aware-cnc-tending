"""Physical validation of the context features on a real cell."""

import math

import numpy as np
from failure_helpers import cell
from memory_helpers import context, observation

from cnc_tending.memory.features import FEATURE_VERSION, extract
from cnc_tending.memory.normalization import physical
from cnc_tending.memory.snapshot import snapshot
from cnc_tending.recovery.context import EpisodeHistory, build_context
from cnc_tending.tending.cnc import CncCell

UNITLESS = ("_sin", "_cos", "_contact", "stability", "seated", "robot_contacts",
            "on_fixture_base", "clamp_fraction", "robot_inside")


def features_of(c: CncCell):  # type: ignore[no-untyped-def]
    return extract(snapshot(build_context(c, "acquire_workpiece", "test", (),
                                          EpisodeHistory(), 8, 300.0)))


def test_frames_agree_with_the_simulator() -> None:
    c = cell("billet")
    f = features_of(c)
    part = c.robot.part_pose().position
    tcp = c.robot.tcp_pose().position
    for i, axis in enumerate("xyz"):
        assert abs(f.values[f"part.{axis}_m"] - part[i]) < 1e-6
        assert abs(f.values[f"part.rel_tcp_{axis}_m"] - (part[i] - tcp[i])) < 1e-6


def test_extraction_is_deterministic() -> None:
    assert features_of(cell("billet", seed=4)) == features_of(cell("billet", seed=4))


def test_sensitive_to_a_physical_change() -> None:
    c = cell("billet")
    before = physical().normalise(features_of(c))
    joint = c.model.body("raw_workpiece").jntadr[0]
    c.data.qpos[c.model.jnt_qposadr[joint]] += 0.01      # controlled test setup
    import mujoco
    mujoco.mj_forward(c.model, c.data)
    after = physical().normalise(features_of(c))
    assert abs(after.values["part.x_m"] - before.values["part.x_m"] - 0.2) < 1e-6
    unchanged = [n for n in before.values if n.startswith(("robot.", "grasp."))]
    assert all(before.values[n] == after.values[n] for n in unchanged)


def test_yaw_wraparound_and_symmetry() -> None:
    def yaw(shape: str, angle: float) -> np.ndarray:
        f = extract(snapshot(context(obs=observation(part_shape=shape,
                                                     part_yaw_rad=angle))))
        return np.array([f.values["part.yaw_sin"], f.values["part.yaw_cos"]])

    assert np.allclose(yaw("irregular", math.pi - 1e-4), yaw("irregular", -math.pi),
                       atol=1e-3)
    for k in range(4):
        assert np.allclose(yaw("billet", 0.3), yaw("billet", 0.3 + k * math.pi / 2))


def test_units_are_declared_by_name() -> None:
    names = extract(snapshot(context())).values
    for name in names:
        assert name.endswith(("_m", "_rad", "_n", "_s", *UNITLESS)), name
    assert FEATURE_VERSION == "features/1"


def test_missing_observations_are_masked() -> None:
    f = extract(snapshot(context(obs=observation(part_shape="cylinder",
                                                 finger_forces_n=(0.0, 0.0)))))
    assert not f.valid["part.yaw_sin"] and not f.valid["grasp.width_error_m"]
    assert f.values["part.yaw_sin"] == 0.0
