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
"""

from __future__ import annotations

import mujoco

from cnc_tending.phase8.runner import CONFIG_HOOKS, MODEL_HOOKS, Configuration

DEGRADATION_VERSION = "wear/1"
FINGERS = ("left_finger", "right_finger")
CONDITIONS: dict[str, dict[str, float]] = {
    # end state of each condition (cycle CYCLES - 1); cycle 0 is new
    "grip-wear": {"pad_friction": 0.45},
}
NEW = {"pad_friction": 1.0}


def _wear(c: Configuration) -> dict[str, float]:
    return dict(c.wear)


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


CONFIG_HOOKS["wear"] = lambda config, c: config
MODEL_HOOKS["wear"] = _model
