import shutil
import subprocess
from pathlib import Path

import pytest

from cnc_tending.phase9 import compose, replay, scenes


def test_every_scene_names_declared_episodes() -> None:
    for scene in scenes.SCENES:
        assert len(scene.keys) == (2 if scene.labels else 1)
        assert scene.not_shown and scene.results
        for key in scene.keys:
            assert replay.find(key).key == key


def _duration(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                          "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True, check=True)
    return float(out.stdout)


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs ffmpeg")
def test_edit_keeps_the_whole_episode(tmp_path: Path) -> None:
    film = tmp_path / "film.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                    "testsrc=s=320x240:r=15:d=6", "-pix_fmt", "yuv420p",
                    str(film)], check=True)
    clip = tmp_path / "clip.mp4"
    compose.single(film, 3, ["a: caption, with 50 % odd 'chars'"], clip, 320, 240)
    assert _duration(clip) == pytest.approx(2.0, abs=0.15)   # 6 s at 3x
    short = tmp_path / "short.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                    "testsrc=s=320x240:r=15:d=3", "-pix_fmt", "yuv420p",
                    str(short)], check=True)
    both = tmp_path / "pair.mp4"
    compose.pair(film, short, ("left", "right"), 3, ["one line"], both,
                 panel=(160, 120))
    assert _duration(both) == pytest.approx(2.0, abs=0.15)   # the longer one
