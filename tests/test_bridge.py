"""The ROS-free bridge core observes episodes without changing them."""

import mujoco

from cnc_tending.bridge import markers, observe
from cnc_tending.bridge.state import JOINTS, SnapshotReader
from cnc_tending.environment.builder import build_model
from cnc_tending.environment.reset import reset
from cnc_tending.phase8 import reproduce, runner
from cnc_tending.phase9 import replay

# A short recorded episode (the cell stops after about 23 s of simulation).
KEY = ("parts-1|parts006|p8-billet-tall|8285|normal|obs=accurate|wear=new"
       "|cell=standard|memory-hybrid-v3")


def test_snapshot_reads_joints_frames_and_does_not_write() -> None:
    model = build_model()
    data = mujoco.MjData(model)
    reset(model, data)
    before = data.qpos.copy()
    snap = SnapshotReader(model).read(data)
    assert snap.joint_names == JOINTS and len(snap.positions) == len(JOINTS)
    assert {"link0", "hand", "raw_workpiece", "machine_door"} <= set(snap.frames)
    assert (data.qpos == before).all()


def test_scene_markers_are_attached_to_published_frames() -> None:
    model = build_model()
    found = markers.scene(model)
    frames = set(SnapshotReader(model).read(mujoco.MjData(model)).frames) | {"world"}
    assert found and {m.frame for m in found} <= frames
    for m in found:
        assert m.shape in {"cube", "sphere", "cylinder", "mesh"}
        assert len(m.triangles) % 3 == 0
        assert bool(m.triangles) == (m.shape == "mesh")


def test_an_observed_episode_is_the_same_episode() -> None:
    episode = replay.find(KEY)
    plain, _ = runner.execute(episode)
    snaps: list = []
    stages: list = []
    observed = observe.run(episode, snaps.append,
                           lambda s, t: stages.append((s, t)), rate_hz=20)
    assert reproduce.differences(plain, observed) == []
    # sampled to the end, which may lie after the failure (safe-stop motion)
    assert snaps and snaps[-1].time_s >= observed["cycle_time_s"] - 0.05
    assert stages[0][1] == 0.0 and [s for s, _ in stages] == sorted(
        {s for s, _ in stages}, key=[s for s, _ in stages].index)
    assert runner.build_cell.__module__ == "cnc_tending.phase8.runner"


def test_goals_resolve_records_and_ad_hoc_requests() -> None:
    import pytest

    from cnc_tending.bridge.goals import episode_for

    assert episode_for(record_key=KEY).key == KEY
    ad_hoc = episode_for(part="cylinder", seed=3)
    assert ad_hoc.controller == "tuned-v3" and ad_hoc.configuration.part == "cylinder"
    assert episode_for(part="cylinder", seed=3).key == ad_hoc.key
    with pytest.raises(ValueError):
        episode_for(part="sphere")
    with pytest.raises(ValueError):
        episode_for(controller="no-such-controller")
