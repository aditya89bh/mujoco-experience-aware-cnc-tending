"""Item 36: a second workcell for experience transfer.

``cell-b`` is a second installation of the same cell: the same machine,
vise, gripper, trays and controllers, laid out differently. Its robot is
mounted elsewhere on the table and its vise sits off the first cell's
position. Both stay inside the regions the environment validates
(``environment.configuration``: robot base x in [-0.40, -0.10], y in
[-0.48, -0.35], z in [0.40, 0.45]; vise offset at most 30 mm per axis,
including the per-configuration fixture variation of up to 10 mm):

- robot base (-0.22, -0.44, 0.43) instead of (-0.25, -0.42, 0.41): 30 mm
  along +x, 20 mm along -y and 20 mm higher, so every reach, joint
  configuration and motion time differs;
- vise offset (+15 mm, -10 mm) from its nominal place, surveyed as in the
  first cell (the cell plans to where the vise is).

The mounting was chosen on development seeds with ``tuned-v3``
(``docs/data/phase8_workcell_probes.json``). A first choice, (-0.32, -0.37,
0.43), failed every probe before the grasp (arm self-collision or stalled
inverse kinematics while aligning over the tray), as did (-0.30, -0.42,
0.41) and (-0.28, -0.40, 0.42). (-0.25, -0.45, 0.41) and the chosen
mounting ran the cycle like the standard cell (the irregular part
completed; the billet stopped at the output tray, as it does in the
standard cell on that kind of seed). The chosen one differs from the
standard cell on all three axes. Feasibility was the only criterion; no
memory controller was run.

Every rule, check, interlock, option and limit is unchanged. The layout
is applied as a configuration hook, so the cell is built by the frozen
builder from a validated ``WorkcellConfig``; an out-of-region layout is
refused by the frozen validation.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from cnc_tending.environment.configuration import WorkcellConfig
from cnc_tending.phase8.runner import CONFIG_HOOKS, Configuration

WORKCELL_VERSION = "phase8-workcell/1"
LAYOUTS: dict[str, dict[str, Any]] = {
    "standard": {},
    "cell-b": {"robot_base_m": (-0.22, -0.44, 0.43),
               "fixture_offset_m": (0.015, -0.010)},
}


def _configure(config: WorkcellConfig, c: Configuration) -> WorkcellConfig:
    if c.layout == "standard":
        return config
    layout = LAYOUTS[c.layout]
    fixture = config.fixture
    if "fixture_offset_m" in layout:
        x, y = fixture.offset_m
        dx, dy = layout["fixture_offset_m"]
        fixture = replace(fixture, offset_m=(x + dx, y + dy))
    return replace(config, robot_base_m=layout.get("robot_base_m",
                                                   config.robot_base_m),
                   fixture=fixture)


CONFIG_HOOKS["layout"] = _configure


def describe() -> dict[str, Any]:
    return {"version": WORKCELL_VERSION,
            "layouts": {k: {n: list(v) for n, v in d.items()}
                        for k, d in LAYOUTS.items()}}
