"""Phase 9: video of recorded episodes, re-executed with a camera attached.

A video here is never an animation. ``film`` re-executes a recorded Phase 8
episode (same configuration, seed, controller, conditions and frozen code)
with ``visualization.VideoRecorder`` as a step hook, so every frame is the
simulator state of that episode. The showcase dress (visual only; physics
bit-identical, ``tests/test_showcase.py``) can be added. After filming,
the new record is compared with the stored one (``phase8.reproduce``);
a film whose episode differs from its record is reported as such and must
not be used.

The frozen Phase 8 modules are not changed: the camera and the dress are
added by temporarily wrapping ``phase8.runner.build_cell`` and the
model-building function it calls, for the duration of one film.
"""

from __future__ import annotations

import contextlib
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import mujoco

from cnc_tending.environment.builder import build_model
from cnc_tending.environment.reset import reset
from cnc_tending.phase8 import reproduce, runner
from cnc_tending.phase8.runner import Configuration, Episode
from cnc_tending.strategy.variations import PhysicalVariation, check, configure

MATRICES = {"observation": "experiments/phase8_observation.json",
            "parts": "experiments/phase8_parts.json",
            "memory": "experiments/phase8_memory.json",
            "multiple": "experiments/phase8_multiple.json",
            "transfer": "experiments/phase8_transfer.json"}


def find(key: str) -> Episode:
    """The declared episode with this record key."""
    run = key.split("|", 1)[0].rsplit("-", 1)[0]
    if run == "degradation":
        from cnc_tending.phase8 import sequences

        _, specs = sequences.load(Path("experiments/phase8_degradation.json"))
        controller = key.rsplit("|", 1)[1]
        for spec in specs:
            for c in spec.cycles:
                episode = Episode(c, controller)
                if episode.key == key:
                    return episode
        raise KeyError(key)
    from cnc_tending.phase8 import matrix

    _, _, episodes = matrix.load(Path(MATRICES[run]))
    for episode in episodes:
        if episode.key == key:
            return episode
    raise KeyError(key)


def _dressed_build(config: Any, variation: PhysicalVariation
                   ) -> tuple[mujoco.MjModel, mujoco.MjData]:
    # strategy.variations.build, with the visual-only showcase dress
    check(config, variation)
    offset = variation.com_offset_m if any(variation.com_offset_m) else None
    model = build_model(configure(config, variation), showcase=True,
                        com_offset_m=offset)
    data = mujoco.MjData(model)
    reset(model, data)
    return model, data


@contextlib.contextmanager
def camera(path: Path, showcase: bool, fps: int) -> Iterator[list[Any]]:
    from cnc_tending.visualization import VideoRecorder

    recorders: list[Any] = []
    original_cell = runner.build_cell
    original_build = getattr(runner, "build")  # noqa: B009  (not exported)

    def build_cell(c: Configuration, name: str, selector: Any = None) -> Any:
        cell, handler = original_cell(c, name, selector)
        recorder = VideoRecorder(cell.model, path, fps=fps, showcase=showcase)
        cell.robot.arm.step_hooks.append(recorder)
        recorders.append(recorder)
        return cell, handler

    setattr(runner, "build_cell", build_cell)  # noqa: B010
    if showcase:
        setattr(runner, "build", _dressed_build)  # noqa: B010
    try:
        yield recorders
    finally:
        setattr(runner, "build_cell", original_cell)  # noqa: B010
        setattr(runner, "build", original_build)  # noqa: B010
        for r in recorders:
            r.close()


def film(key: str, stored: dict[str, Any], path: Path, showcase: bool = True,
         fps: int = 30) -> dict[str, Any]:
    """Re-execute ``key`` on camera; report whether it matched ``stored``."""
    episode = find(key)
    with camera(path, showcase, fps) as recorders:
        record, _ = runner.execute(episode)
    frames = sum(r.frames for r in recorders)
    return {"key": key, "video": str(path), "frames": frames,
            "simulated_s": record.get("cycle_time_s"),
            "success": record.get("success"),
            "differences": reproduce.differences(stored, record)}
