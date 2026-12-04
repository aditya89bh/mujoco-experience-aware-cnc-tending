from pathlib import Path

import pytest

from cnc_tending.phase8 import runner
from cnc_tending.phase9 import replay

KEY = ("observation-1|observation000|billet|8029|normal|obs=accurate|wear=new"
       "|cell=standard|tuned-v3")


def test_find_returns_the_declared_episode() -> None:
    episode = replay.find(KEY)
    assert episode.key == KEY and episode.configuration.seed == 8029
    with pytest.raises(KeyError):
        replay.find(KEY.replace("8029", "1"))


def test_camera_restores_the_frozen_runner(tmp_path: Path) -> None:
    cell, build = runner.build_cell, getattr(runner, "build")  # noqa: B009
    with replay.camera(tmp_path / "x.mp4", showcase=True, fps=10):
        assert runner.build_cell is not cell and getattr(runner, "build") is not build  # noqa: B009
    assert runner.build_cell is cell and getattr(runner, "build") is build  # noqa: B009
