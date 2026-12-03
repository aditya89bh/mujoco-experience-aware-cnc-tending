"""Compose the untouched Menagerie Panda MJCF with a configurable workcell."""

from __future__ import annotations

import copy
import json
from importlib.resources import files
from xml.etree import ElementTree as ET

import mujoco

from cnc_tending.environment.configuration import (
    Material,
    WorkcellConfig,
    WorkpieceShape,
)
from cnc_tending.environment.io import config_from_dict, config_to_dict
from cnc_tending.robot.franka import TCP_OFFSET_M, TCP_SITE

CONFIG_TEXT = "cnc_workcell_config"

MATERIAL_COLORS: dict[Material, str] = {
    Material.ALUMINIUM: "0.82 0.56 0.22 1",
    Material.STEEL: "0.45 0.49 0.54 1",
    Material.POLYMER: "0.2 0.25 0.3 1",
}


def _values(values: tuple[float, ...]) -> str:
    return " ".join(format(value, ".12g") for value in values)


def _named(root: ET.Element, tag: str, name: str) -> ET.Element:
    result = root.find(f".//{tag}[@name='{name}']")
    if result is None:
        raise ValueError(f"MJCF is missing {tag} {name}")
    return result


def build_model(config: WorkcellConfig | None = None,
                showcase: bool = False,
                com_offset_m: tuple[float, float, float] | None = None
                ) -> mujoco.MjModel:
    """Build an independent model; upstream Panda files remain byte-for-byte intact.

    ``showcase`` adds visual-only machine dress for videos
    (``environment.showcase``); it changes no contact, collision or mass.
    ``com_offset_m`` (Phase 6C physical variations) gives the workpiece an
    explicit inertial frame whose centre of mass is offset from the part
    centre by that vector (part frame), with the part's mass and the
    inertia of its bounding solid; when None the model is unchanged."""
    config = config or WorkcellConfig()
    resources = files("cnc_tending.models")
    root = ET.fromstring(resources.joinpath("workcell.xml").read_text())
    root.set("model", "cnc_tending_franka_workcell")
    panda = ET.fromstring(resources.joinpath("franka/panda.xml").read_text())

    # Keep the workcell compiler; copy the Panda's class defaults and model sections.
    own_default = root.find("default")
    panda_default = panda.find("default")
    if own_default is None or panda_default is None:
        raise ValueError("missing MJCF defaults")
    for child in panda_default:
        own_default.append(copy.deepcopy(child))
    for tag in ("asset", "worldbody", "tendon", "equality", "actuator", "contact"):
        source = panda.find(tag)
        if source is None:
            continue
        target = root.find(tag)
        if target is None:
            target = ET.SubElement(root, tag)
        for child in source:
            item = copy.deepcopy(child)
            if tag == "asset" and item.tag == "mesh" and "file" in item.attrib:
                item.set("file", "franka/assets/" + item.attrib["file"])
            if tag == "worldbody" and item.get("name") == "link0":
                item.set("pos", _values(config.robot_base_m))
            target.append(item)

    # Force-limited finger servo. The Menagerie tendon servo (kp 100 N/m)
    # squeezed a 70 mm part with 1.75 N per finger, about its weight. The
    # control convention is kept: ctrl 0 closes, ctrl 255 opens to 40 mm per
    # finger. The tendon splits force 0.5/0.5, so its limit is twice the
    # per-finger force. Saturation clips servo damping; joint damping sets
    # the closing speed instead, as for the vise.
    grip = config.gripper
    kp = 1.0e4
    _named(root, "general", "actuator8").attrib.update({
        "gainprm": _values((kp * 0.04 / 255.0, 0.0, 0.0)),
        "biasprm": _values((0.0, -kp, 0.0)),
        "forcerange": _values((-2.0 * grip.force_n, 2.0 * grip.force_n)),
    })
    for name in ("finger_joint1", "finger_joint2"):
        _named(root, "joint", name).set(
            "damping", _values((grip.force_n / grip.closing_speed_m_s,)))

    # Tool centre point between the fingertip pads, in the hand (flange) frame.
    ET.SubElement(_named(root, "body", "hand"), "site", {
        "name": TCP_SITE, "pos": _values((0.0, 0.0, TCP_OFFSET_M)),
        "size": "0.004", "rgba": "1 0.1 0.1 1", "group": "4",
    })

    option = root.find("option")
    if option is None:
        raise ValueError("workcell option missing")
    option.set("timestep", _values((config.timestep_s,)))
    option.set("integrator", "implicitfast")
    option.set("solver", config.solver.value)
    # Elliptic friction cones plus the noslip post-solver remove the tangential
    # creep of MuJoCo's soft contacts under sustained sub-friction loads. With
    # pyramidal cones, low-friction clamps also reported inconsistent normal
    # forces. See docs/PHYSICS.md for the validation data.
    option.set("cone", "elliptic")
    option.set("noslip_iterations", str(config.noslip_iterations))

    workpiece = _named(root, "body", "raw_workpiece")
    workpiece.set("pos", _values(config.workpiece.initial_position_m))
    workpiece.set("quat", _values(config.workpiece.initial_quaternion))
    geom = _named(workpiece, "geom", "workpiece")
    geom.set("mass", _values((config.workpiece.mass_kg,)))
    geom.set("friction", _values((config.workpiece.friction, 0.1, 0.01)))
    # Torsional friction (condim 4) models the finite contact patch of the
    # fingertip pads: with condim 3 a part could pivot about the small-pad
    # contacts and moved up to 8.4 mm in the hand during transfers.
    geom.set("condim", "4")
    geom.set("rgba", MATERIAL_COLORS[config.workpiece.material])
    dx, dy, dz = config.workpiece.dimensions_m
    if config.workpiece.shape == WorkpieceShape.CYLINDER:
        geom.set("type", "cylinder")
        geom.set("size", _values((dx / 2, dz / 2)))
    elif config.workpiece.shape == WorkpieceShape.IRREGULAR:
        geom.set("type", "box")
        geom.set("size", _values((dx / 2, dy / 4, dz / 2)))
        geom.set("pos", _values((0.0, -dy / 4, 0.0)))
        geom.set("mass", _values((config.workpiece.mass_kg / 2,)))
        ET.SubElement(workpiece, "geom", {
            "name": "workpiece_lobe", "type": "box",
            "size": _values((dx / 4, dy / 2, dz / 2)),
            "pos": _values((dx / 4, 0.0, 0.0)),
            "mass": _values((config.workpiece.mass_kg / 2,)),
            "friction": _values((config.workpiece.friction, 0.1, 0.01)),
            "condim": "4",
            "rgba": MATERIAL_COLORS[config.workpiece.material],
        })
    else:
        geom.set("type", "box")
        geom.set("size", _values((dx / 2, dy / 2, dz / 2)))

    fixture_names = ("fixture_base", "vise_fixed_jaw")
    for name in fixture_names:
        item = _named(root, "geom", name)
        pos = tuple(float(v) for v in item.attrib["pos"].split())
        item.set("pos", _values((pos[0] + config.fixture.offset_m[0],
                                 pos[1] + config.fixture.offset_m[1], pos[2])))
    jaw = _named(root, "body", "vise_movable_jaw")
    pos = tuple(float(v) for v in jaw.attrib["pos"].split())
    jaw.set("pos", _values((pos[0] + config.fixture.offset_m[0],
                             pos[1] + config.fixture.offset_m[1], pos[2])))
    for name in ("vise_fixed_jaw", "jaw"):
        _named(root, "geom", name).set(
            "friction", _values((config.fixture.jaw_friction, 0.1, 0.01))
        )

    clamp = config.fixture.clamp_force_n
    _named(root, "general", "jaw_position").set(
        "forcerange", _values((-clamp, clamp)))
    _named(root, "joint", "jaw_slide").set(
        "damping", _values((clamp / config.fixture.jaw_closing_speed_m_s,)))

    # Embed the configuration so reset and experiment records can recover it.
    custom = ET.SubElement(root, "custom")
    ET.SubElement(custom, "text", {
        "name": CONFIG_TEXT,
        "data": json.dumps(config_to_dict(config), sort_keys=True),
    })

    if com_offset_m is not None:
        _set_inertial(_named(root, "body", "raw_workpiece"), config, com_offset_m)

    if showcase:
        from cnc_tending.environment.showcase import dress

        dress(root)

    assets = {
        "franka/assets/" + item.attrib["file"]: resources.joinpath(
            "franka/assets", item.attrib["file"]
        ).read_bytes()
        for item in panda.findall("./asset/mesh") if "file" in item.attrib
    }
    return mujoco.MjModel.from_xml_string(ET.tostring(root, encoding="unicode"), assets)


def _set_inertial(body: ET.Element, config: WorkcellConfig,
                  offset: tuple[float, float, float]) -> None:
    mass = config.workpiece.mass_kg
    dx, dy, dz = config.workpiece.dimensions_m
    if config.workpiece.shape == WorkpieceShape.CYLINDER:
        r = dx / 2
        inertia = (mass * (3 * r * r + dz * dz) / 12,) * 2 + (mass * r * r / 2,)
    else:
        inertia = (mass * (dy * dy + dz * dz) / 12, mass * (dx * dx + dz * dz) / 12,
                   mass * (dx * dx + dy * dy) / 12)
    ET.SubElement(body, "inertial", {"pos": _values(offset), "mass": _values((mass,)),
                                     "diaginertia": _values(inertia)})


def model_config(model: mujoco.MjModel) -> WorkcellConfig:
    """Return the configuration a model was built from."""
    index = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_TEXT, CONFIG_TEXT)
    if index < 0:
        raise ValueError("model was not built by cnc_tending.build_model")
    start = int(model.text_adr[index])
    raw = bytes(model.text_data[start:start + int(model.text_size[index]) - 1])
    return config_from_dict(json.loads(raw.decode()))
