"""Synthetic strategy experiences for the memory v3 unit tests."""

from dataclasses import replace
from typing import Any

from cnc_tending.memory.v3.experience import StrategyExperience
from cnc_tending.strategy.cell import versions
from cnc_tending.strategy.options import GRIP_VARIATIONS, options
from cnc_tending.strategy.parameters import ActionOption

CONTEXT: dict[str, Any] = {
    "shape": "billet", "extent_x_m": 0.07, "extent_y_m": 0.07, "extent_z_m": 0.07,
    "part_x_m": -0.48, "part_y_m": -0.18, "fixture_x_m": 0.30,
    "fixture_jaw_y_m": 0.035, "held": True, "lift_slip_m": 0.0006,
    "finger_force_n": 40.0, "in_hand_x_m": -0.0096, "in_hand_z_m": 0.0177,
    "part_tilt_rad": 0.002, "grasp_closures": 1}

_counter = [0]


def option(choice: str, name: str) -> ActionOption:
    if choice == "grip":
        return ActionOption(name, dict(GRIP_VARIATIONS)[name])
    return next(o for o in options(choice) if o.name == name)


def experience(choice: str, name: str, success: bool = True, *,
               configuration: str | None = None, time_s: float = 120.0,
               completed: bool | None = None, version: dict[str, str] | None = None,
               partition: str = "6c-population", **context: Any
               ) -> StrategyExperience:
    _counter[0] += 1
    n = _counter[0]
    done = success if completed is None else completed
    return StrategyExperience(
        f"e{n}:{choice}", f"e{n}", configuration or f"billet|{6200 + n}", 6200 + n,
        partition, choice, option(choice, name), "test", {**CONTEXT, **context},
        (name,), (name,), version or versions(), {}, success,
        "ok" if success else "failed", done, "completed" if done else "safe_stop",
        time_s, False)


def outdated(e: StrategyExperience) -> StrategyExperience:
    return replace(e, versions={**e.versions, "options": "options/1"})
