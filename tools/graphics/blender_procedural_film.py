"""Pure-Python zero-GUI bmesh + bpy.data procedural animated film generator."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

from tools.base_tool import (
    BaseTool,
    Determinism,
    ExecutionMode,
    ResourceProfile,
    ToolResult,
    ToolRuntime,
    ToolStability,
    ToolStatus,
    ToolTier,
)
from tools.graphics.blender_world import find_blender


VALID_PRESETS = ("badger_stationmaster", "lighthouse")
VALID_ENGINES = ("CYCLES", "BLENDER_EEVEE_NEXT")


def _parse_resolution(inputs: dict[str, Any]) -> tuple[int, int]:
    """Normalize resolution from ``resolution`` ([w, h] or 'WxH') or ``width``/``height``."""
    res = inputs.get("resolution")
    if isinstance(res, (list, tuple)) and len(res) == 2:
        return max(64, int(res[0])), max(64, int(res[1]))
    if isinstance(res, str) and "x" in res.lower():
        parts = res.lower().split("x", 1)
        return max(64, int(parts[0].strip())), max(64, int(parts[1].strip()))
    width = int(inputs.get("width") or 1920)
    height = int(inputs.get("height") or 1080)
    return max(64, width), max(64, height)


_SHARED_BPY_PRELUDE = '''#!/usr/bin/env python3
"""Auto-generated zero-GUI bmesh + bpy.data procedural animated film script."""

from __future__ import annotations

import argparse
import math
import random
import sys
from pathlib import Path
from typing import Any, Iterable, Tuple

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector


def _iter_action_fcurves(action: Any) -> Iterable[Any]:
    """Yield FCurves across both legacy and Blender 4.4+ layered actions."""
    if action is None:
        return
    if hasattr(action, "fcurves") and len(action.fcurves) > 0:
        for fc in action.fcurves:
            yield fc
        return
    if hasattr(action, "layers"):
        for layer in action.layers:
            for strip in getattr(layer, "strips", ()):
                for cbag in getattr(strip, "channelbags", ()):
                    for fc in getattr(cbag, "fcurves", ()):
                        yield fc


def _apply_bezier_auto_clamped(targets: Iterable[Any]) -> None:
    """Force BEZIER + AUTO_CLAMPED handles on every animated FCurve keyframe."""
    for target in targets:
        anim = getattr(target, "animation_data", None)
        if anim and anim.action:
            for fc in _iter_action_fcurves(anim.action):
                for kp in fc.keyframe_points:
                    kp.interpolation = "BEZIER"
                    kp.handle_left_type = "AUTO_CLAMPED"
                    kp.handle_right_type = "AUTO_CLAMPED"


def _frame_at(start_frame: int, end_frame: int, t: float) -> int:
    """Map normalized [0.0, 1.0] progress onto [start_frame, end_frame]."""
    span = max(0, end_frame - start_frame)
    return int(round(start_frame + span * max(0.0, min(1.0, t))))


def reset_scene(
    *,
    fps: int,
    start_frame: int,
    end_frame: int,
    width: int,
    height: int,
    resolution_percentage: int,
    samples: int,
    engine: str,
    cycles_device: str,
) -> bpy.types.Scene:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = engine
    if engine == "CYCLES":
        requested = (cycles_device or "CPU").upper()
        if requested in ("METAL", "GPU") and sys.platform == "darwin":
            try:
                prefs = bpy.context.preferences.addons["cycles"].preferences
                prefs.compute_device_type = "METAL"
                prefs.get_devices()
                for d in prefs.devices:
                    d.use = d.type == "METAL"
                sc.cycles.device = "GPU"
            except Exception:
                sc.cycles.device = "CPU"
        else:
            sc.cycles.device = requested
        sc.cycles.samples = samples
        sc.cycles.use_denoising = True
        sc.cycles.max_bounces = 8
        sc.cycles.volume_bounces = 2
    elif hasattr(sc, "eevee"):
        if hasattr(sc.eevee, "taa_render_samples"):
            sc.eevee.taa_render_samples = samples
    sc.render.resolution_x = width
    sc.render.resolution_y = height
    sc.render.resolution_percentage = resolution_percentage
    sc.render.fps = fps
    sc.frame_start = start_frame
    sc.frame_end = end_frame
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
    sc.view_settings.exposure = 0.25
    return sc


def make_mat(
    name: str,
    color: Tuple[float, float, float, float],
    rough: float = 0.5,
    metal: float = 0.0,
    emit: Tuple[float, float, float, float] = (0.0, 0.0, 0.0, 1.0),
    emit_str: float = 0.0,
    trans: float = 0.0,
    alpha: float = 1.0,
    bump_scale: float = 0.0,
    bump_str: float = 0.2,
) -> bpy.types.Material:
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = color
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    emit_key = "Emission Color" if "Emission Color" in bsdf.inputs else "Emission"
    bsdf.inputs[emit_key].default_value = emit
    bsdf.inputs["Emission Strength"].default_value = emit_str
    if "Transmission Weight" in bsdf.inputs:
        bsdf.inputs["Transmission Weight"].default_value = trans
    if alpha < 1.0 and "Alpha" in bsdf.inputs:
        bsdf.inputs["Alpha"].default_value = alpha
    if bump_scale > 0.0:
        tc = nt.nodes.new("ShaderNodeTexCoord")
        ns = nt.nodes.new("ShaderNodeTexNoise")
        bp = nt.nodes.new("ShaderNodeBump")
        ns.inputs["Scale"].default_value = bump_scale
        ns.inputs["Detail"].default_value = 6.0
        bp.inputs["Strength"].default_value = bump_str
        nt.links.new(tc.outputs["Object"], ns.inputs["Vector"])
        nt.links.new(ns.outputs["Fac"], bp.inputs["Height"])
        nt.links.new(bp.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def add_prim(
    name: str,
    kind: str,
    loc=(0.0, 0.0, 0.0),
    rot=(0.0, 0.0, 0.0),
    scale=(1.0, 1.0, 1.0),
    mat=None,
    parent=None,
    smooth: bool = True,
    **kw,
) -> bpy.types.Object:
    bm = bmesh.new()
    if kind == "cube":
        bmesh.ops.create_cube(bm, size=1.0)
    elif kind == "sphere":
        bmesh.ops.create_uvsphere(
            bm,
            u_segments=kw.get("u", 24),
            v_segments=kw.get("v", 16),
            radius=kw.get("r", 1.0),
        )
    elif kind == "cone":
        bmesh.ops.create_cone(
            bm,
            cap_ends=kw.get("cap", True),
            cap_tris=False,
            segments=kw.get("seg", 20),
            radius1=kw.get("r1", 0.5),
            radius2=kw.get("r2", 0.0),
            depth=kw.get("depth", 1.0),
        )
    elif kind == "ico":
        bmesh.ops.create_icosphere(
            bm,
            subdivisions=kw.get("sub", 2),
            radius=kw.get("r", 1.0),
        )
    bmesh.ops.scale(bm, vec=scale, verts=bm.verts)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    if smooth and len(mesh.polygons) > 0:
        mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    obj = bpy.data.objects.new(name, mesh)
    obj.location = loc
    obj.rotation_euler = rot
    bpy.context.collection.objects.link(obj)
    if mat:
        obj.data.materials.append(mat)
    if parent:
        obj.parent = parent
    return obj


def build_night_snow_world(
    sc: bpy.types.Scene,
    *,
    bg_color=(0.018, 0.032, 0.068, 1.0),
    bg_strength: float = 0.55,
    vol_color=(0.42, 0.56, 0.78, 1.0),
    vol_density: float = 0.035,
    vol_anisotropy: float = 0.62,
) -> bpy.types.World:
    """Create volumetric night snow world using ShaderNodeVolumePrincipled."""
    world = bpy.data.worlds.new("NightSnow")
    sc.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    vol = nt.nodes.new("ShaderNodeVolumePrincipled")
    bg.inputs["Color"].default_value = bg_color
    bg.inputs["Strength"].default_value = bg_strength
    vol.inputs["Color"].default_value = vol_color
    vol.inputs["Density"].default_value = vol_density
    vol.inputs["Anisotropy"].default_value = vol_anisotropy
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
    nt.links.new(vol.outputs["Volume"], out.inputs["Volume"])
    return world


def add_hair_fur_system(
    obj: bpy.types.Object,
    name: str = "FurSystem",
    *,
    count: int = 4500,
    hair_length: float = 0.042,
    rendered_child_count: int = 6,
    brownian_factor: float = 0.008,
    root_radius: float = 0.004,
    tip_radius: float = 0.0005,
) -> bpy.types.ParticleSettings:
    """Attach a procedural HAIR fur particle system to *obj*."""
    ps = obj.modifiers.new(name, "PARTICLE_SYSTEM").particle_system.settings
    ps.type = "HAIR"
    ps.count = count
    ps.hair_length = hair_length
    ps.child_type = "INTERPOLATED"
    ps.rendered_child_count = rendered_child_count
    ps.brownian_factor = brownian_factor
    ps.root_radius = root_radius
    ps.tip_radius = tip_radius
    return ps


def add_falling_snow_emitter(
    start_frame: int,
    end_frame: int,
    *,
    count: int = 1600,
) -> bpy.types.Object:
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=4, y_segments=4, size=8.0)
    em_m = bpy.data.meshes.new("SnowEmit")
    bm.to_mesh(em_m)
    bm.free()
    em = bpy.data.objects.new("SnowEmit", em_m)
    em.location = (0.0, 0.5, 4.8)
    em.hide_render = True
    bpy.context.collection.objects.link(em)
    flake = add_prim("Flake", "ico", (0.0, 0.0, -50.0), sub=1, r=0.014)
    ps = em.modifiers.new("Snow", "PARTICLE_SYSTEM").particle_system.settings
    ps.count = count
    ps.frame_start = start_frame - 40
    ps.frame_end = end_frame + 20
    ps.lifetime = 110
    ps.normal_factor = -0.35
    ps.effector_weights.gravity = 0.12
    ps.brownian_factor = 0.45
    ps.render_type = "OBJECT"
    ps.instance_object = flake
    ps.size_random = 0.55
    return em
'''

_BADGER_PRESET_BODY = '''
def build_badger_environment(rng: random.Random) -> dict:
    m = {
        "timber": make_mat("Timber", (0.09, 0.045, 0.025, 1.0), 0.78, bump_scale=18, bump_str=0.35),
        "iron": make_mat("CastIron", (0.04, 0.045, 0.055, 1.0), 0.52, metal=0.82, bump_scale=30),
        "snow": make_mat("Snow", (0.76, 0.83, 0.92, 1.0), 0.65, bump_scale=22, bump_str=0.12),
        "win": make_mat("WindowGlow", (1.0, 0.72, 0.32, 1.0), 0.15, emit=(1.0, 0.62, 0.22, 1.0), emit_str=6.5),
        "lens": make_mat("GreenLens", (0.08, 0.95, 0.38, 1.0), 0.08, trans=0.65, emit=(0.14, 1.0, 0.42, 1.0), emit_str=14.0),
        "ice": make_mat("Icicle", (0.82, 0.91, 1.0, 1.0), 0.06, trans=0.92),
        "pine": make_mat("Pine", (0.025, 0.055, 0.045, 1.0), 0.85, bump_scale=24),
    }

    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=48, y_segments=48, size=14.0)
    for v in bm.verts:
        v.co.z = 0.16 * math.sin(v.co.x * 0.45) * math.cos(v.co.y * 0.35) + rng.uniform(-0.02, 0.02)
    gm = bpy.data.meshes.new("SnowGround")
    bm.to_mesh(gm)
    bm.free()
    gm.polygons.foreach_set("use_smooth", [True] * len(gm.polygons))
    gobj = bpy.data.objects.new("SnowGround", gm)
    gobj.data.materials.append(m["snow"])
    bpy.context.collection.objects.link(gobj)

    cx, cy = 1.65, 1.85
    for i in range(18):
        add_prim(
            f"Plank_{i:02d}",
            "cube",
            (cx - 1.4 + i * 0.255, cy + rng.uniform(-0.01, 0.01), 1.8),
            scale=(0.24, 0.10, 3.6),
            mat=m["timber"],
            smooth=False,
        )
    add_prim("WindowGlass", "cube", (1.55, cy - 0.04, 1.55), scale=(1.65, 0.08, 1.25), mat=m["win"], smooth=False)
    for mx, mz, sx, sz in [(1.55, 1.55, 0.05, 1.28), (1.55, 1.55, 1.68, 0.05), (1.55, 0.92, 1.82, 0.08)]:
        add_prim("Mullion", "cube", (mx, cy - 0.06, mz), scale=(sx, 0.14, sz), mat=m["timber"], smooth=False)
    for k in range(14):
        add_prim(
            f"Icicle_{k:02d}",
            "cone",
            (0.45 + k * 0.22, cy - 0.22, 2.72),
            r1=0.004,
            r2=0.022,
            depth=rng.uniform(0.18, 0.42),
            seg=10,
            mat=m["ice"],
        )

    sx, sy = -0.78, 0.15
    add_prim("SignalPost", "cube", (sx, sy, 1.25), scale=(0.20, 0.20, 2.5), mat=m["iron"], smooth=False)
    add_prim("SignalBox", "cube", (sx, sy, 1.98), scale=(0.46, 0.42, 0.56), mat=m["iron"], smooth=False)
    add_prim(
        "SignalCowl",
        "cone",
        (sx, sy - 0.26, 1.98),
        rot=(math.radians(90.0), 0.0, 0.0),
        r1=0.20,
        r2=0.21,
        depth=0.24,
        cap=False,
        seg=28,
        mat=m["iron"],
    )
    lens = add_prim("GreenLens", "sphere", (sx, sy - 0.20, 1.98), scale=(1.0, 0.32, 1.0), r=0.175, mat=m["lens"])
    add_prim("SignalSnowCap", "sphere", (sx, sy, 2.31), scale=(1.1, 0.95, 0.45), r=0.30, mat=m["snow"])

    for idx, (tx, ty, sc_val) in enumerate([(-3.4, 3.8, 1.25), (-2.2, 5.1, 1.45), (-4.6, 5.4, 1.6)]):
        for t in range(4):
            add_prim(
                f"Pine_{idx}_{t}",
                "cone",
                (tx, ty, (0.85 + t * 0.62) * sc_val),
                r1=(1.05 - t * 0.2) * sc_val,
                r2=0.08 * sc_val,
                depth=0.95 * sc_val,
                seg=14,
                mat=m["pine"],
            )
    return {"lens": lens, "signal_pos": Vector((sx, sy - 0.24, 1.98))}


def build_badger() -> dict:
    m_w = make_mat("BadgerWhite", (0.78, 0.80, 0.83, 1.0), 0.88)
    m_d = make_mat("BadgerDark", (0.045, 0.05, 0.06, 1.0), 0.86)
    m_c = make_mat("NavyCoat", (0.05, 0.08, 0.17, 1.0), 0.78, bump_scale=42)
    m_s = make_mat("RedScarf", (0.48, 0.05, 0.06, 1.0), 0.88, bump_scale=55)
    m_b = make_mat("Brass", (0.85, 0.64, 0.22, 1.0), 0.26, metal=0.92)
    m_e = make_mat("AmberEye", (0.95, 0.62, 0.12, 1.0), 0.05, emit=(0.95, 0.55, 0.10, 1.0), emit_str=0.45)
    m_f = make_mat("Flame", (1.0, 0.78, 0.30, 1.0), 0.1, emit=(1.0, 0.66, 0.18, 1.0), emit_str=28.0)
    m_sp = make_mat("Spark", (1.0, 0.92, 0.55, 1.0), 0.05, emit=(1.0, 0.85, 0.35, 1.0), emit_str=45.0)

    root = bpy.data.objects.new("BadgerRoot", None)
    root.location = (0.08, 0.18, 0.0)
    bpy.context.collection.objects.link(root)

    add_prim("Torso", "cone", (0.0, 0.0, 1.02), r1=0.38, r2=0.25, depth=0.95, mat=m_c, parent=root)
    for r in range(3):
        for s in (-0.09, 0.09):
            add_prim(f"Btn_{r}_{s}", "sphere", (s, -0.29 - r * 0.02, 1.24 - r * 0.13), r=0.024, mat=m_b, parent=root)
    add_prim("Scarf", "sphere", (0.0, 0.0, 1.48), scale=(1.12, 1.05, 0.45), r=0.24, mat=m_s, parent=root)

    head_piv = bpy.data.objects.new("HeadPivot", None)
    head_piv.location = (0.0, 0.0, 1.68)
    head_piv.rotation_euler = (0.0, 0.0, math.radians(26.0))
    bpy.context.collection.objects.link(head_piv)
    head_piv.parent = root

    head = add_prim("BadgerHead", "sphere", (0.0, 0.0, 0.04), scale=(1.04, 1.15, 0.96), r=0.27, mat=m_w, parent=head_piv)
    add_hair_fur_system(head, "BadgerFur", count=4500, hair_length=0.042, rendered_child_count=6)

    add_prim("Snout", "cone", (0.0, -0.26, -0.02), rot=(math.radians(95.0), 0.0, 0.0), r1=0.14, r2=0.06, depth=0.26, mat=m_w, parent=head_piv)
    add_prim("Nose", "sphere", (0.0, -0.39, -0.03), r=0.045, mat=m_d, parent=head_piv)
    for idx, sx in enumerate((-0.12, 0.12)):
        add_prim(f"Stripe_{idx}", "sphere", (sx, -0.17, 0.06), scale=(0.75, 1.55, 0.85), r=0.085, mat=m_d, parent=head_piv)
        add_prim(f"Eye_{idx}", "sphere", (sx * 0.95, -0.235, 0.06), r=0.042, mat=m_e, parent=head_piv)
        add_prim(f"Ear_{idx}", "sphere", (sx * 1.9, 0.04, 0.24), scale=(0.8, 0.45, 1.0), r=0.065, mat=m_d, parent=head_piv)

    add_prim("Cap", "cone", (0.0, 0.02, 0.30), rot=(math.radians(-8.0), 0.0, 0.0), r1=0.22, r2=0.27, depth=0.18, mat=m_c, parent=head_piv)
    add_prim("CapBand", "cone", (0.0, 0.02, 0.23), rot=(math.radians(-8.0), 0.0, 0.0), r1=0.225, r2=0.23, depth=0.045, cap=False, mat=m_s, parent=head_piv)
    add_prim("CapBadge", "sphere", (0.0, -0.22, 0.31), r=0.032, mat=m_b, parent=head_piv)

    r_piv = bpy.data.objects.new("RightArmPivot", None)
    r_piv.location = (-0.28, -0.05, 1.38)
    bpy.context.collection.objects.link(r_piv)
    r_piv.parent = root
    add_prim("RightArm", "cone", (-0.18, -0.10, 0.04), rot=(0.0, math.radians(78.0), math.radians(-20.0)), r1=0.085, r2=0.065, depth=0.45, mat=m_c, parent=r_piv)
    add_prim("IgniterWand", "cone", (-0.42, -0.18, 0.28), rot=(math.radians(15.0), math.radians(32.0), 0.0), r1=0.008, r2=0.005, depth=0.58, mat=m_b, parent=r_piv)
    spark = add_prim("Spark", "ico", (-0.56, -0.24, 0.52), r=0.022, mat=m_sp, parent=r_piv)

    l_piv = bpy.data.objects.new("LeftArmPivot", None)
    l_piv.location = (0.30, -0.06, 1.32)
    bpy.context.collection.objects.link(l_piv)
    l_piv.parent = root
    lan_piv = bpy.data.objects.new("LanternPivot", None)
    lan_piv.location = (0.12, -0.18, -0.18)
    bpy.context.collection.objects.link(lan_piv)
    lan_piv.parent = l_piv
    add_prim("LanternBody", "cone", (0.0, 0.0, -0.14), r1=0.09, r2=0.075, depth=0.22, mat=m_b, parent=lan_piv)
    add_prim("LanternFlame", "sphere", (0.0, 0.0, -0.14), r=0.042, mat=m_f, parent=lan_piv)
    return {"root": root, "r_piv": r_piv, "lan_piv": lan_piv, "spark": spark}


def build_badger_atmosphere(sc: bpy.types.Scene, env: dict, char: dict, start_frame: int, end_frame: int) -> dict:
    build_night_snow_world(sc)

    moon = bpy.data.lights.new("Moon", "SUN")
    moon.energy = 1.15
    moon.color = (0.58, 0.74, 1.0)
    m_obj = bpy.data.objects.new("Moon", moon)
    m_obj.rotation_euler = (math.radians(52.0), math.radians(-18.0), math.radians(38.0))
    bpy.context.collection.objects.link(m_obj)

    lan = bpy.data.lights.new("LanternLight", "POINT")
    lan.energy = 42.0
    lan.color = (1.0, 0.58, 0.16)
    lan.shadow_soft_size = 0.08
    l_obj = bpy.data.objects.new("LanternLight", lan)
    l_obj.location = (0.0, 0.0, -0.14)
    l_obj.parent = char["lan_piv"]
    bpy.context.collection.objects.link(l_obj)

    sig = bpy.data.lights.new("GreenSpot", "SPOT")
    sig.energy = 85.0
    sig.color = (0.16, 1.0, 0.44)
    sig.spot_size = math.radians(78.0)
    sig.spot_blend = 0.55
    s_obj = bpy.data.objects.new("GreenSpot", sig)
    s_obj.location = env["signal_pos"] + Vector((0.0, -0.06, 0.0))
    s_obj.rotation_euler = (math.radians(82.0), 0.0, math.radians(-38.0))
    bpy.context.collection.objects.link(s_obj)

    add_falling_snow_emitter(start_frame, end_frame)
    return {"sig_light": s_obj}


def animate_badger_scene(sc: bpy.types.Scene, char: dict, lights: dict, start_frame: int, end_frame: int) -> None:
    cd = bpy.data.cameras.new("Cam")
    cd.lens = 68.0
    cd.dof.use_dof = True
    cd.dof.focus_distance = 3.15
    cd.dof.aperture_fstop = 2.8
    cam = bpy.data.objects.new("Cam", cd)
    bpy.context.collection.objects.link(cam)
    sc.camera = cam

    for t, loc, rot in [
        (0.0, (-0.12, -3.15, 1.72), (math.radians(88.5), 0.0, math.radians(-2.5))),
        (0.5, (-0.08, -2.92, 1.70), (math.radians(88.8), 0.0, math.radians(-1.5))),
        (1.0, (-0.04, -2.72, 1.69), (math.radians(89.0), 0.0, math.radians(-0.8))),
    ]:
        f = _frame_at(start_frame, end_frame, t)
        cam.location = loc
        cam.rotation_euler = rot
        cam.keyframe_insert("location", frame=f)
        cam.keyframe_insert("rotation_euler", frame=f)

    for t, rot in [
        (0.0, (0.0, math.radians(-18.0), 0.0)),
        (0.4, (0.0, math.radians(6.0), math.radians(-5.0))),
        (0.6, (0.0, math.radians(8.0), math.radians(-6.0))),
        (1.0, (0.0, math.radians(-10.0), 0.0)),
    ]:
        f = _frame_at(start_frame, end_frame, t)
        char["r_piv"].rotation_euler = rot
        char["r_piv"].keyframe_insert("rotation_euler", frame=f)

    for t, sc_v, en in [
        (0.0, 0.01, 18.0),
        (0.37, 0.01, 20.0),
        (0.40, 1.85, 135.0),
        (0.52, 1.15, 95.0),
        (1.0, 0.25, 85.0),
    ]:
        f = _frame_at(start_frame, end_frame, t)
        char["spark"].scale = (sc_v, sc_v, sc_v)
        char["spark"].keyframe_insert("scale", frame=f)
        lights["sig_light"].data.energy = en
        lights["sig_light"].data.keyframe_insert("energy", frame=f)

    step = max(1, (end_frame - start_frame) // 8)
    for f in range(start_frame, end_frame + 1, step):
        sw = math.radians(7.5 * math.sin(f * 0.14))
        char["lan_piv"].rotation_euler = (sw * 0.4, sw, 0.0)
        char["lan_piv"].keyframe_insert("rotation_euler", frame=f)

    _apply_bezier_auto_clamped((cam, char["r_piv"], char["lan_piv"], char["spark"], lights["sig_light"].data))


def build_preset(sc: bpy.types.Scene, rng: random.Random, start_frame: int, end_frame: int) -> None:
    env = build_badger_environment(rng)
    char = build_badger()
    lights = build_badger_atmosphere(sc, env, char, start_frame, end_frame)
    animate_badger_scene(sc, char, lights, start_frame, end_frame)
'''

_LIGHTHOUSE_PRESET_BODY = '''
def make_cutting_mat_material() -> bpy.types.Material:
    mat = bpy.data.materials.new(name="CuttingMat")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.90
    tc = nt.nodes.new("ShaderNodeTexCoord")
    brick = nt.nodes.new("ShaderNodeTexBrick")
    brick.offset = 0.0
    for k, v in [
        ("Scale", 18.0),
        ("Mortar Size", 0.03),
        ("Mortar Smooth", 0.0),
        ("Brick Width", 0.5),
        ("Row Height", 0.5),
        ("Color1", (0.045, 0.16, 0.12, 1.0)),
        ("Color2", (0.045, 0.16, 0.12, 1.0)),
        ("Mortar", (0.35, 0.62, 0.50, 1.0)),
    ]:
        brick.inputs[k].default_value = v
    nt.links.new(tc.outputs["Object"], brick.inputs["Vector"])
    nt.links.new(brick.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def build_striped_lighthouse(origin, scale: float = 1.0, prefix: str = "Hero", with_fur: bool = False):
    mat_red = make_mat(f"{prefix}_Red", (0.72, 0.16, 0.09, 1.0), rough=0.78)
    mat_white = make_mat(f"{prefix}_White", (0.88, 0.86, 0.82, 1.0), rough=0.84)
    mat_rock = make_mat(f"{prefix}_Rock", (0.28, 0.21, 0.16, 1.0), rough=0.95, bump_scale=24)
    mat_dark = make_mat(f"{prefix}_LanternMetal", (0.04, 0.04, 0.05, 1.0), rough=0.45, metal=0.6)
    mat_glass = make_mat(
        f"{prefix}_LanternGlow",
        (1.0, 0.92, 0.65, 1.0),
        rough=0.1,
        emit=(1.0, 0.84, 0.38, 1.0),
        emit_str=14.0,
    )

    root = bpy.data.objects.new(f"{prefix}_LighthouseRoot", None)
    bpy.context.collection.objects.link(root)
    root.location = origin
    root.scale = (scale, scale, scale)

    rock = add_prim(f"{prefix}_RockBase", "cone", (0.0, 0.0, 0.16), r1=0.68, r2=0.60, depth=0.32, seg=7, mat=mat_rock, parent=root)
    if with_fur:
        add_hair_fur_system(rock, f"{prefix}_CoastalTufts", count=1800, hair_length=0.06, rendered_child_count=4)

    tier_h = 0.42
    r_bot = 0.46
    r_top = 0.24
    tiers = 5
    for i in range(tiers):
        z0 = 0.32 + i * tier_h
        r1 = r_bot + (r_top - r_bot) * (i / tiers)
        r2 = r_bot + (r_top - r_bot) * ((i + 1) / tiers)
        add_prim(
            f"{prefix}_Tier_{i}",
            "cone",
            (0.0, 0.0, z0 + tier_h / 2.0),
            r1=r1,
            r2=r2,
            depth=tier_h,
            seg=8,
            mat=mat_white if i % 2 == 0 else mat_red,
            parent=root,
        )

    top_z = 0.32 + tiers * tier_h
    add_prim(f"{prefix}_GalleryDeck", "cone", (0.0, 0.0, top_z + 0.04), r1=0.31, r2=0.31, depth=0.08, seg=8, mat=mat_dark, parent=root)
    add_prim(f"{prefix}_LanternCore", "cone", (0.0, 0.0, top_z + 0.25), r1=0.21, r2=0.21, depth=0.34, seg=8, mat=mat_glass, parent=root)

    for k in range(4):
        ang = k * (math.pi / 2.0) + math.pi / 4.0
        mx = math.cos(ang) * 0.22
        my = math.sin(ang) * 0.22
        add_prim(f"{prefix}_Mullion_{k}", "cube", (mx, my, top_z + 0.25), scale=(0.04, 0.04, 0.36), mat=mat_dark, parent=root, smooth=False)

    add_prim(f"{prefix}_Roof", "cone", (0.0, 0.0, top_z + 0.56), r1=0.29, r2=0.02, depth=0.28, seg=8, mat=mat_red, parent=root)

    beam_pivot = bpy.data.objects.new(f"{prefix}_BeamPivot", None)
    bpy.context.collection.objects.link(beam_pivot)
    beam_pivot.location = (0.0, 0.0, top_z + 0.25)
    beam_pivot.parent = root

    light_data = bpy.data.lights.new(name=f"{prefix}_BeaconSpot", type="SPOT")
    light_data.energy = 1200.0
    light_data.color = (1.0, 0.88, 0.52)
    light_data.spot_size = math.radians(24.0)
    light_data.spot_blend = 0.45
    spot_obj = bpy.data.objects.new(name=f"{prefix}_BeaconSpot", object_data=light_data)
    bpy.context.collection.objects.link(spot_obj)
    spot_obj.location = (0.0, 0.0, 0.0)
    spot_obj.rotation_euler = (math.radians(90.0), 0.0, math.radians(-90.0))
    spot_obj.parent = beam_pivot

    beam_mat = make_mat(
        f"{prefix}_BeamMat",
        (1.0, 0.88, 0.45, 0.22),
        rough=0.5,
        emit=(1.0, 0.86, 0.40, 1.0),
        emit_str=3.5,
        alpha=0.22,
    )
    if hasattr(beam_mat, "blend_method"):
        beam_mat.blend_method = "BLEND"
    add_prim(
        f"{prefix}_StylizedBeam",
        "cone",
        (1.2, 0.0, 0.0),
        rot=(0.0, math.radians(90.0), 0.0),
        r1=0.05,
        r2=0.55,
        depth=2.4,
        seg=16,
        mat=beam_mat,
        parent=beam_pivot,
    )

    return root, beam_pivot, spot_obj


def build_preset(sc: bpy.types.Scene, rng: random.Random, start_frame: int, end_frame: int) -> None:
    build_night_snow_world(
        sc,
        bg_color=(0.025, 0.045, 0.09, 1.0),
        bg_strength=0.65,
        vol_color=(0.45, 0.60, 0.82, 1.0),
        vol_density=0.018,
        vol_anisotropy=0.58,
    )

    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=16, y_segments=16, size=12.0)
    floor_mesh = bpy.data.meshes.new("CuttingMatFloor")
    bm.to_mesh(floor_mesh)
    bm.free()
    floor = bpy.data.objects.new("CuttingMatFloor", floor_mesh)
    floor.data.materials.append(make_cutting_mat_material())
    bpy.context.collection.objects.link(floor)

    mat_base = make_mat("BlueBase", (0.24, 0.44, 0.78, 1.0), rough=0.86)
    mat_frame = make_mat("BlueFrame", (0.07, 0.24, 0.62, 1.0), rough=0.80)
    mat_sky = make_mat("SkyCard", (0.72, 0.76, 0.80, 1.0), rough=0.92)
    mat_wave = make_mat("WaveCard", (0.14, 0.34, 0.58, 1.0), rough=0.88)
    mat_bubble = make_mat("SpeechBubble", (0.94, 0.94, 0.92, 1.0), rough=0.85)
    mat_ink = make_mat("InkText", (0.08, 0.08, 0.10, 1.0), rough=0.9)

    add_prim("BasePlate", "cube", (0.0, 0.0, 0.04), scale=(4.2, 3.0, 0.08), mat=mat_base, smooth=False)
    for n, sz, loc in [
        ("FrameTop", (2.8, 0.14, 0.22), (0.0, 0.35, 2.58)),
        ("FrameBottom", (2.8, 0.14, 0.22), (0.0, 0.35, 0.19)),
        ("FrameLeft", (0.22, 0.14, 2.60), (-1.29, 0.35, 1.38)),
        ("FrameRight", (0.22, 0.14, 2.60), (1.29, 0.35, 1.38)),
    ]:
        add_prim(n, "cube", loc, scale=sz, mat=mat_frame, smooth=False)

    add_prim("BackdropSky", "cube", (0.0, -0.20, 1.38), scale=(2.3, 0.06, 2.15), mat=mat_sky, smooth=False)
    add_prim("OceanWaveBack", "cube", (0.0, -0.10, 0.58), scale=(2.26, 0.05, 0.58), mat=mat_wave, smooth=False)

    build_striped_lighthouse(origin=(0.08, -0.02, 0.45), scale=0.46, prefix="Inner", with_fur=False)

    add_prim("SpeechPlacard", "cube", (-0.68, 0.02, 1.15), scale=(0.92, 0.03, 0.24), mat=mat_bubble, smooth=False)
    text_curve = bpy.data.curves.new(name="PromptText", type="FONT")
    text_curve.body = "build a lighthouse"
    text_curve.size = 0.085
    text_curve.materials.append(mat_ink)
    txt_obj = bpy.data.objects.new("PromptText", text_curve)
    txt_obj.location = (-1.08, 0.045, 1.11)
    txt_obj.rotation_euler = (math.radians(90.0), 0.0, 0.0)
    bpy.context.collection.objects.link(txt_obj)

    _, hero_beam, hero_spot = build_striped_lighthouse(origin=(0.0, 0.28, 2.55), scale=1.0, prefix="Hero", with_fur=True)
    add_falling_snow_emitter(start_frame, end_frame, count=900)

    for name, energy, size, col, loc, rot in [
        ("KeyArea", 260.0, 4.5, (1.0, 0.95, 0.88), (4.2, -4.8, 7.5), (42.0, 12.0, 38.0)),
        ("RimArea", 110.0, 3.5, (0.55, 0.78, 1.0), (-4.5, 3.8, 5.2), (-48.0, 0.0, -135.0)),
    ]:
        ld = bpy.data.lights.new(name, type="AREA")
        ld.energy = energy
        ld.size = size
        ld.color = col
        lo = bpy.data.objects.new(name, ld)
        bpy.context.collection.objects.link(lo)
        lo.location = loc
        lo.rotation_euler = tuple(math.radians(a) for a in rot)

    target = bpy.data.objects.new("CameraTarget", None)
    bpy.context.collection.objects.link(target)
    target.location = (0.0, 0.0, 2.35)

    cam_data = bpy.data.cameras.new("MainCamera")
    cam_data.lens = 50.0
    cam_data.dof.use_dof = True
    cam_data.dof.focus_object = target
    cam_data.dof.aperture_fstop = 4.0
    cam_obj = bpy.data.objects.new("MainCamera", cam_data)
    bpy.context.collection.objects.link(cam_obj)
    sc.camera = cam_obj

    track = cam_obj.constraints.new(type="TRACK_TO")
    track.target = target
    track.track_axis = "TRACK_NEGATIVE_Z"
    track.up_axis = "UP_Y"

    for t, loc in [
        (0.0, (-0.8, -8.8, 4.2)),
        (0.5, (0.0, -8.35, 4.35)),
        (1.0, (0.8, -7.9, 4.5)),
    ]:
        f = _frame_at(start_frame, end_frame, t)
        cam_obj.location = loc
        cam_obj.keyframe_insert(data_path="location", frame=f)

    for t, angle_deg, energy in [
        (0.0, 0.0, 900.0),
        (0.5, 180.0, 1500.0),
        (1.0, 360.0, 1100.0),
    ]:
        f = _frame_at(start_frame, end_frame, t)
        hero_beam.rotation_euler = (0.0, 0.0, math.radians(angle_deg))
        hero_beam.keyframe_insert(data_path="rotation_euler", frame=f)
        hero_spot.data.energy = energy
        hero_spot.data.keyframe_insert(data_path="energy", frame=f)

    _apply_bezier_auto_clamped((cam_obj, hero_beam, hero_spot.data))
'''

_SHARED_BPY_MAIN = '''
def main() -> None:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames-dir", type=Path, required=True)
    ap.add_argument("--blend-out", type=Path, default=None)
    ap.add_argument("--start-frame", type=int, default=1)
    ap.add_argument("--end-frame", type=int, default=120)
    ap.add_argument("--fps", type=int, default=24)
    ap.add_argument("--width", type=int, default=1920)
    ap.add_argument("--height", type=int, default=1080)
    ap.add_argument("--resolution-percentage", type=int, default=100)
    ap.add_argument("--samples", type=int, default=96)
    ap.add_argument("--engine", type=str, default="CYCLES")
    ap.add_argument("--cycles-device", type=str, default="CPU")
    ap.add_argument("--seed", type=int, default=20260426)
    ap.add_argument("--qa-frames", type=str, default="")
    args = ap.parse_args(argv)

    sc = reset_scene(
        fps=args.fps,
        start_frame=args.start_frame,
        end_frame=args.end_frame,
        width=args.width,
        height=args.height,
        resolution_percentage=args.resolution_percentage,
        samples=args.samples,
        engine=args.engine,
        cycles_device=args.cycles_device,
    )
    rng = random.Random(args.seed)
    build_preset(sc, rng, args.start_frame, args.end_frame)

    if args.blend_out is not None:
        args.blend_out.parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=str(args.blend_out.resolve()))

    args.frames_dir.mkdir(parents=True, exist_ok=True)
    sc.render.image_settings.file_format = "PNG"

    if args.qa_frames:
        for rf in args.qa_frames.split(","):
            rf_clean = rf.strip()
            if not rf_clean:
                continue
            frame_num = int(rf_clean)
            sc.frame_set(frame_num)
            sc.render.filepath = str(args.frames_dir.resolve() / f"frame_{frame_num:04d}.png")
            bpy.ops.render.render(write_still=True)
        return

    sc.render.filepath = str(args.frames_dir.resolve() / "frame_####")
    bpy.ops.render.render(animation=True)


if __name__ == "__main__":
    main()
'''


def generate_bpy_film_script(preset: str) -> str:
    """Return the complete zero-GUI ``bmesh`` + ``bpy.data`` script for *preset*."""
    if preset == "badger_stationmaster":
        preset_body = _BADGER_PRESET_BODY
    elif preset == "lighthouse":
        preset_body = _LIGHTHOUSE_PRESET_BODY
    else:
        raise ValueError(f"Unsupported preset {preset!r}; expected one of {VALID_PRESETS}")
    return _SHARED_BPY_PRELUDE + preset_body + _SHARED_BPY_MAIN


class BlenderProceduralFilm(BaseTool):
    """Pure-Python zero-GUI bmesh + bpy.data procedural animated film generator."""

    name = "blender_procedural_film"
    version = "0.1.0"
    tier = ToolTier.GENERATE
    capability = "3d_world_rendering"
    provider = "monebod"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.SEEDED
    runtime = ToolRuntime.LOCAL_GPU
    dependencies: list[str] = []
    install_instructions = (
        "Install Blender 4.5 LTS (/Applications/Blender.app on macOS, /opt/blender-4.5/blender on Linux, "
        "or on PATH / BLENDER_PATH) and ffmpeg for optional MP4 assembly."
    )
    agent_skills = ["3d-asset-generation"]
    capabilities = [
        "pure_bpy_bmesh_modeling",
        "hair_fur_particles",
        "volumetric_night_snow",
        "agx_color_management",
        "bezier_auto_clamped_fcurve",
        "headless_blender_render",
        "mp4_assembly",
    ]
    supports = {
        "presets": list(VALID_PRESETS),
        "cycles": True,
        "eevee_next": True,
        "hair_fur": True,
        "volumetric_world": True,
        "agx_medium_high_contrast": True,
        "mp4": True,
    }
    best_for = [
        "Zero-GUI deterministic procedural 3D animated films from pure bmesh + bpy.data",
        "Volumetric night snow scenes with HAIR fur particles and AgX color management",
    ]
    not_good_for = ["Interactive GUI editing without exporting .blend"]
    input_schema = {
        "type": "object",
        "properties": {
            "preset": {
                "type": "string",
                "enum": list(VALID_PRESETS),
                "default": "badger_stationmaster",
            },
            "frames_dir": {"type": "string"},
            "output_dir": {"type": "string"},
            "output_path": {"type": "string"},
            "mp4_path": {"type": "string"},
            "blend_path": {"type": "string"},
            "start_frame": {"type": "integer", "minimum": 1, "default": 1},
            "end_frame": {"type": "integer", "minimum": 1, "default": 120},
            "fps": {"type": "integer", "minimum": 1, "maximum": 120, "default": 24},
            "samples": {"type": "integer", "minimum": 1, "maximum": 512, "default": 96},
            "resolution": {
                "oneOf": [
                    {
                        "type": "array",
                        "items": {"type": "integer", "minimum": 64},
                        "minItems": 2,
                        "maxItems": 2,
                    },
                    {"type": "string"},
                ],
                "default": [1920, 1080],
            },
            "width": {"type": "integer", "minimum": 64, "maximum": 7680},
            "height": {"type": "integer", "minimum": 64, "maximum": 4320},
            "resolution_percentage": {"type": "integer", "minimum": 10, "maximum": 200, "default": 100},
            "engine": {"type": "string", "enum": list(VALID_ENGINES), "default": "CYCLES"},
            "cycles_device": {"type": "string", "default": "CPU"},
            "seed": {"type": "integer", "default": 20260426},
            "qa_frames": {"type": "array", "items": {"type": "integer", "minimum": 1}},
            "assemble_mp4": {"type": "boolean"},
            "crf": {"type": "integer", "minimum": 0, "maximum": 51, "default": 16},
            "timeout": {"type": "integer", "minimum": 30, "maximum": 14400, "default": 3600},
        },
    }
    output_schema = {"type": "object"}
    artifact_schema = {"artifact": "3d_world"}
    resource_profile = ResourceProfile(cpu_cores=8, ram_mb=8192, vram_mb=6000, disk_mb=20000)
    idempotency_key_fields = [
        "preset",
        "start_frame",
        "end_frame",
        "fps",
        "samples",
        "resolution",
        "width",
        "height",
        "engine",
        "seed",
    ]
    side_effects = ["writes bpy script, optional .blend, PNG frame sequence, and optional MP4"]
    quality_score = 0.93

    def get_status(self) -> ToolStatus:
        return ToolStatus.AVAILABLE if find_blender() is not None else ToolStatus.UNAVAILABLE

    def estimate_runtime(self, inputs: dict[str, Any]) -> float:
        start_f = int(inputs.get("start_frame") or 1)
        end_f = int(inputs.get("end_frame") or 120)
        frames = max(1, end_f - start_f + 1)
        samples = int(inputs.get("samples") or 96)
        return float(frames) * max(0.5, samples / 32.0)

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        blender = find_blender()
        if not blender:
            return ToolResult(success=False, error="Blender not found. " + self.install_instructions)

        preset = str(inputs.get("preset") or inputs.get("scene") or "badger_stationmaster")
        if preset not in VALID_PRESETS:
            return ToolResult(success=False, error=f"Unknown preset {preset!r}; expected one of {VALID_PRESETS}")

        engine = str(inputs.get("engine") or "CYCLES").upper()
        if engine not in VALID_ENGINES:
            return ToolResult(success=False, error=f"Unsupported engine {engine!r}; expected one of {VALID_ENGINES}")

        start_frame = int(inputs.get("start_frame") or 1)
        end_frame = int(inputs.get("end_frame") or 120)
        if end_frame < start_frame:
            return ToolResult(success=False, error=f"end_frame ({end_frame}) must be >= start_frame ({start_frame})")

        fps = int(inputs.get("fps") or (30 if preset == "lighthouse" else 24))
        samples = int(inputs.get("samples") or 96)
        width, height = _parse_resolution(inputs)
        res_pct = int(inputs.get("resolution_percentage") or 100)
        cycles_device = str(inputs.get("cycles_device") or "CPU")
        seed = int(inputs.get("seed") if inputs.get("seed") is not None else 20260426)
        crf = int(inputs.get("crf") if inputs.get("crf") is not None else 16)
        timeout = int(inputs.get("timeout") or 3600)

        output_raw = inputs.get("output_path")
        mp4_raw = inputs.get("mp4_path")
        if mp4_raw is None and output_raw and str(output_raw).lower().endswith(".mp4"):
            mp4_raw = output_raw
        assemble_mp4 = bool(inputs.get("assemble_mp4")) if "assemble_mp4" in inputs else bool(mp4_raw)

        base_dir_raw = inputs.get("output_dir") or (
            str(Path(str(output_raw)).parent) if output_raw else f"out/procedural_film_{preset}"
        )
        base_dir = Path(str(base_dir_raw)).expanduser().resolve()
        frames_dir = (
            Path(str(inputs["frames_dir"])).expanduser().resolve()
            if inputs.get("frames_dir")
            else base_dir / "frames"
        )
        frames_dir.mkdir(parents=True, exist_ok=True)

        script_path = base_dir / f"{preset}_bpy_film.py"
        script_path.parent.mkdir(parents=True, exist_ok=True)
        script_path.write_text(generate_bpy_film_script(preset), encoding="utf-8")

        blend_path = (
            Path(str(inputs["blend_path"])).expanduser().resolve()
            if inputs.get("blend_path")
            else base_dir / f"{preset}.blend"
        )

        cmd = [
            str(blender),
            "--background",
            "--python",
            str(script_path),
            "--",
            "--frames-dir",
            str(frames_dir),
            "--blend-out",
            str(blend_path),
            "--start-frame",
            str(start_frame),
            "--end-frame",
            str(end_frame),
            "--fps",
            str(fps),
            "--width",
            str(width),
            "--height",
            str(height),
            "--resolution-percentage",
            str(res_pct),
            "--samples",
            str(samples),
            "--engine",
            engine,
            "--cycles-device",
            cycles_device,
            "--seed",
            str(seed),
        ]

        qa_frames = inputs.get("qa_frames")
        if qa_frames:
            if isinstance(qa_frames, (list, tuple)):
                qa_csv = ",".join(str(int(f)) for f in qa_frames)
            else:
                qa_csv = str(qa_frames)
            cmd.extend(["--qa-frames", qa_csv])

        started = time.time()
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
            )
        except Exception as exc:
            return ToolResult(success=False, error=f"Blender procedural film invocation failed: {exc}")

        if proc.returncode != 0:
            return ToolResult(
                success=False,
                data={"script_path": str(script_path), "frames_dir": str(frames_dir), "command": cmd},
                error="Blender procedural film render failed: " + (proc.stderr or proc.stdout)[-3000:],
            )

        frames = sorted(frames_dir.glob("frame_*.png"))
        artifacts: list[str] = [str(script_path), str(frames_dir)]
        if blend_path.is_file():
            artifacts.append(str(blend_path))
        artifacts.extend(str(f) for f in frames)

        resolved_mp4: str | None = None
        if assemble_mp4:
            if not frames:
                return ToolResult(
                    success=False,
                    data={"script_path": str(script_path), "frames_dir": str(frames_dir)},
                    error=f"No rendered PNG frames found in {frames_dir} for MP4 assembly.",
                )
            ffmpeg_bin = shutil.which("ffmpeg")
            if not ffmpeg_bin:
                return ToolResult(
                    success=False,
                    data={"script_path": str(script_path), "frames_dir": str(frames_dir), "frame_count": len(frames)},
                    error="ffmpeg not found on PATH; cannot assemble MP4.",
                )
            first_match = re.search(r"(\d+)\.png$", frames[0].name)
            start_number = int(first_match.group(1)) if first_match else start_frame
            target_mp4 = (
                Path(str(mp4_raw)).expanduser().resolve()
                if mp4_raw
                else base_dir / f"{preset}.mp4"
            )
            target_mp4.parent.mkdir(parents=True, exist_ok=True)
            ff_cmd = [
                ffmpeg_bin,
                "-y",
                "-framerate",
                str(fps),
                "-start_number",
                str(start_number),
                "-i",
                str(frames_dir / "frame_%04d.png"),
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-crf",
                str(crf),
                "-preset",
                "slow",
                "-movflags",
                "+faststart",
                str(target_mp4),
            ]
            try:
                ff_proc = subprocess.run(
                    ff_cmd,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=600,
                )
            except Exception as exc:
                return ToolResult(success=False, error=f"FFmpeg MP4 assembly failed: {exc}")
            if ff_proc.returncode != 0:
                return ToolResult(
                    success=False,
                    data={"frames_dir": str(frames_dir), "ffmpeg_command": ff_cmd},
                    error="FFmpeg MP4 assembly failed: " + (ff_proc.stderr or ff_proc.stdout)[-3000:],
                )
            resolved_mp4 = str(target_mp4)
            artifacts.append(resolved_mp4)

        return ToolResult(
            success=True,
            data={
                "preset": preset,
                "blender_path": str(blender),
                "script_path": str(script_path),
                "blend_path": str(blend_path) if blend_path.is_file() else None,
                "frames_dir": str(frames_dir),
                "frames": [str(f) for f in frames],
                "frame_count": len(frames),
                "mp4_path": resolved_mp4,
                "start_frame": start_frame,
                "end_frame": end_frame,
                "fps": fps,
                "samples": samples,
                "resolution": [width, height],
                "engine": engine,
            },
            artifacts=artifacts,
            duration_seconds=round(time.time() - started, 2),
            seed=seed,
            model=f"blender-procedural-{preset}",
        )
