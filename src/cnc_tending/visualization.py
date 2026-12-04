"""Demo camera, video recording of the live simulation, and interactive viewer.

The recorder is a step hook on ``ArmController``: it renders the actual
simulation state at a fixed simulated-time interval and streams frames to
ffmpeg. Nothing is animated separately from the physics.
"""

from __future__ import annotations

import shutil
import subprocess
import time
from pathlib import Path

import mujoco


def demo_camera() -> mujoco.MjvCamera:
    """Free camera on the robot/door side showing trays, arm and machine."""
    camera = mujoco.MjvCamera()
    camera.type = mujoco.mjtCamera.mjCAMERA_FREE
    camera.lookat[:] = (-0.08, 0.0, 0.6)
    camera.distance = 2.0
    camera.azimuth = 60.0
    camera.elevation = -24.0
    return camera


def showcase_camera() -> mujoco.MjvCamera:
    """Free camera facing the machine door, from above the robot's side.

    It looks into the open door and down on the trays, so the part stays
    in view on the tray, in the gripper and in the vise.
    """
    camera = mujoco.MjvCamera()
    camera.type = mujoco.mjtCamera.mjCAMERA_FREE
    camera.lookat[:] = (0.0, -0.1, 0.65)
    camera.distance = 1.9
    camera.azimuth = 90.0
    camera.elevation = -33.0
    return camera


def brighten(model: mujoco.MjModel) -> None:
    """Visual-only headlight settings for the demo (no effect on physics)."""
    model.vis.headlight.ambient[:] = (0.45, 0.45, 0.45)
    model.vis.headlight.diffuse[:] = (0.5, 0.5, 0.5)


class VideoRecorder:
    """Renders the live simulation every 1/fps simulated seconds to an MP4."""

    def __init__(self, model: mujoco.MjModel, path: Path, fps: int = 30,
                 width: int = 960, height: int = 720, showcase: bool = False) -> None:
        if shutil.which("ffmpeg") is None:
            raise RuntimeError("recording needs the ffmpeg executable on PATH")
        brighten(model)
        if showcase:   # 16:9 HD, sharper shadows, camera facing the machine door
            width, height = 1280, 720
            model.vis.quality.shadowsize = 4096
            model.vis.headlight.ambient[:] = (0.3, 0.3, 0.3)
            model.vis.headlight.diffuse[:] = (0.35, 0.35, 0.35)
        model.vis.global_.offwidth = max(model.vis.global_.offwidth, width)
        model.vis.global_.offheight = max(model.vis.global_.offheight, height)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self.interval = 1.0 / fps
        self.frames = 0
        self._next = 0.0
        self._renderer = mujoco.Renderer(model, height, width)
        self._camera = showcase_camera() if showcase else demo_camera()
        self._ffmpeg = subprocess.Popen(
            ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo",
             "-pix_fmt", "rgb24", "-s", f"{width}x{height}", "-r", str(fps),
             "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "23",
             str(path)], stdin=subprocess.PIPE)

    def __call__(self, data: mujoco.MjData) -> None:
        if data.time + 1e-9 < self._next:
            return
        self._next += self.interval
        self._renderer.update_scene(data, self._camera)
        assert self._ffmpeg.stdin is not None
        self._ffmpeg.stdin.write(self._renderer.render().tobytes())
        self.frames += 1

    def close(self) -> None:
        assert self._ffmpeg.stdin is not None
        self._ffmpeg.stdin.close()
        self._ffmpeg.wait()
        self._renderer.close()
        if self._ffmpeg.returncode != 0:
            raise RuntimeError(f"ffmpeg failed with code {self._ffmpeg.returncode}")


class LiveViewer:
    """Passive MuJoCo viewer synchronised to simulated time (needs a display)."""

    def __init__(self, model: mujoco.MjModel, data: mujoco.MjData,
                 realtime: float = 1.0) -> None:
        import mujoco.viewer

        brighten(model)
        self._viewer = mujoco.viewer.launch_passive(model, data)
        camera = demo_camera()
        self._viewer.cam.lookat[:] = camera.lookat
        self._viewer.cam.distance = camera.distance
        self._viewer.cam.azimuth = camera.azimuth
        self._viewer.cam.elevation = camera.elevation
        self._realtime = realtime
        self._wall = time.perf_counter()
        self._sim = float(data.time)

    def __call__(self, data: mujoco.MjData) -> None:
        if not self._viewer.is_running():
            return
        ahead = (data.time - self._sim) / self._realtime - (
            time.perf_counter() - self._wall)
        if ahead > 0:
            time.sleep(ahead)
        if int(data.time / 0.002) % 8 == 0:  # about 60 Hz display updates
            self._viewer.sync()

    def close(self) -> None:
        self._viewer.close()
