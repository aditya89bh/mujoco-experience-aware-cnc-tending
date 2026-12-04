"""Items 06-10: controlled measurement errors in what controllers observe.

**Interface (item 06).** ``ObservedCell`` is the Phase 7 ``StrategyCell``
whose two controller-visible measurements, ``context()`` (what every
selector reads at a choice point) and ``part_view()`` (what option
generation reads), pass through an ``Observer``. The observer adds
errors drawn from an ``ObservationModel``; nothing else changes:

- the simulator state and physics are never written: the observer only
  reads, and the errors are added to copies of the measurements;
- the evaluator's ground truth (stage verification, seating, drops,
  failure records) reads the simulator directly, as in Phase 7;
- every decision record keeps both what the controller observed
  (``context``) and the true values (``true_context``).

Errors are drawn per *observation key*, the choice point being decided
("grip", "carry", "insertion"), from a generator seeded by the episode
seed and the key only: ``default_rng([SALT, seed, crc32(key)])``. All
channels draw their standard-normal values in a fixed order whatever the
model, and a model only scales them. Therefore every controller of a
configuration, and every error level of a configuration, receives the
same draw: comparisons are paired by configuration and by noise draw.

**What stays exact.** The motion layer (servoing to the grasp pose it was
commanded, seating geometry) and the shared recovery controller keep the
simulator measurements, as do the safety checks (drops, contacts,
interlocks). Measurement errors therefore act on decisions: which
option is offered and chosen, and the parameters of a chosen grip, which
are computed from the observed pose. This is a limitation, recorded in
the results: a real cell's motion layer would see the same errors.
These are simulated errors at chosen levels, not errors calibrated
against real sensors.
"""

from __future__ import annotations

import math
import zlib
from collections import deque
from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from typing import Any

import mujoco
import numpy as np

from cnc_tending.machine.controller import MachineSettings
from cnc_tending.strategy.cell import Selector, StrategyCell
from cnc_tending.strategy.options import PartView

OBSERVATION_VERSION = "observation/1"
SALT = 8_0006
SAMPLE_STEPS = 10      # delayed measurements are sampled every 10 steps (20 ms)
# Measurements streamed from sensors, which a delay makes stale. Summaries
# computed once (lift slip, grasp closures), the part's model and the
# fixture's surveyed position are not streamed.
STREAMED = ("part_x_m", "part_y_m", "part_yaw_rad", "part_tilt_rad",
            "extent_x_m", "extent_y_m", "extent_z_m", "in_hand_x_m",
            "in_hand_y_m", "in_hand_z_m", "in_hand_tilt_rad", "finger_force_n")


@dataclass(frozen=True)
class ObservationModel:
    """Standard deviations of the simulated measurement errors."""

    name: str = "accurate"
    # Position (item 07), metres.
    part_position_m: float = 0.0      # workpiece x, y on the tray
    fixture_position_m: float = 0.0   # vise centre x and fixed-jaw face y
    tcp_position_m: float = 0.0       # end effector: the in-hand offsets
    extent_m: float = 0.0             # measured bounding extents of the part
    # Orientation (item 08), radians per axis.
    orientation_rad: float = 0.0          # the part's pose (yaw and tilt)
    in_hand_orientation_rad: float = 0.0  # the held part relative to the hand
    # Force and contact (item 09).
    force_fraction: float = 0.0       # random error, fraction of the reading
    force_bias: float = 0.0           # systematic error, fraction of the reading
    slip_m: float = 0.0               # slip estimate measured during the lift
    # Delay (item 10), seconds.
    delay_s: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {**asdict(self), "version": OBSERVATION_VERSION}

    @property
    def exact(self) -> bool:
        return all(v == 0 for k, v in asdict(self).items() if k != "name")


ACCURATE = ObservationModel()

