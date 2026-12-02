"""Showcase rendering: a realistic-looking benchtop machining centre.

This adds *visual-only* geometry for videos and screenshots: a sheet-metal
cabinet with trim, a front fascia, a framed safety window and handle on
the sliding door, a spindle head parked at the tool-change position,
bellows way covers, a chip tray, a work light, a control pendant, a stack
light, and a workshop floor and backdrop.

Every added geom has ``contype=0``, ``conaffinity=0`` and zero mass, so it
takes part in no contact, no collision check and no dynamics; the
collision hull of the cell (the validated walls, roof, door, vise and
fixture) is unchanged and only made invisible where the dress covers it.
The showcase is off by default and is never used by experiments, so no
benchmark, baseline or memory result depends on it; a test checks that a
whole cycle is identical with and without it.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET

# Colours (RGBA) of an industrial benchtop mill.
CABINET = "0.86 0.87 0.88 1"     # light grey sheet metal
TRIM = "0.16 0.17 0.19 1"        # dark trim and base
ACCENT = "0.92 0.45 0.10 1"      # orange machine accent stripe
STEEL = "0.62 0.64 0.67 1"       # machined steel
GLASS = "0.55 0.72 0.85 0.22"    # polycarbonate window
SCREEN = "0.05 0.18 0.30 1"      # pendant screen
BELLOWS = "0.20 0.21 0.23 1"


def _geom(parent: ET.Element, name: str, kind: str, size: tuple[float, ...],
          pos: tuple[float, float, float], rgba: str, **extra: str) -> None:
    attrs = {"name": f"show_{name}", "type": kind,
             "size": " ".join(f"{v:.4f}" for v in size),
             "pos": " ".join(f"{v:.4f}" for v in pos), "rgba": rgba,
             "contype": "0", "conaffinity": "0", "mass": "0", "group": "1"}
    attrs.update(extra)
    ET.SubElement(parent, "geom", attrs)


def _find(root: ET.Element, tag: str, name: str) -> ET.Element:
    found = root.find(f".//{tag}[@name='{name}']")
    if found is None:
        raise ValueError(f"missing {tag} {name!r}")
    return found


def dress(root: ET.Element) -> None:
    """Add the visual machine and workshop to a workcell MJCF tree."""
    table = _find(root, "body", "table")
    world = root.find("worldbody")
    assert world is not None

    # Workshop: textured floor, backdrop, lights.
    asset = root.find("asset")
    if asset is None:
        asset = ET.SubElement(root, "asset")
    ET.SubElement(asset, "texture", {"name": "show_floor_tex", "type": "2d",
                                     "builtin": "checker", "width": "512",
                                     "height": "512", "rgb1": "0.30 0.31 0.33",
                                     "rgb2": "0.27 0.28 0.30"})
    ET.SubElement(asset, "material", {"name": "show_floor_mat",
                                      "texture": "show_floor_tex",
                                      "texrepeat": "8 8", "reflectance": "0.08"})
    ET.SubElement(asset, "texture", {"name": "show_sky", "type": "skybox",
                                     "builtin": "gradient", "width": "512",
                                     "height": "512", "rgb1": "0.42 0.46 0.52",
                                     "rgb2": "0.10 0.11 0.13"})
    ET.SubElement(asset, "material", {"name": "show_glow", "emission": "1"})
    ET.SubElement(asset, "material", {"name": "show_screen", "emission": "0.4"})
    floor = _find(root, "geom", "floor")
    floor.set("material", "show_floor_mat")
    floor.set("rgba", "1 1 1 1")
    _geom(world, "floor_line", "box", (1.2, 0.03, 0.0005), (0.0, -0.95, 0.0006),
          "0.95 0.75 0.10 1")
    for name, where, direction in (("key", "-1.2 -1.6 2.4", "0.45 0.6 -0.66"),
                                   ("fill", "1.5 -1.2 1.8", "-0.6 0.5 -0.6")):
        ET.SubElement(world, "light", {"name": f"show_{name}", "pos": where,
                                       "dir": direction, "diffuse": "0.55 0.55 0.55",
                                       "specular": "0.2 0.2 0.2",
                                       "castshadow": "true"})

    # Table: dark machine-bench look (the collision top is unchanged).
    _find(root, "geom", "table_top").set("rgba", "0.23 0.24 0.26 1")
    for i, (x, y) in enumerate(((-0.7, -0.45), (0.7, -0.45), (-0.7, 0.45),
                                (0.7, 0.45))):
        _geom(table, f"leg{i}", "box", (0.03, 0.03, 0.19), (x, y, -0.22), TRIM)

    # Hide the plain collision walls and roof: the dress covers them exactly.
    for name in ("machine_back", "machine_left", "machine_right", "machine_roof",
                 "machine_base"):
        _find(root, "geom", name).set("rgba", "0 0 0 0")

    cx, cy = 0.30, 0.04          # machine centre (table frame)
    # Cabinet: plinth, side and back panels, roof with a raised top cover.
    _geom(table, "plinth", "box", (0.275, 0.365, 0.045), (cx, cy, 0.065), TRIM)
    _geom(table, "accent", "box", (0.276, 0.004, 0.012), (cx, -0.33, 0.085), ACCENT)
    for side, x in (("left", 0.035), ("right", 0.565)):
        _geom(table, f"panel_{side}", "box", (0.02, 0.36, 0.305), (x, cy, 0.39),
              CABINET)
        _geom(table, f"edge_{side}_front", "box", (0.022, 0.012, 0.305),
              (x, -0.315, 0.39), TRIM)
    _geom(table, "panel_back", "box", (0.28, 0.02, 0.305), (cx, 0.38, 0.39), CABINET)
    _geom(table, "roof", "box", (0.28, 0.37, 0.02), (cx, cy, 0.705), CABINET)
    _geom(table, "top_cover", "box", (0.22, 0.25, 0.05), (cx, 0.12, 0.775), CABINET)
    _geom(table, "top_trim", "box", (0.222, 0.252, 0.006), (cx, 0.12, 0.728), TRIM)
    # Front fascia above the door opening, with the accent stripe and a badge.
    _geom(table, "fascia", "box", (0.28, 0.02, 0.035), (cx, -0.345, 0.69), CABINET)
    _geom(table, "fascia_stripe", "box", (0.281, 0.021, 0.006), (cx, -0.345, 0.66),
          ACCENT)
    _geom(table, "badge", "box", (0.06, 0.003, 0.012), (cx - 0.17, -0.366, 0.695),
          TRIM)
    # Stack light on the roof corner: green (ready), amber, red.
    _geom(table, "stack_pole", "cylinder", (0.008, 0.05), (0.52, 0.32, 0.77), TRIM)
    for i, rgba in enumerate(("0.1 0.8 0.25 1", "0.95 0.65 0.1 0.6",
                              "0.85 0.15 0.1 0.6")):
        _geom(table, f"stack_{i}", "cylinder", (0.018, 0.017),
              (0.52, 0.32, 0.835 + 0.036 * i), rgba)

    # Inside: bellows way covers and chip tray around the fixture, the spindle
    # head parked high at the back (tool-change position), and a work light.
    _geom(table, "bed", "box", (0.24, 0.30, 0.012), (cx, 0.02, 0.088), STEEL)
    for i in range(7):
        _geom(table, f"bellows{i}", "box", (0.235, 0.012, 0.008),
              (cx, 0.15 + 0.032 * i, 0.105), BELLOWS)
    _geom(table, "chip_tray", "box", (0.24, 0.035, 0.01), (cx, -0.28, 0.088), TRIM)
    _geom(table, "spindle_column", "box", (0.07, 0.05, 0.12), (cx, 0.32, 0.56),
          CABINET)
    _geom(table, "spindle_head", "box", (0.055, 0.06, 0.05), (cx, 0.27, 0.6), TRIM)
    _geom(table, "spindle_nose", "cylinder", (0.03, 0.035), (cx, 0.27, 0.52), STEEL)
    _geom(table, "tool_holder", "cylinder", (0.018, 0.02), (cx, 0.27, 0.465), STEEL)
    _geom(table, "tool", "cylinder", (0.006, 0.025), (cx, 0.27, 0.42),
          "0.85 0.75 0.30 1")
    # Interior work lighting (lights only render; they have no physics).
    for i, x in enumerate((cx - 0.12, cx + 0.12)):
        ET.SubElement(table, "light", {"name": f"show_inside{i}",
                                       "pos": f"{x:.3f} -0.15 0.66",
                                       "dir": "0 0.35 -1", "cutoff": "70",
                                       "diffuse": "0.55 0.55 0.5",
                                       "specular": "0.1 0.1 0.1",
                                       "castshadow": "false"})
    _geom(table, "work_light", "box", (0.18, 0.012, 0.005), (cx, -0.2, 0.68),
          "1 0.98 0.9 1", material="show_glow")

    # Control pendant on a swing arm at the front right.
    _geom(table, "pendant_arm", "cylinder", (0.012, 0.09), (0.63, -0.29, 0.62), TRIM,
          euler="0 0 0")
    _geom(table, "pendant", "box", (0.07, 0.022, 0.1), (0.66, -0.33, 0.5), TRIM,
          euler="0.25 0 0")
    _geom(table, "pendant_screen", "box", (0.05, 0.003, 0.045), (0.66, -0.355, 0.53),
          SCREEN, euler="0.25 0 0", material="show_screen")
    for i, rgba in enumerate(("0.1 0.75 0.2 1", "0.9 0.6 0.1 1",
                              "0.85 0.12 0.1 1")):
        _geom(table, f"button{i}", "cylinder", (0.008, 0.004),
              (0.63 + 0.03 * i, -0.36, 0.445), rgba, euler="1.32 0 0")

    # The sliding door: frame, safety window and handle move with it.
    door = _find(root, "body", "machine_door")
    _find(root, "geom", "door_panel").set("rgba", "0 0 0 0")
    _geom(door, "window", "box", (0.2, 0.004, 0.24), (0.0, -0.002, 0.0), GLASS)
    for name, size, pos in (("frame_top", (0.23, 0.014, 0.022), (0.0, 0.0, 0.258)),
                            ("frame_bottom", (0.23, 0.014, 0.022), (0.0, 0.0, -0.258)),
                            ("frame_left", (0.022, 0.014, 0.28), (-0.208, 0.0, 0.0)),
                            ("frame_right", (0.022, 0.014, 0.28), (0.208, 0.0, 0.0))):
        _geom(door, name, "box", size, pos, CABINET)
    _geom(door, "handle", "cylinder", (0.009, 0.12), (0.19, -0.04, 0.0), STEEL)
    for i, z in enumerate((-0.11, 0.11)):
        _geom(door, f"handle_mount{i}", "box", (0.008, 0.02, 0.008),
              (0.19, -0.022, z), STEEL)

    # Vise: machined-steel look (collision geometry unchanged).
    for name in ("vise_fixed_jaw", "jaw", "fixture_base"):
        _find(root, "geom", name).set("rgba", STEEL if name != "fixture_base"
                                      else "0.35 0.37 0.40 1")
