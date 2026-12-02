"""Photoreal rendering of an exported episode in Blender (Cycles).

Rebuilds the cell from ``export_episode.py`` output with physically based
materials, places it in a procedural factory (concrete floor, safety
fencing, roller conveyor, pallets of stock, a row of identical machines,
columns, roof beams and lighting), animates every moving part from the
recorded MuJoCo poses, and renders with Cycles (GPU when available,
denoised). The motion is exactly the simulated motion; only appearance is
added. Everything is generated here: no external assets are needed.

Run with Blender 4.x (3.6+ should work):

    blender --background --python tools/blender/render_cell.py -- \\
        --scene results/blender/cycle --out results/blender/cycle/render --still 300

    blender --background --python tools/blender/render_cell.py -- \\
        --scene results/blender/cycle --out results/blender/cycle/render \\
        --samples 96 --video

``--still N`` renders one frame; without it the whole animation is
rendered (PNG frames, or an MP4 with ``--video``). ``--save`` also writes
the .blend file so the scene can be adjusted by hand.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import bpy
import numpy as np

# bmesh and mathutils come with bpy (the standalone bpy module only provides
# them once bpy is imported), so they are imported after it.
BLENDER = bpy.app.version_string
import bmesh  # noqa: E402
from mathutils import Euler, Vector  # noqa: E402

# ---------------------------------------------------------------- arguments


def parse() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(prog="render_cell.py")
    parser.add_argument("--scene", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--still", type=int, help="render only this frame (1-based)")
    parser.add_argument("--frames", help="frame range, e.g. 1-300")
    parser.add_argument("--samples", type=int, default=128)
    parser.add_argument("--width", type=int, default=1920)
    parser.add_argument("--height", type=int, default=1080)
    parser.add_argument("--video", action="store_true", help="write an MP4")
    parser.add_argument("--cpu", action="store_true", help="force CPU rendering")
    parser.add_argument("--save", action="store_true", help="also save the .blend")
    parser.add_argument("--camera", default="hero",
                        choices=["hero", "showcase", "door", "wide"])
    return parser.parse_args(argv)


# ---------------------------------------------------------------- materials


def _input(node: bpy.types.Node, names: tuple[str, ...], value: object) -> None:
    for name in names:
        if name in node.inputs:
            node.inputs[name].default_value = value
            return


def principled(name: str, rgba: tuple[float, ...], roughness: float = 0.5,
               metallic: float = 0.0, coat: float = 0.0, transmission: float = 0.0,
               emission: float = 0.0) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    colour = (*rgba[:3], 1.0)
    _input(bsdf, ("Base Color",), colour)
    _input(bsdf, ("Roughness",), roughness)
    _input(bsdf, ("Metallic",), metallic)
    _input(bsdf, ("Coat Weight", "Clearcoat"), coat)
    _input(bsdf, ("Transmission Weight", "Transmission"), transmission)
    _input(bsdf, ("IOR",), 1.5)
    if emission:
        _input(bsdf, ("Emission Color", "Emission"), colour)
        _input(bsdf, ("Emission Strength",), emission)
    return mat


def concrete() -> bpy.types.Material:
    mat = bpy.data.materials.new("concrete_floor")
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = nodes.get("Principled BSDF")
    noise = nodes.new("ShaderNodeTexNoise")
    _input(noise, ("Scale",), 6.0)
    _input(noise, ("Detail",), 12.0)
    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.10, 0.105, 0.11, 1)
    ramp.color_ramp.elements[1].color = (0.20, 0.20, 0.195, 1)
    links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    rough = nodes.new("ShaderNodeMapRange")
    _input(rough, ("To Min",), 0.35)
    _input(rough, ("To Max",), 0.75)
    links.new(noise.outputs["Fac"], rough.inputs["Value"])
    links.new(rough.outputs["Result"], bsdf.inputs["Roughness"])
    return mat


class Materials:
    """One material per (finish, colour)."""

    def __init__(self) -> None:
        self.cache: dict[tuple[str, tuple[float, ...]], bpy.types.Material] = {}

    def get(self, finish: str, rgba: list[float]) -> bpy.types.Material:
        key = (finish, tuple(round(c, 3) for c in rgba))
        if key in self.cache:
            return self.cache[key]
        name = f"{finish}_{len(self.cache)}"
        if finish == "glass":
            mat = principled(name, (0.85, 0.92, 0.97), roughness=0.02,
                             transmission=1.0)
        elif finish == "metal":
            mat = principled(name, rgba, roughness=0.22, metallic=1.0)
        elif finish == "paint":
            mat = principled(name, rgba, roughness=0.32, coat=0.4)
        elif finish == "glow":
            mat = principled(name, rgba, emission=12.0)
        elif finish == "screen":
            mat = principled(name, rgba, roughness=0.1, emission=3.0)
        elif finish == "robot":
            light = sum(rgba[:3]) / 3 > 0.5
            mat = principled(name, rgba, roughness=0.38 if light else 0.5,
                             coat=0.25 if light else 0.0)
        elif finish == "workpiece":
            mat = principled(name, (0.78, 0.79, 0.80), roughness=0.3, metallic=1.0)
        elif finish == "floor_mat":
            mat = concrete()
        else:  # satin trim, rubber, plastic
            mat = principled(name, rgba, roughness=0.55)
        self.cache[key] = mat
        return mat


# ---------------------------------------------------------------- geometry


def box_mesh(name: str, half: tuple[float, float, float]) -> bpy.types.Mesh:
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=2.0)
    bmesh.ops.scale(bm, vec=Vector(half), verts=bm.verts)
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=min(0.002, min(half) * 0.3),
                    segments=2, affect="EDGES")
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    return mesh


def cylinder_mesh(name: str, radius: float, half_height: float) -> bpy.types.Mesh:
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=48, radius1=radius,
                          radius2=radius, depth=2 * half_height)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    for poly in mesh.polygons:
        poly.use_smooth = abs(poly.normal.z) < 0.5
    return mesh


def sphere_mesh(name: str, radius: float) -> bpy.types.Mesh:
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=16, radius=radius)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    for poly in mesh.polygons:
        poly.use_smooth = True
    return mesh


def capsule_mesh(name: str, radius: float, half_height: float) -> bpy.types.Mesh:
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=False, segments=32, radius1=radius,
                          radius2=radius, depth=2 * half_height)
    for z in (-half_height, half_height):
        ret = bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=16,
                                        radius=radius)
        bmesh.ops.translate(bm, vec=Vector((0, 0, z)), verts=ret["verts"])
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    for poly in mesh.polygons:
        poly.use_smooth = True
    return mesh


def obj_mesh(name: str, path: Path) -> bpy.types.Mesh:
    verts, faces = [], []
    for line in path.read_text().splitlines():
        if line.startswith("v "):
            verts.append(tuple(float(v) for v in line.split()[1:4]))
        elif line.startswith("f "):
            faces.append(tuple(int(v.split("/")[0]) - 1 for v in line.split()[1:]))
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    for poly in mesh.polygons:
        poly.use_smooth = True
    return mesh


class Meshes:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.cache: dict[tuple[object, ...], bpy.types.Mesh] = {}

    def get(self, geom: dict[str, object]) -> bpy.types.Mesh | None:
        kind = str(geom["type"])
        size = [float(v) for v in geom["size"]]  # type: ignore[union-attr]
        key: tuple[object, ...] = (kind, geom.get("mesh"),
                                   *[round(v, 5) for v in size])
        if key in self.cache:
            return self.cache[key]
        name = f"{kind}_{len(self.cache)}"
        if kind == "box":
            mesh = box_mesh(name, (size[0], size[1], size[2]))
        elif kind == "cylinder":
            mesh = cylinder_mesh(name, size[0], size[1])
        elif kind == "sphere":
            mesh = sphere_mesh(name, size[0])
        elif kind == "capsule":
            mesh = capsule_mesh(name, size[0], size[1])
        elif kind == "mesh":
            mesh = obj_mesh(name, self.root / str(geom["mesh"]))
        else:
            return None
        self.cache[key] = mesh
        return mesh


def place(obj: bpy.types.Object, pos: list[float], quat: list[float]) -> None:
    obj.rotation_mode = "QUATERNION"
    obj.location = pos
    obj.rotation_quaternion = quat


def add_object(name: str, mesh: bpy.types.Mesh, mat: bpy.types.Material,
               collection: bpy.types.Collection) -> bpy.types.Object:
    obj = bpy.data.objects.new(name, mesh)
    if not obj.data.materials:
        obj.data.materials.append(mat)
    obj.material_slots[0].link = "OBJECT"
    obj.material_slots[0].material = mat
    collection.objects.link(obj)
    return obj


# ---------------------------------------------------------------- the cell

CELL_SKIP = {"floor", "show_floor_line"}


def build_cell(scene: dict[str, object], root: Path, mats: Materials,
               meshes: Meshes) -> tuple[list[bpy.types.Object | None],
                                        list[bpy.types.Object]]:
    cell = bpy.data.collections.new("cell")
    bpy.context.scene.collection.children.link(cell)
    moving: list[bpy.types.Object | None] = []
    machine: list[bpy.types.Object] = []
    geoms = scene["geoms"]  # type: ignore[index]
    count = max((g["moving"] for g in geoms), default=-1) + 1  # type: ignore[index]
    moving = [None] * count
    for geom in geoms:  # type: ignore[union-attr]
        if geom["name"] in CELL_SKIP or geom["type"] == "plane":
            continue
        mesh = meshes.get(geom)
        if mesh is None:
            continue
        mat = mats.get(geom["finish"], geom["rgba"])
        obj = add_object(geom["name"], mesh, mat, cell)
        place(obj, geom["pos"], geom["quat"])
        if geom["moving"] >= 0:
            moving[geom["moving"]] = obj
        elif str(geom["name"]).startswith("show_") and geom["body"] == "table":
            machine.append(obj)
    return moving, machine


def animate(moving: list[bpy.types.Object | None], motion: np.ndarray) -> None:
    """Pose the moving parts from the recorded MuJoCo motion on every frame."""
    def pose(scene: bpy.types.Scene, *_: object) -> None:
        frame = min(max(scene.frame_current - 1, 0), len(motion) - 1)
        for obj, row in zip(moving, motion[frame], strict=False):
            if obj is not None:
                obj.location = row[:3].tolist()
                obj.rotation_quaternion = row[3:].tolist()

    bpy.app.handlers.frame_change_pre.clear()
    bpy.app.handlers.frame_change_pre.append(pose)
    pose(bpy.context.scene)


# ---------------------------------------------------------------- the factory


Vec3 = tuple[float, float, float]


def cube(name: str, centre: Vec3, half: Vec3,
         mat: bpy.types.Material, col: bpy.types.Collection,
         rotation: tuple[float, float, float] = (0, 0, 0)) -> bpy.types.Object:
    obj = add_object(name, box_mesh(name, half), mat, col)
    obj.location = centre
    obj.rotation_euler = rotation
    return obj


def cyl(name: str, centre: tuple[float, float, float], radius: float, half: float,
        mat: bpy.types.Material, col: bpy.types.Collection,
        rotation: tuple[float, float, float] = (0, 0, 0)) -> bpy.types.Object:
    obj = add_object(name, cylinder_mesh(name, radius, half), mat, col)
    obj.location = centre
    obj.rotation_euler = rotation
    return obj


def fence_panel(name: str, a: tuple[float, float], b: tuple[float, float],
                mats: dict[str, bpy.types.Material], col: bpy.types.Collection,
                height: float = 2.0) -> None:
    """A welded-mesh safety fence panel between two posts."""
    (x0, y0), (x1, y1) = a, b
    length = math.hypot(x1 - x0, y1 - y0)
    angle = math.atan2(y1 - y0, x1 - x0)
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=max(2, int(length / 0.05)),
                          y_segments=int((height - 0.25) / 0.05), size=0.5)
    bmesh.ops.scale(bm, vec=Vector((length, height - 0.25, 1)), verts=bm.verts)
    bm.to_mesh(mesh)
    bm.free()
    panel = add_object(name, mesh, mats["mesh"], col)
    wire = panel.modifiers.new("wire", "WIREFRAME")
    wire.thickness = 0.004
    panel.location = ((x0 + x1) / 2, (y0 + y1) / 2, 0.15 + (height - 0.25) / 2)
    panel.rotation_euler = (math.pi / 2, 0, angle)
    for i, (x, y) in enumerate((a, b)):
        cube(f"{name}_post{i}", (x, y, height / 2), (0.03, 0.03, height / 2),
             mats["post"], col)
    frame_mid = ((x0 + x1) / 2, (y0 + y1) / 2)
    for j, z in enumerate((0.15, height - 0.1)):
        cube(f"{name}_rail{j}", (*frame_mid, z), (length / 2, 0.012, 0.012),
             mats["post_dark"], col, (0, 0, angle))


def factory(machine: list[bpy.types.Object]) -> None:
    col = bpy.data.collections.new("factory")
    bpy.context.scene.collection.children.link(col)
    m = {"floor": concrete(),
         "line": principled("line", (0.95, 0.72, 0.05), roughness=0.5),
         "mesh": principled("fence_mesh", (0.08, 0.08, 0.09), roughness=0.45,
                            metallic=0.6),
         "post": principled("fence_post", (0.95, 0.75, 0.05), roughness=0.4,
                            coat=0.3),
         "post_dark": principled("fence_rail", (0.12, 0.12, 0.13), roughness=0.4),
         "steel": principled("structural", (0.18, 0.22, 0.30), roughness=0.4,
                             metallic=0.7),
         "wall": principled("wall", (0.42, 0.44, 0.46), roughness=0.85),
         "window": principled("window", (0.85, 0.9, 1.0), emission=2.0),
         "roller": principled("roller", (0.72, 0.73, 0.75), roughness=0.25,
                              metallic=1.0),
         "conveyor": principled("conveyor", (0.10, 0.35, 0.62), roughness=0.35,
                                coat=0.3),
         "wood": principled("pallet", (0.55, 0.42, 0.26), roughness=0.75),
         "stock": principled("stock", (0.75, 0.76, 0.78), roughness=0.3,
                             metallic=1.0),
         "panel_light": principled("ceiling_light", (1.0, 0.98, 0.94),
                                   emission=8.0)}
    # Floor with painted walkway lines.
    floor = add_object("floor", box_mesh("floor", (20, 20, 0.01)), m["floor"], col)
    floor.location = (0, 0, -0.01)
    for name, centre, half in (("line_front", (0.3, -1.55, 0.001), (3.0, 0.04, 0.002)),
                               ("line_left", (-2.65, 1.0, 0.001), (0.04, 2.6, 0.002)),
                               ("aisle", (0.3, -3.2, 0.001), (12.0, 0.05, 0.002))):
        cube(name, centre, half, m["line"], col)
    # Safety fencing around the cell (front left open to the camera).
    posts = [(-1.7, -1.3), (-1.7, 0.0), (-1.7, 1.3), (-0.4, 1.3), (0.9, 1.3),
             (2.2, 1.3), (2.2, 0.0), (2.2, -1.3)]
    for i, (a, b) in enumerate(zip(posts, posts[1:], strict=False)):
        fence_panel(f"fence{i}", a, b, m, col)
    # Roller conveyor feeding stock into the cell from the left.
    y, z = 0.85, 0.72
    for side in (-0.22, 0.22):
        cube(f"conv_rail{side}", (-4.4, y + side, z), (2.6, 0.02, 0.06), m["conveyor"],
             col)
    for i in range(64):
        cyl(f"roller{i}", (-6.9 + 0.08 * i, y, z + 0.02), 0.024, 0.2, m["roller"], col,
            (math.pi / 2, 0, 0))
    for i, x in enumerate((-6.6, -5.2, -3.8, -2.4)):
        for side in (-0.2, 0.2):
            cube(f"conv_leg{i}{side}", (x, y + side, z / 2), (0.025, 0.025, z / 2),
                 m["steel"], col)
    for i, x in enumerate((-6.2, -5.4, -4.1, -2.9)):
        cube(f"tote{i}", (x, y, z + 0.1), (0.16, 0.12, 0.06), m["conveyor"], col)
        cube(f"tote_stock{i}", (x, y, z + 0.17), (0.035, 0.035, 0.035), m["stock"],
             col)
    # Pallets of bar stock.
    for p, (px, py) in enumerate(((-3.2, -0.9), (-3.2, 2.4), (3.4, 2.6))):
        for k in range(3):
            cube(f"pallet{p}_board{k}", (px, py - 0.4 + 0.4 * k, 0.07),
                 (0.6, 0.05, 0.05), m["wood"], col)
        cube(f"pallet{p}_deck", (px, py, 0.13), (0.6, 0.5, 0.015), m["wood"], col)
        for row in range(6):
            for layer in range(3):
                cube(f"pallet{p}_bar{row}{layer}",
                     (px, py - 0.4 + 0.16 * row, 0.19 + 0.09 * layer),
                     (0.55, 0.04, 0.04), m["stock"], col)
    # A row of identical machines across the aisle (linked copies).
    for n, (dx, dy) in enumerate(((-4.0, 4.6), (-1.2, 4.6), (1.6, 4.6), (4.4, 4.6))):
        for obj in machine:
            copy = obj.copy()
            copy.location = (obj.location[0] + dx, obj.location[1] + dy,
                             obj.location[2])
            col.objects.link(copy)
            copy.name = f"machine{n}_{obj.name}"
    # Building: columns, roof beams, ceiling lights, walls with windows.
    for i, x in enumerate((-8.0, -2.0, 4.0, 10.0)):
        for j, yy in enumerate((-6.0, 8.0)):
            cube(f"column{i}{j}", (x, yy, 4.0), (0.18, 0.18, 4.0), m["steel"], col)
        cube(f"beam{i}", (x, 1.0, 7.6), (0.12, 8.0, 0.3), m["steel"], col)
    for i, x in enumerate((-6.0, -1.0, 4.0, 9.0)):
        for j, yy in enumerate((-2.0, 2.5, 6.0)):
            cube(f"light{i}{j}", (x, yy, 6.4), (0.9, 0.18, 0.02), m["panel_light"], col)
    cube("back_wall", (1.0, 9.0, 4.0), (14.0, 0.1, 4.0), m["wall"], col)
    for i in range(7):
        cube(f"window{i}", (-10.0 + 3.6 * i, 8.88, 5.2), (1.4, 0.02, 0.9),
             m["window"], col)


# ---------------------------------------------------------------- camera, light


def camera(scene_data: dict[str, object], which: str) -> None:
    cam_spec = dict(scene_data["camera"])  # type: ignore[call-overload]
    presets = {"showcase": (cam_spec["lookat"], cam_spec["azimuth"],
                            cam_spec["elevation"], cam_spec["distance"]),
               "hero": ([0.12, -0.12, 0.78], 118.0, -13.0, 2.55),
               "door": ([0.22, -0.2, 0.95], 100.0, -12.0, 1.7),
               "wide": ([0.0, 0.5, 1.2], 118.0, -16.0, 7.5)}
    lookat, az, el, dist = presets[which]
    az, el = math.radians(az), math.radians(el)
    forward = Vector((math.cos(el) * math.cos(az), math.cos(el) * math.sin(az),
                      math.sin(el)))
    target = Vector([float(v) for v in lookat])
    position = target - dist * forward
    data = bpy.data.cameras.new("camera")
    data.sensor_fit = "VERTICAL"
    data.angle = math.radians(42.0)
    data.dof.use_dof = True
    data.dof.focus_distance = dist
    data.dof.aperture_fstop = 4.0
    cam = bpy.data.objects.new("camera", data)
    bpy.context.scene.collection.objects.link(cam)
    cam.location = position
    cam.rotation_mode = "QUATERNION"
    cam.rotation_quaternion = (-forward).to_track_quat("Z", "Y")
    bpy.context.scene.camera = cam


def lighting() -> None:
    world = bpy.data.worlds.new("world")
    bpy.context.scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    _input(bg, ("Color",), (0.55, 0.58, 0.62, 1))
    _input(bg, ("Strength",), 0.15)
    for name, loc, size, power, rot in (
            ("key", (-1.5, -2.5, 4.5), 2.0, 450.0, (0.55, 0.0, -0.5)),
            ("fill", (3.5, -1.0, 3.5), 2.5, 120.0, (0.7, 0.0, 1.0)),
            ("top", (0.3, 0.0, 5.5), 3.0, 300.0, (0.0, 0.0, 0.0))):
        light = bpy.data.lights.new(name, "AREA")
        light.energy = power
        light.size = size
        light.color = (1.0, 0.97, 0.92) if name != "fill" else (0.9, 0.95, 1.0)
        obj = bpy.data.objects.new(name, light)
        obj.location = loc
        obj.rotation_euler = Euler(rot)
        bpy.context.scene.collection.objects.link(obj)


def render_settings(args: argparse.Namespace, frames: int) -> None:
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = args.samples
    scene.cycles.use_denoising = True
    scene.cycles.use_adaptive_sampling = True
    scene.render.resolution_x, scene.render.resolution_y = args.width, args.height
    scene.render.resolution_percentage = 100
    scene.render.fps = 30
    scene.frame_start, scene.frame_end = 1, frames
    if args.frames:
        lo, hi = (int(v) for v in args.frames.split("-"))
        scene.frame_start, scene.frame_end = lo, hi
    try:
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "AgX - Medium High Contrast"
    except TypeError:
        scene.view_settings.view_transform = "Filmic"
    scene.view_settings.exposure = -0.4
    scene.cycles.device = "CPU"
    if not args.cpu:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        for kind in ("OPTIX", "CUDA", "HIP", "METAL", "ONEAPI"):
            try:
                prefs.compute_device_type = kind
            except TypeError:
                continue
            prefs.get_devices()
            gpus = [d for d in prefs.devices if d.type != "CPU"]
            if gpus:
                for device in prefs.devices:
                    device.use = device.type != "CPU"
                scene.cycles.device = "GPU"
                print(f"rendering on {kind}: {[d.name for d in gpus]}")
                break
    if scene.cycles.device == "CPU":
        print("rendering on CPU")


def main() -> None:
    args = parse()
    root = args.scene
    scene_data = json.loads((root / "scene.json").read_text())
    motion = np.load(root / "motion.npy")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mats, meshes = Materials(), Meshes(root)
    moving, machine = build_cell(scene_data, root, mats, meshes)
    factory(machine)
    camera(scene_data, args.camera)
    lighting()
    render_settings(args, len(motion))
    animate(moving, motion)
    args.out.mkdir(parents=True, exist_ok=True)
    if args.save:
        bpy.ops.wm.save_as_mainfile(filepath=str((args.out / "cell.blend").resolve()))
    scene = bpy.context.scene
    if args.still:
        scene.frame_set(args.still)
        scene.render.image_settings.file_format = "PNG"
        still = args.out / f"still_{args.still:04d}.png"
        scene.render.filepath = str(still.resolve())
        bpy.ops.render.render(write_still=True)
        print("wrote", scene.render.filepath)
        return
    if args.video:
        scene.render.image_settings.file_format = "FFMPEG"
        scene.render.ffmpeg.format = "MPEG4"
        scene.render.ffmpeg.codec = "H264"
        scene.render.ffmpeg.constant_rate_factor = "HIGH"
        scene.render.filepath = str((args.out / "cell.mp4").resolve())
    else:
        scene.render.image_settings.file_format = "PNG"
        scene.render.filepath = str((args.out / "frames" / "frame_").resolve())
    bpy.ops.render.render(animation=True)
    print("rendered to", scene.render.filepath)


if __name__ == "__main__":
    main()