# A channel perturbs copies of the context and part view in place, given
# the standard-normal draw for its key and the model in force.
Channel = Callable[[dict[str, Any], dict[str, Any], "Draw", ObservationModel], None]
CHANNELS: list[tuple[str, int, Channel]] = []     # (name, draws, function)


def channel(name: str, draws: int) -> Callable[[Channel], Channel]:
    def register(fn: Channel) -> Channel:
        CHANNELS.append((name, draws, fn))
        return fn
    return register


class Draw:
    """The standard-normal values of one observation key, by channel."""

    def __init__(self, seed: int, key: str) -> None:
        rng = np.random.default_rng([SALT, seed, zlib.crc32(key.encode())])
        self.values = {name: rng.standard_normal(n) for name, n, _ in CHANNELS}

    def __getitem__(self, name: str) -> np.ndarray:
        return self.values[name]


class Observer:
    """Adds the model's errors to the measurements of one episode."""

    def __init__(self, model: ObservationModel = ACCURATE, seed: int = 0) -> None:
        self.model = model
        self.seed = seed
        self._draws: dict[str, Draw] = {}
        self._buffer: deque[tuple[float, dict[str, Any], PartView]] = deque()
        self._steps = 0
        self.delayed_from_s: float | None = None

    def draw(self, key: str) -> Draw:
        if key not in self._draws:
            self._draws[key] = Draw(self.seed, key)
        return self._draws[key]

    def attach(self, cell: ObservedCell) -> None:
        """Called once the cell exists. With a delay, a step hook samples
        the streamed measurements every ``SAMPLE_STEPS`` simulation steps
        (it only reads the simulator)."""
        if self.model.delay_s <= 0:
            return
        dt = float(cell.model.opt.timestep) * SAMPLE_STEPS
        self._buffer = deque(maxlen=int(self.model.delay_s / dt) + 3)

        def sample(data: mujoco.MjData) -> None:
            self._steps += 1
            if self._steps % SAMPLE_STEPS == 0:
                self._buffer.append((float(data.time), cell.true_context(),
                                     cell.true_part_view()))
        cell.robot.arm.step_hooks.append(sample)

    def measurements(self, cell: ObservedCell) -> tuple[dict[str, Any], dict[str, Any]]:
        """The context and part view the errors are added to: the true
        current values or, with a delay, the streamed measurements as they
        were ``delay_s`` earlier (item 10)."""
        context, view = cell.true_context(), _view_dict(cell.true_part_view())
        self.delayed_from_s = None
        if self.model.delay_s <= 0:
            return context, view
        target = float(cell.data.time) - self.model.delay_s
        older = [s for s in self._buffer if s[0] <= target + 1e-9]
        if not older:
            return context, view           # nothing that old yet: the episode start
        when, past, past_view = older[-1]
        self.delayed_from_s = when
        for key in STREAMED:
            if key in past and key in context:
                context[key] = past[key]
        view.update({k: v for k, v in _view_dict(past_view).items()
                     if k in ("xy_m", "rotation", "extents_m", "yaw_offset_deg")})
        return context, view

    def observe(self, cell: ObservedCell, key: str
                ) -> tuple[dict[str, Any], PartView]:
        context, view = self.measurements(cell)
        if not self.model.exact:
            draw = self.draw(key)
            for _, _, fn in CHANNELS:
                fn(context, view, draw, self.model)
        return context, _view(view)


def _view_dict(view: PartView) -> dict[str, Any]:
    return {"shape": view.shape, "dims_m": view.dims_m, "xy_m": view.xy_m,
            "rotation": np.array(view.rotation, dtype=float),
            "extents_m": view.extents_m, "yaw_offset_deg": view.yaw_offset_deg}


def _view(d: dict[str, Any]) -> PartView:
    return PartView(d["shape"], d["dims_m"], d["xy_m"], d["rotation"],
                    d["extents_m"], yaw_offset_deg=d["yaw_offset_deg"])


