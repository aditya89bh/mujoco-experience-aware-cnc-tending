"""Showcase rendering: a realistic-looking compact vertical machining centre.

This adds *visual-only* geometry for videos and screenshots, styled on a
compact VMC: a floor-standing pedestal with a stainless band, an enclosure
with a sloped front header, a large glazed sliding door with a vertical
handle and safety labels that slides behind a fixed glazed side section,
side windows, a cable carrier and spindle motor housing on the roof, a
control cabinet with screen, keypad and emergency stop under a stack
light, and inside a spindle head parked at tool change, bellows covers,
a chip tray and work lights. The robot's table is shown as a separate
steel bench. The design is original (no third-party CAD).

Every added geom has ``contype=0``, ``conaffinity=0`` and zero mass, so it
takes part in no contact, no collision check and no dynamics. The
validated collision hull of the cell (table, walls, roof, door, vise,
fixture) is unchanged; where the dress covers it, it is only made
invisible. The showcase is off by default and never used by experiments;
``tests/test_showcase.py`` checks that a whole recovery episode is
bit-identical with and without it.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET

CABINET = "0.88 0.89 0.90 1"     # light grey sheet metal
CABINET_SHADE = "0.80 0.81 0.83 1"
TRIM = "0.15 0.16 0.18 1"        # dark trim
STAINLESS = "0.55 0.56 0.58 1"
STEEL = "0.62 0.64 0.67 1"       # machined steel
GLASS = "0.60 0.74 0.85 0.20"    # polycarbonate window
SCREEN = "0.08 0.22 0.38 1"
BELLOWS = "0.20 0.21 0.23 1"
WARNING = "0.98 0.78 0.05 1"
RED = "0.85 0.10 0.08 1"

Vec = tuple[float, float, float]

# Surface finish per colour (rendering only): painted sheet metal is glossy,
# steel is brushed and reflective, glass is clear with strong highlights.
FINISH = {CABINET: "show_paint", CABINET_SHADE: "show_paint", TRIM: "show_satin",
          STAINLESS: "show_metal", STEEL: "show_metal", GLASS: "show_glass",
          BELLOWS: "show_satin", WARNING: "show_paint", RED: "show_paint"}


def _geom(parent: ET.Element, name: str, kind: str, size: tuple[float, ...],
          pos: Vec, rgba: str, **extra: str) -> None:
    attrs = {"name": f"show_{name}", "type": kind,
             "size": " ".join(f"{v:.4f}" for v in size),
             "pos": " ".join(f"{v:.4f}" for v in pos), "rgba": rgba,
             "contype": "0", "conaffinity": "0", "mass": "0", "group": "1"}
    if rgba in FINISH:
        attrs["material"] = FINISH[rgba]
    attrs.update(extra)
    ET.SubElement(parent, "geom", attrs)


def _box(parent: ET.Element, name: str, lo: Vec, hi: Vec, rgba: str,
         **extra: str) -> None:
    """An axis-aligned box from its two corners."""
    size = ((hi[0] - lo[0]) / 2, (hi[1] - lo[1]) / 2, (hi[2] - lo[2]) / 2)
    centre = ((hi[0] + lo[0]) / 2, (hi[1] + lo[1]) / 2, (hi[2] + lo[2]) / 2)
    _geom(parent, name, "box", size, centre, rgba, **extra)


def _find(root: ET.Element, tag: str, name: str) -> ET.Element:
    found = root.find(f".//{tag}[@name='{name}']")
    if found is None:
        raise ValueError(f"missing {tag} {name!r}")
    return found


def _workshop(root: ET.Element, world: ET.Element) -> None:
    asset = root.find("asset")
    if asset is None:
        asset = ET.SubElement(root, "asset")
    ET.SubElement(asset, "texture", {"name": "show_floor_tex", "type": "2d",
                                     "builtin": "checker", "width": "512",
                                     "height": "512", "rgb1": "0.33 0.34 0.36",
                                     "rgb2": "0.29 0.30 0.32"})
    ET.SubElement(asset, "material", {"name": "show_floor_mat",
                                      "texture": "show_floor_tex",
                                      "texrepeat": "10 10", "reflectance": "0.12",
                                      "specular": "0.3", "shininess": "0.6"})
    ET.SubElement(asset, "texture", {"name": "show_sky", "type": "skybox",
                                     "builtin": "gradient", "width": "512",
                                     "height": "512", "rgb1": "0.55 0.58 0.62",
                                     "rgb2": "0.16 0.17 0.19"})
    for name, spec in (("show_paint", ("0.55", "0.7", "0.04")),
                       ("show_satin", ("0.25", "0.3", "0.0")),
                       ("show_metal", ("0.9", "0.85", "0.18")),
                       ("show_glass", ("1.0", "0.95", "0.12"))):
        ET.SubElement(asset, "material", {"name": name, "specular": spec[0],
                                          "shininess": spec[1],
                                          "reflectance": spec[2]})
    ET.SubElement(asset, "material", {"name": "show_glow", "emission": "1"})
    ET.SubElement(asset, "material", {"name": "show_screen", "emission": "0.5"})
    floor = _find(root, "geom", "floor")
    floor.set("material", "show_floor_mat")
    floor.set("rgba", "1 1 1 1")
    _geom(world, "floor_line", "box", (1.6, 0.03, 0.0005), (0.25, -1.0, 0.0006),
          WARNING)
    for name, where, direction in (("key", "-1.0 -1.8 2.6", "0.4 0.65 -0.65"),
                                   ("fill", "2.0 -1.4 2.0", "-0.65 0.5 -0.55")):
        ET.SubElement(world, "light", {"name": f"show_{name}", "pos": where,
                                       "dir": direction, "diffuse": "0.55 0.55 0.55",
                                       "specular": "0.2 0.2 0.2",
                                       "castshadow": "true"})


def _enclosure(table: ET.Element, top: float) -> None:
    # Pedestal: floor-standing base cabinet with a stainless band on top.
    floor_z = -0.38
    _box(table, "pedestal", (0.0, -0.36, floor_z + 0.03), (1.26, 0.42, 0.03), CABINET)
    _box(table, "pedestal_toe", (0.02, -0.34, floor_z), (1.24, 0.40, floor_z + 0.03),
         TRIM)
    _box(table, "pedestal_seam", (0.0, -0.362, -0.10), (1.26, -0.358, -0.096),
         CABINET_SHADE)
    for i, x in enumerate((0.25, 0.6, 0.95)):
        _box(table, f"pedestal_screw{i}", (x - 0.006, -0.364, -0.04),
             (x + 0.006, -0.36, -0.028), TRIM)
    _box(table, "band", (0.0, -0.40, 0.03), (1.03, 0.42, 0.10), STAINLESS)
    _box(table, "base_trim", (0.0, -0.405, 0.095), (1.03, 0.42, 0.10), TRIM)
    # Walls, side window, roof.
    _box(table, "wall_left", (0.025, -0.347, 0.10), (0.055, 0.39, top), CABINET)
    _box(table, "wall_back", (0.025, 0.36, 0.10), (1.03, 0.39, top), CABINET)
    _box(table, "wall_right", (0.99, -0.347, 0.10), (1.03, 0.39, top), CABINET)
    _box(table, "side_window", (1.03, -0.12, 0.22), (1.034, 0.24, 0.66), GLASS)
    _box(table, "side_window_frame", (1.028, -0.135, 0.205), (1.032, 0.255, 0.675),
         TRIM)
    _box(table, "side_button", (1.03, 0.30, 0.40), (1.04, 0.33, 0.43), RED)
    _box(table, "roof", (0.025, -0.31, top), (1.03, 0.39, top + 0.03), CABINET)
    # Front: header strip, left pillar and sill around the door opening, all
    # flush with the door plane (the arm passes close in front of it).
    _box(table, "header_face", (0.025, -0.365, 0.664), (1.03, -0.348, 0.672),
         CABINET)
    _box(table, "roof_front", (0.025, -0.348, 0.664), (1.03, -0.31, 0.672), CABINET)
    _box(table, "header_trim", (0.025, -0.367, 0.668), (1.03, -0.365, 0.674), TRIM)
    _box(table, "pillar_left", (0.025, -0.365, 0.10), (0.068, -0.348, 0.67), CABINET)
    _box(table, "sill", (0.025, -0.365, 0.10), (1.03, -0.348, 0.115), CABINET)
    # Fixed glazed section right of the door; the door slides behind it.
    _box(table, "fixed_glass", (0.56, -0.360, 0.15), (0.97, -0.356, 0.64), GLASS)
    for name, lo, hi in (("fixed_top", (0.535, -0.365, 0.64), (1.03, -0.352, 0.67)),
                         ("fixed_bottom", (0.535, -0.365, 0.115),
                          (1.03, -0.352, 0.15)),
                         ("fixed_left", (0.535, -0.365, 0.115), (0.56, -0.352, 0.67)),
                         ("fixed_right", (0.97, -0.365, 0.115), (1.03, -0.352, 0.67))):
        _box(table, name, lo, hi, CABINET)
    # Safety labels on the fixed section.
    for i, x in enumerate((0.80, 0.86)):
        _box(table, f"label{i}", (x, -0.369, 0.585), (x + 0.045, -0.365, 0.63),
             WARNING)
        _box(table, f"label_mark{i}", (x + 0.012, -0.370, 0.597),
             (x + 0.033, -0.366, 0.618), TRIM)
    # Roof equipment: spindle motor housing and the cable carrier.
    _box(table, "motor_housing", (0.20, 0.12, top + 0.03), (0.42, 0.38, top + 0.13),
         CABINET_SHADE)
    _box(table, "motor_cap", (0.24, 0.16, top + 0.13), (0.38, 0.34, top + 0.16), TRIM)
    for i in range(9):
        x = 0.45 + 0.045 * i
        _box(table, f"carrier{i}", (x, 0.30, top + 0.03), (x + 0.04, 0.36, top + 0.07),
             TRIM)
    _geom(table, "carrier_loop", "cylinder", (0.035, 0.03), (0.86, 0.33, top + 0.07),
          TRIM, euler="1.5708 0 0")


def _control_cabinet(table: ET.Element, top: float) -> None:
    _box(table, "control_cabinet", (1.03, -0.46, 0.18), (1.25, -0.24, top),
         CABINET_SHADE)
    _geom(table, "control_skirt", "box", (0.11, 0.08, 0.015), (1.14, -0.32, 0.15),
          CABINET_SHADE, euler="0.6 0 0")
    _box(table, "screen_bezel", (1.06, -0.465, 0.56), (1.22, -0.46, 0.72), TRIM)
    _box(table, "screen", (1.075, -0.467, 0.585), (1.205, -0.464, 0.70), SCREEN,
         material="show_screen")
    for row in range(4):
        for col in range(6):
            x, z = 1.07 + 0.024 * col, 0.36 + 0.035 * row
            _box(table, f"key{row}{col}", (x, -0.468, z), (x + 0.018, -0.46, z + 0.024),
                 "0.30 0.32 0.36 1" if row else "0.85 0.86 0.88 1")
    _box(table, "estop_plate", (1.07, -0.468, 0.26), (1.13, -0.46, 0.32), WARNING)
    _geom(table, "estop", "cylinder", (0.02, 0.012), (1.10, -0.478, 0.29), RED,
          euler="1.5708 0 0")
    for i, rgba in enumerate(("0.1 0.75 0.2 1", "0.95 0.95 0.95 1")):
        _geom(table, f"button{i}", "cylinder", (0.01, 0.006),
              (1.17 + 0.03 * i, -0.468, 0.29), rgba, euler="1.5708 0 0")
    _geom(table, "stack_pole", "cylinder", (0.008, 0.04), (1.14, -0.35, top + 0.04),
          TRIM)
    for i, rgba in enumerate(("0.1 0.8 0.25 1", "0.95 0.65 0.1 0.6", RED)):
        _geom(table, f"stack_{i}", "cylinder", (0.017, 0.016),
              (1.14, -0.35, top + 0.095 + 0.034 * i), rgba)


def _interior(table: ET.Element) -> None:
    cx = 0.30
    _box(table, "bed", (0.06, -0.33, 0.10), (0.54, 0.36, 0.115), STEEL)
    for i in range(7):
        y = 0.15 + 0.032 * i
        _box(table, f"bellows{i}", (0.07, y, 0.115), (0.53, y + 0.024, 0.13), BELLOWS)
    _box(table, "chip_tray", (0.07, -0.33, 0.115), (0.53, -0.25, 0.125), TRIM)
    _box(table, "spindle_column", (cx - 0.08, 0.28, 0.40), (cx + 0.08, 0.355, 0.67),
         CABINET_SHADE)
    _box(table, "spindle_head", (cx - 0.06, 0.19, 0.55), (cx + 0.06, 0.33, 0.66), TRIM)
    _geom(table, "spindle_nose", "cylinder", (0.03, 0.035), (cx, 0.26, 0.515), STEEL)
    _geom(table, "tool_holder", "cylinder", (0.018, 0.02), (cx, 0.26, 0.46), STEEL)
    _geom(table, "tool", "cylinder", (0.006, 0.025), (cx, 0.26, 0.415),
          "0.85 0.75 0.30 1")
    for i, x in enumerate((cx - 0.12, cx + 0.12)):
        ET.SubElement(table, "light", {"name": f"show_inside{i}",
                                       "pos": f"{x:.3f} -0.15 0.64",
                                       "dir": "0 0.35 -1", "cutoff": "70",
                                       "diffuse": "0.6 0.6 0.55",
                                       "specular": "0.1 0.1 0.1",
                                       "castshadow": "false"})
    _box(table, "work_light", (cx - 0.18, -0.21, 0.655), (cx + 0.18, -0.19, 0.665),
         "1 0.98 0.9 1", material="show_glow")


def _door(root: ET.Element) -> None:
    door = _find(root, "body", "machine_door")
    _find(root, "geom", "door_panel").set("rgba", "0 0 0 0")
    _geom(door, "window", "box", (0.18, 0.004, 0.22), (0.0, -0.004, 0.01), GLASS)
    for name, size, where in (
            ("frame_top", (0.235, 0.016, 0.035), (0.0, 0.0, 0.25)),
            ("frame_bottom", (0.235, 0.016, 0.03), (0.0, 0.0, -0.255)),
            ("frame_left", (0.035, 0.016, 0.285), (-0.2, 0.0, 0.0)),
            ("frame_right", (0.05, 0.016, 0.285), (0.185, 0.0, 0.0))):
        _geom(door, name, "box", size, where, CABINET)
    _geom(door, "handle", "cylinder", (0.01, 0.11), (0.175, -0.045, 0.0), STEEL)
    for i, z in enumerate((-0.1, 0.1)):
        _geom(door, f"handle_mount{i}", "box", (0.008, 0.016, 0.008),
              (0.175, -0.026, z), STEEL)
    _geom(door, "door_label", "box", (0.02, 0.002, 0.02), (0.185, -0.018, 0.2),
          WARNING)


def dress(root: ET.Element) -> None:
    """Add the visual machine and workshop to a workcell MJCF tree."""
    table = _find(root, "body", "table")          # table frame: top surface z 0.03
    world = root.find("worldbody")
    assert world is not None
    _workshop(root, world)

    # The collision table top stays; it is shown as a steel robot bench on
    # the left and the machine pedestal on the right.
    _find(root, "geom", "table_top").set("rgba", "0 0 0 0")
    _box(table, "bench_top", (-0.75, -0.5, 0.0), (0.0, 0.5, 0.03), "0.24 0.25 0.27 1")
    _box(table, "bench_frame", (-0.74, -0.49, -0.06), (-0.01, 0.49, 0.0), TRIM)
    for i, (x, y) in enumerate(((-0.71, -0.46), (-0.04, -0.46), (-0.71, 0.46),
                                (-0.04, 0.46))):
        _geom(table, f"bench_leg{i}", "box", (0.025, 0.025, 0.16), (x, y, -0.22),
              TRIM)
    # Hide the plain collision walls and roof: the enclosure covers them.
    for name in ("machine_back", "machine_left", "machine_right", "machine_roof",
                 "machine_base"):
        _find(root, "geom", name).set("rgba", "0 0 0 0")

    top = 0.675                                   # roof slab top = collision roof top
    _enclosure(table, top)
    _control_cabinet(table, top)
    _interior(table)
    _door(root)
    # Vise: machined-steel look (collision geometry unchanged).
    for name in ("vise_fixed_jaw", "jaw"):
        _find(root, "geom", name).set("rgba", STEEL)
    _find(root, "geom", "fixture_base").set("rgba", "0.35 0.37 0.40 1")
