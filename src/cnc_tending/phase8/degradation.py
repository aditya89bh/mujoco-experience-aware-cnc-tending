"""Items 30-34: gradual equipment degradation over repeated cycles.

**Gripping-surface wear (item 30).** ``pad_friction`` scales the friction
of the finger pads against the part. In the frozen model a contact takes
the larger friction of its two geoms, so a worn pad could never lower the
grip; the wear model therefore gives the pads contact priority (MuJoCo:
the higher-priority geom's friction, condim, solref and solimp govern the
contact) with the part's own friction vector times the wear factor, and
the part's condim 4. At factor 1 the pad-part contact parameters equal the
frozen ones (the pads already carry the part's friction, solref and
solimp); ``tests/test_phase8_degradation.py`` checks this. The range, 1.0
down to 0.45 of the part's friction, takes a dry aluminium contact (0.8)
to about 0.36, an oily one. This is a simulated wear rate, not a
measured industrial one.

**Other equipment conditions (item 31)**, all within the model's
validated ranges:

- ``gripper_force``: the finger force as a fraction of the 20 N
  setting (actuator performance), down to 0.75 (15 N, the validated
  minimum);
- ``clamp_force``: the vise clamp force as a fraction of 200 N (clamping
  performance), down to 0.5 (100 N);
- ``fixture_drift_m``: the vise's placement drifting along x (fixture
  alignment), up to 6 mm, on top of the configuration's own offset. The
  vise position is surveyed, so the cell plans to where the vise is.

**Sequences (item 32).** A sequence is ``CYCLES`` consecutive cycles of
one workpiece type, each a new part (its own seed and physical
variation) with the equipment one step more worn: the wear level rises
linearly from new (cycle 0) to the condition's end state (last cycle).
Every controller runs the same schedule with the same parts. Each cycle is
a fresh simulation of the cell in its worn state; nothing is carried from
one cycle's simulation to the next except, for the adaptive controllers,
the measured history.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import mujoco

from cnc_tending.environment.configuration import WorkcellConfig
from cnc_tending.phase8.runner import CONFIG_HOOKS, MODEL_HOOKS, Configuration

DEGRADATION_VERSION = "wear/1"
CYCLES = 8
FINGERS = ("left_finger", "right_finger")
CONDITIONS: dict[str, dict[str, float]] = {
    # end state of each condition (cycle CYCLES - 1); cycle 0 is new
    "grip-wear": {"pad_friction": 0.45},
    "equipment-wear": {"gripper_force": 0.75, "clamp_force": 0.5,
                       "fixture_drift_m": 0.006},
}
NEW = {"pad_friction": 1.0, "gripper_force": 1.0, "clamp_force": 1.0,
       "fixture_drift_m": 0.0}


def schedule(condition: str, cycles: int = CYCLES) -> list[dict[str, float]]:
    end = CONDITIONS[condition]
    out = []
    for c in range(cycles):
        level = c / (cycles - 1)
        out.append({k: round(NEW[k] + level * (v - NEW[k]), 6) for k, v in end.items()})
    return out


def _wear(c: Configuration) -> dict[str, float]:
    return dict(c.wear)


def _configure(config: WorkcellConfig, c: Configuration) -> WorkcellConfig:
    wear = _wear(c)
    if not wear:
        return config
    gripper, fixture = config.gripper, config.fixture
    if "gripper_force" in wear:
        gripper = replace(gripper, force_n=gripper.force_n * wear["gripper_force"])
    if "clamp_force" in wear:
        fixture = replace(fixture,
                          clamp_force_n=fixture.clamp_force_n * wear["clamp_force"])
    if wear.get("fixture_drift_m"):
        x, y = fixture.offset_m
        fixture = replace(fixture, offset_m=(x + wear["fixture_drift_m"], y))
    return replace(config, gripper=gripper, fixture=fixture)


def pad_geoms(model: mujoco.MjModel) -> list[int]:
    fingers = {model.body(name).id for name in FINGERS}
    return [i for i in range(model.ngeom) if model.geom_bodyid[i] in fingers
            and (model.geom_contype[i] or model.geom_conaffinity[i])]


def _model(model: mujoco.MjModel, c: Configuration) -> None:
    wear = _wear(c)
    if "pad_friction" not in wear:
        return
    part = model.geom("workpiece").id
    for g in pad_geoms(model):
        model.geom_priority[g] = 1
        model.geom_condim[g] = model.geom_condim[part]
        model.geom_friction[g] = model.geom_friction[part].copy()
        model.geom_friction[g][0] = model.geom_friction[part][0] * wear["pad_friction"]


CONFIG_HOOKS["wear"] = _configure
MODEL_HOOKS["wear"] = _model


def describe() -> dict[str, Any]:
    return {"version": DEGRADATION_VERSION, "cycles": CYCLES,
            "conditions": {k: schedule(k) for k in CONDITIONS}}