class ObservedCell(StrategyCell):
    """``StrategyCell`` whose controllers observe through an ``Observer``."""

    def __init__(self, model: mujoco.MjModel, data: mujoco.MjData,
                 settings: MachineSettings | None = None,
                 selector: Selector | None = None,
                 observer: Observer | None = None) -> None:
        super().__init__(model, data, settings=settings, selector=selector)
        self.observer = observer or Observer()
        self.observation_key = "start"
        self.observer.attach(self)

    # --- the simulator's own values (never shown to a controller) -------------
    def true_context(self) -> dict[str, Any]:
        return StrategyCell.context(self)

    def true_part_view(self) -> PartView:
        return StrategyCell.part_view(self)

    # --- what controllers observe ----------------------------------------------
    def context(self) -> dict[str, Any]:
        return self.observer.observe(self, self.observation_key)[0]

    def part_view(self) -> PartView:
        return self.observer.observe(self, self.observation_key)[1]

    def choose(self, choice: str) -> Any:
        if choice in self.chosen:
            return self.chosen[choice]
        self.observation_key = choice
        picked = super().choose(choice)
        self.decisions[-1]["true_context"] = self.true_context()
        self.decisions[-1]["observation"] = self.observer.model.to_dict()
        return picked


def observed_cell(model: mujoco.MjModel, data: mujoco.MjData, machining_s: float,
                  selector: Selector | None, observer: Observer) -> ObservedCell:
    return ObservedCell(model, data,
                        settings=MachineSettings(machining_duration_s=machining_s),
                        selector=selector, observer=observer)


def with_model(model: ObservationModel, **changes: Any) -> ObservationModel:
    return replace(model, **changes)


# --- position errors (item 07) --------------------------------------------------

@channel("position", 10)
def _position(context: dict[str, Any], view: dict[str, Any], draw: Draw,
              m: ObservationModel) -> None:
    """Workpiece, fixture and end-effector position, and the part's
    measured extents. The part's CAD dimensions (``dims_m``) are a model,
    not a measurement, and stay exact."""
    z = draw["position"]
    dx, dy = m.part_position_m * z[0], m.part_position_m * z[1]
    context["part_x_m"] += dx
    context["part_y_m"] += dy
    view["xy_m"] = (view["xy_m"][0] + dx, view["xy_m"][1] + dy)
    context["fixture_x_m"] += m.fixture_position_m * z[2]
    context["fixture_jaw_y_m"] += m.fixture_position_m * z[3]
    if context.get("held"):
        for i, axis in enumerate("xyz"):
            context[f"in_hand_{axis}_m"] += m.tcp_position_m * z[4 + i]
    extents = []
    for i, axis in enumerate("xyz"):
        value = max(MIN_EXTENT_M, context[f"extent_{axis}_m"] + m.extent_m * z[7 + i])
        context[f"extent_{axis}_m"] = value
        extents.append(value)
    view["extents_m"] = tuple(extents)


MIN_EXTENT_M = 0.001


# --- orientation errors (item 08) -----------------------------------------------

def rotation(rotvec: np.ndarray) -> np.ndarray:
    """The rotation matrix of a rotation vector (Rodrigues' formula)."""
    angle = float(np.linalg.norm(rotvec))
    if angle == 0.0:
        return np.eye(3)
    k = np.asarray(rotvec, dtype=float) / angle
    cross = np.array([[0.0, -k[2], k[1]], [k[2], 0.0, -k[0]], [-k[1], k[0], 0.0]])
    out: np.ndarray = np.eye(3) + math.sin(angle) * cross \
        + (1 - math.cos(angle)) * cross @ cross
    return out


def yaw_of(r: np.ndarray) -> float:
    return math.atan2(float(r[1, 0]), float(r[0, 0]))


def tilt_of(r: np.ndarray) -> float:
    return math.acos(max(-1.0, min(1.0, float(r[2, 2]))))


@channel("orientation", 6)
def _orientation(context: dict[str, Any], view: dict[str, Any], draw: Draw,
                 m: ObservationModel) -> None:
    """The measured orientation is the true one turned by a small random
    rotation (each rotation-vector component ~ N(0, sigma)), so it is
    always a valid rotation. Yaw, tilt from level and the turn from the
    designed orientation are recomputed from it; the turn is reduced by
    the part's symmetry, as in ``StrategyCell.part_view``."""
    from cnc_tending.recovery.grasp import _wrap, yaw_period

    z = draw["orientation"]
    true = np.asarray(view["rotation"], dtype=float)
    seen = rotation(m.orientation_rad * z[:3]) @ true
    view["rotation"] = seen
    turn = yaw_of(seen) - yaw_of(true)
    context["part_yaw_rad"] = yaw_of(seen)
    context["part_tilt_rad"] = tilt_of(seen)
    period = yaw_period(str(view["shape"]))
    if period is not None:
        offset = math.radians(view["yaw_offset_deg"]) + turn
        view["yaw_offset_deg"] = math.degrees(_wrap(offset, period))
    if context.get("held"):
        tilt = float(context["in_hand_tilt_rad"])
        hand = np.array([[1.0, 0.0, 0.0], [0.0, math.cos(tilt), -math.sin(tilt)],
                         [0.0, math.sin(tilt), math.cos(tilt)]])
        seen_hand = rotation(m.in_hand_orientation_rad * z[3:]) @ hand
        context["in_hand_tilt_rad"] = math.acos(min(1.0, abs(float(seen_hand[2, 2]))))


# --- force and contact errors (item 09) ------------------------------------------

@channel("force", 2)
def _force(context: dict[str, Any], view: dict[str, Any], draw: Draw,
           m: ObservationModel) -> None:
    """The summed finger contact force (gain error: bias plus random
    fraction) and the slip estimated during the lift (additive). Readings
    stay non-negative; an unmeasured slip stays unmeasured.

    In this cell no controller reads a clamping-force or a contact flag at
    a choice point: the part is clamped after the last choice, and the
    grasp flag and closure count are discrete states. Those measurements
    belong to stage verification and the safety checks, which keep their
    own exact measurements, independent of what controllers observe."""
    if not context.get("held"):
        return
    z = draw["force"]
    gain = 1.0 + m.force_bias + m.force_fraction * float(z[0])
    context["finger_force_n"] = max(0.0, float(context["finger_force_n"]) * gain)
    slip = float(context.get("lift_slip_m", float("nan")))
    if not math.isnan(slip):
        context["lift_slip_m"] = max(0.0, slip + m.slip_m * float(z[1]))


# --- the levels used by the Phase 8 experiments (item 12) -------------------------
# Chosen as plausible for a camera-and-force-sensor cell before any run:
# mild about a well-calibrated stereo camera (2 mm, 1 degree) and a 5 %
# force sensor; larger about a poorly calibrated one (5 mm, 3 degrees), a
# 15 % force sensor reading 10 % low, and 0.1 s of latency. They are
# simulated levels, not measurements of real sensors.
MILD = ObservationModel(
    "mild", part_position_m=0.002, fixture_position_m=0.002, tcp_position_m=0.001,
    extent_m=0.001, orientation_rad=math.radians(1.0),
    in_hand_orientation_rad=math.radians(1.0), force_fraction=0.05,
    slip_m=0.0003)
LARGE = ObservationModel(
    "large", part_position_m=0.005, fixture_position_m=0.005, tcp_position_m=0.003,
    extent_m=0.002, orientation_rad=math.radians(3.0),
    in_hand_orientation_rad=math.radians(3.0), force_fraction=0.15,
    force_bias=-0.10, slip_m=0.001, delay_s=0.1)
LEVELS: dict[str, ObservationModel] = {m.name: m for m in (ACCURATE, MILD, LARGE)}
