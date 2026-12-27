"""Native Blender VFX, Atmosphere, Fluid, Physics & Compositor toolkit for VE.

Cross-version compatible (Blender 3.4 -> 5.x) and works in both EEVEE and Cycles
without relying on Mantaflow fluid domains (which crash on headless Debian builds).

Every builder can be invoked either:
  1. Declaratively via `film.json` -> `world.fx: [{"type": "rain", ...}, ...]`
  2. Programmatically from a project's `world.py` (`build_blender_fx(scene, ctx, data)`).
"""
import math
import random

import bpy
from mathutils import Vector

try:
    from . import compat
except ImportError:
    import compat


def _ensure_collection(name="VE_FX"):
    col = bpy.data.collections.get(name)
    if col is None:
        col = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(col)
    return col


def _link(obj, col_name="VE_FX"):
    col = _ensure_collection(col_name)
    if obj.name not in col.objects:
        col.objects.link(obj)
    for other in list(obj.users_collection):
        if other != col:
            other.objects.unlink(obj)
    return obj


def _set_visible_window(obj, f0, f1, total):
    """Keyframe viewport & render visibility cleanly for [f0, f1] (1-based)."""
    if f0 <= 1 and f1 >= total:
        return
    for attr in ("hide_render", "hide_viewport"):
        if f0 > 1:
            setattr(obj, attr, True)
            obj.keyframe_insert(attr, frame=1)
            setattr(obj, attr, True)
            obj.keyframe_insert(attr, frame=max(1, f0 - 1))
        setattr(obj, attr, False)
        obj.keyframe_insert(attr, frame=max(1, f0))
        if f1 < total:
            setattr(obj, attr, True)
            obj.keyframe_insert(attr, frame=min(total, f1 + 1))


def _set_blend_transparent(mat):
    """Enable alpha/volumetric transparency safely across EEVEE & EEVEE Next."""
    compat.set_if(mat, blend_method="BLEND")
    compat.set_if(mat, shadow_method="NONE")


# ---------------------------------------------------------------------------
# 1. WIND & AERODYNAMICS
# ---------------------------------------------------------------------------

def wind_streamlines(
    scene,
    name="VE_WindStreamlines",
    direction=(1.0, 0.0, 0.0),
    origin=(-22.0, 0.0, 12.0),
    span_x=48.0,
    span_y=18.0,
    span_z=24.0,
    count=26,
    radius=0.11,
    color=(0.86, 0.92, 0.98, 1.0),
    emission=1.35,
    alpha=0.62,
    f0=1,
    f1=None,
    speed=1.35,
    seed=11,
):
    """Animated aerodynamic wind ribbons sweeping across the scene.

    Makes lateral wind visually unmistakable in both EEVEE and Cycles by sliding
    tapered beveled curves along the wind vector with turbulent wave undulation.
    """
    total = scene.frame_end
    f1 = f1 or total
    rng = random.Random(seed)
    dir_v = Vector(direction)
    if dir_v.length < 1e-6:
        dir_v = Vector((1.0, 0.0, 0.0))
    dir_v.normalize()

    # Shared translucent aerodynamic streak shader
    mat = bpy.data.materials.new(f"{name}_Mat")
    mat.use_nodes = True
    _set_blend_transparent(mat)
    if hasattr(mat, "shadow_method"):
        mat.shadow_method = "NONE"
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    mix = nt.nodes.new("ShaderNodeMixShader")
    trans = nt.nodes.new("ShaderNodeBsdfTransparent")
    emis = nt.nodes.new("ShaderNodeEmission")
    emis.inputs["Color"].default_value = color
    emis.inputs["Strength"].default_value = emission
    tex = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    # Smooth head & tail fade along curve U (0..1)
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    ramp.color_ramp.elements[1].position = 1.0
    ramp.color_ramp.elements[1].color = (0.0, 0.0, 0.0, 1.0)
    mid = ramp.color_ramp.elements.new(0.45)
    mid.color = (alpha, alpha, alpha, 1.0)
    nt.links.new(tex.outputs["Generated"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["X"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], mix.inputs["Fac"])
    nt.links.new(trans.outputs["BSDF"], mix.inputs[1])
    nt.links.new(emis.outputs["Emission"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])

    objs = []
    ox, oy, oz = origin
    for i in range(count):
        curve = bpy.data.curves.new(f"{name}_C{i:02d}", "CURVE")
        curve.dimensions = "3D"
        curve.bevel_depth = radius * rng.uniform(0.65, 1.55)
        curve.bevel_resolution = 2
        curve.use_map_taper = True
        curve.splines.clear()
        sp = curve.splines.new("POLY")
        seg_len = rng.uniform(7.0, 14.5)
        n_pts = 10
        sp.points.add(n_pts - 1)
        y_off = rng.uniform(-span_y * 0.5, span_y * 0.5)
        z_off = rng.uniform(-span_z * 0.45, span_z * 0.52)
        amp_z = rng.uniform(0.18, 0.65)
        amp_y = rng.uniform(0.12, 0.45)
        freq = rng.uniform(0.6, 1.4)
        phase = rng.uniform(0.0, math.tau)
        for p in range(n_pts):
            u = p / (n_pts - 1)
            px = (u - 0.5) * seg_len
            py = math.sin(u * math.tau * freq + phase) * amp_y
            pz = math.cos(u * math.tau * freq + phase) * amp_z
            sp.points[p].co = (px, py, pz, 1.0)
            # Taper ends softly
            sp.points[p].radius = math.sin(u * math.pi) ** 0.65

        obj = bpy.data.objects.new(f"{name}_{i:02d}", curve)
        _link(obj)
        obj.data.materials.append(mat)
        if hasattr(obj, "visible_shadow"):
            obj.visible_shadow = False
        obj.rotation_euler = (0.0, 0.0, math.atan2(dir_v.y, dir_v.x))

        # Cycle ribbons across span_x so wind flows continuously
        cycle = max(14, int(round(rng.uniform(18, 30) / max(0.25, speed))))
        offset_f = rng.randint(0, cycle - 1)
        t_start = f0 - offset_f
        while t_start < f1:
            t_end = t_start + cycle
            p0 = Vector((ox, oy + y_off, oz + z_off)) - dir_v * (seg_len * 0.4)
            p1 = p0 + dir_v * (span_x + seg_len * 0.8)
            obj.location = p0
            obj.keyframe_insert("location", frame=t_start)
            obj.location = p1
            obj.keyframe_insert("location", frame=t_end - 1)
            # Instant wrap-back
            obj.location = p0
            obj.keyframe_insert("location", frame=t_end)
            # Fade ribbon thickness smoothly with wind ramp
            curve.bevel_factor_start = 0.0
            curve.bevel_factor_end = 1.0
            t_start = t_end

        for fc in compat.fcurves(obj):
            for kp in fc.keyframe_points:
                kp.interpolation = "LINEAR"
        _set_visible_window(obj, f0, f1, total)
        objs.append(obj)
    return objs


def blowing_dust(
    scene,
    name="VE_BlowingDust",
    center=(4.0, 0.0, 5.5),
    size=(42.0, 26.0, 12.0),
    direction=(1.0, 0.0, 0.0),
    density=0.055,
    color=(0.76, 0.72, 0.66, 1.0),
    speed=0.75,
    f0=1,
    f1=None,
    peak_frame=None,
):
    """Horizontal wind-advected volumetric dust & haze sheet (EEVEE & Cycles)."""
    total = scene.frame_end
    f1 = f1 or total
    peak_frame = peak_frame or int(f0 + (f1 - f0) * 0.55)
    dir_v = Vector(direction)
    if dir_v.length < 1e-6:
        dir_v = Vector((1.0, 0.0, 0.0))
    dir_v.normalize()

    bpy.ops.mesh.primitive_cube_add(size=1.0, location=center)
    dom = bpy.context.active_object
    dom.name = name
    dom.scale = size
    _link(dom)

    mat = bpy.data.materials.new(f"{name}_Mat")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    vol = nt.nodes.new("ShaderNodeVolumePrincipled")
    vol.inputs["Color"].default_value = color
    vol.inputs["Anisotropy"].default_value = 0.35

    tex = nt.nodes.new("ShaderNodeTexCoord")
    mapping = nt.nodes.new("ShaderNodeMapping")
    # Stretch noise along wind axis for streaking gusts
    mapping.inputs["Scale"].default_value = (0.35, 1.6, 1.8)
    # Advect noise opposite wind direction so streaks move WITH wind
    mapping.inputs["Location"].default_value = (0.0, 0.0, 0.0)
    mapping.inputs["Location"].keyframe_insert("default_value", frame=f0)
    travel = max(1, f1 - f0) * speed * 0.22
    mapping.inputs["Location"].default_value = (-dir_v.x * travel, -dir_v.y * travel, -0.15 * travel)
    mapping.inputs["Location"].keyframe_insert("default_value", frame=f1)

    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 3.2
    noise.inputs["Detail"].default_value = 5.0
    noise.inputs["Roughness"].default_value = 0.62

    # Soft box edge falloff using Generated coords (0..1)
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    # Z fade: thicker near plinth, fading smoothly higher up
    z_ramp = nt.nodes.new("ShaderNodeValToRGB")
    z_ramp.color_ramp.elements[0].position = 0.02
    z_ramp.color_ramp.elements[0].color = (1.0, 1.0, 1.0, 1.0)
    z_ramp.color_ramp.elements[1].position = 0.92
    z_ramp.color_ramp.elements[1].color = (0.0, 0.0, 0.0, 1.0)

    n_ramp = nt.nodes.new("ShaderNodeValToRGB")
    n_ramp.color_ramp.elements[0].position = 0.44
    n_ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    n_ramp.color_ramp.elements[1].position = 0.78
    n_ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)

    mul1 = nt.nodes.new("ShaderNodeMath")
    mul1.operation = "MULTIPLY"
    mul2 = nt.nodes.new("ShaderNodeMath")
    mul2.operation = "MULTIPLY"

    # Keyframe density envelope
    mul2.inputs[1].default_value = 0.0
    mul2.inputs[1].keyframe_insert("default_value", frame=max(1, f0))
    mul2.inputs[1].default_value = density
    mul2.inputs[1].keyframe_insert("default_value", frame=min(f1, peak_frame))
    mul2.inputs[1].default_value = density * 0.7
    mul2.inputs[1].keyframe_insert("default_value", frame=f1)

    nt.links.new(tex.outputs["Generated"], mapping.inputs["Vector"])
    nt.links.new(mapping.outputs["Vector"], noise.inputs["Vector"])
    nt.links.new(noise.outputs["Fac"], n_ramp.inputs["Fac"])
    nt.links.new(tex.outputs["Generated"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], z_ramp.inputs["Fac"])
    nt.links.new(n_ramp.outputs["Color"], mul1.inputs[0])
    nt.links.new(z_ramp.outputs["Color"], mul1.inputs[1])
    nt.links.new(mul1.outputs["Value"], mul2.inputs[0])
    nt.links.new(mul2.outputs["Value"], vol.inputs["Density"])
    nt.links.new(vol.outputs["Volume"], out.inputs["Volume"])

    dom.data.materials.append(mat)
    _set_visible_window(dom, f0, f1, total)
    return dom


def wind_debris_particles(
    scene,
    name="VE_WindGrit",
    origin=(-20.0, 0.0, 9.0),
    span_x=48.0,
    span_y=16.0,
    span_z=18.0,
    direction=(1.0, 0.0, 0.0),
    count=55,
    size=0.14,
    speed=1.6,
    f0=1,
    f1=None,
    seed=23,
):
    """Wind-borne grit & debris flecks racing downwind across the frame."""
    total = scene.frame_end
    f1 = f1 or total
    rng = random.Random(seed)
    dir_v = Vector(direction).normalized()

    mat = bpy.data.materials.new(f"{name}_Mat")
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (0.58, 0.55, 0.50, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.92

    # Create a single low-poly irregular shard mesh shared across instances
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=size, location=(0, 0, -500))
    proto = bpy.context.active_object
    for v in proto.data.vertices:
        v.co.x *= rng.uniform(1.1, 1.9)
        v.co.y *= rng.uniform(0.5, 1.1)
        v.co.z *= rng.uniform(0.3, 0.8)
    proto.data.materials.append(mat)
    mesh = proto.data
    bpy.data.objects.remove(proto, do_unlink=True)

    ox, oy, oz = origin
    objs = []
    for i in range(count):
        obj = bpy.data.objects.new(f"{name}_{i:02d}", mesh)
        _link(obj)
        s = rng.uniform(0.5, 1.6)
        obj.scale = (s, s * rng.uniform(0.6, 1.3), s * rng.uniform(0.4, 1.0))
        y_off = rng.uniform(-span_y * 0.5, span_y * 0.5)
        z_off = rng.uniform(-span_z * 0.48, span_z * 0.48)
        cycle = max(12, int(round(rng.uniform(16, 26) / max(0.25, speed))))
        t_start = f0 - rng.randint(0, cycle - 1)
        spin = (rng.uniform(-9, 9), rng.uniform(-9, 9), rng.uniform(-9, 9))
        while t_start < f1:
            t_end = t_start + cycle
            p0 = Vector((ox, oy + y_off, max(0.3, oz + z_off)))
            p1 = p0 + dir_v * span_x + Vector((0.0, rng.uniform(-1.5, 1.5), rng.uniform(-2.0, 1.2)))
            obj.location = p0
            obj.rotation_euler = (0.0, 0.0, 0.0)
            obj.keyframe_insert("location", frame=t_start)
            obj.keyframe_insert("rotation_euler", frame=t_start)
            obj.location = p1
            obj.rotation_euler = spin
            obj.keyframe_insert("location", frame=t_end - 1)
            obj.keyframe_insert("rotation_euler", frame=t_end - 1)
            obj.location = p0
            obj.keyframe_insert("location", frame=t_end)
            t_start = t_end
        for fc in compat.fcurves(obj):
            for kp in fc.keyframe_points:
                kp.interpolation = "LINEAR"
        _set_visible_window(obj, f0, f1, total)
        objs.append(obj)
    return objs


# ---------------------------------------------------------------------------
# 2. WEATHER & ATMOSPHERE (Rain, Snow, Clouds, Fog, Lightning)
# ---------------------------------------------------------------------------

def rain(
    scene,
    name="VE_Rain",
    center=(0.0, 0.0, 14.0),
    span=(32.0, 26.0, 28.0),
    count=120,
    wind_slant=(0.25, 0.0),
    streak_length=1.1,
    speed=1.4,
    f0=1,
    f1=None,
    seed=31,
):
    """Slanted falling raindrop streaks compatible with EEVEE & Cycles."""
    total = scene.frame_end
    f1 = f1 or total
    rng = random.Random(seed)

    mat = bpy.data.materials.new(f"{name}_Mat")
    mat.use_nodes = True
    _set_blend_transparent(mat)
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    mix = nt.nodes.new("ShaderNodeMixShader")
    trans = nt.nodes.new("ShaderNodeBsdfTransparent")
    emis = nt.nodes.new("ShaderNodeEmission")
    emis.inputs["Color"].default_value = (0.82, 0.90, 0.98, 1.0)
    emis.inputs["Strength"].default_value = 0.95
    mix.inputs["Fac"].default_value = 0.42
    nt.links.new(trans.outputs["BSDF"], mix.inputs[1])
    nt.links.new(emis.outputs["Emission"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])

    bpy.ops.mesh.primitive_cylinder_add(vertices=5, radius=0.018, depth=streak_length, location=(0, 0, -500))
    proto = bpy.context.active_object
    proto.data.materials.append(mat)
    mesh = proto.data
    bpy.data.objects.remove(proto, do_unlink=True)

    cx, cy, cz = center
    sx, sy, sz = span
    fall_vec = Vector((wind_slant[0] * sz, wind_slant[1] * sz, -sz))
    rot_y = math.atan2(wind_slant[0], 1.0)
    rot_x = -math.atan2(wind_slant[1], 1.0)

    objs = []
    for i in range(count):
        obj = bpy.data.objects.new(f"{name}_{i:03d}", mesh)
        _link(obj)
        obj.rotation_euler = (rot_x, rot_y, 0.0)
        x0 = cx + rng.uniform(-sx * 0.5, sx * 0.5)
        y0 = cy + rng.uniform(-sy * 0.5, sy * 0.5)
        z_top = cz + sz * 0.5
        cycle = max(8, int(round(rng.uniform(11, 18) / max(0.25, speed))))
        t_start = f0 - rng.randint(0, cycle - 1)
        while t_start < f1:
            t_end = t_start + cycle
            p0 = Vector((x0, y0, z_top))
            p1 = p0 + fall_vec
            obj.location = p0
            obj.keyframe_insert("location", frame=t_start)
            obj.location = p1
            obj.keyframe_insert("location", frame=t_end - 1)
            obj.location = p0
            obj.keyframe_insert("location", frame=t_end)
            t_start = t_end
        for fc in compat.fcurves(obj):
            for kp in fc.keyframe_points:
                kp.interpolation = "LINEAR"
        _set_visible_window(obj, f0, f1, total)
        objs.append(obj)
    return objs


def snow(
    scene,
    name="VE_Snow",
    center=(0.0, 0.0, 14.0),
    span=(30.0, 24.0, 26.0),
    count=90,
    drift=(2.2, 0.6),
    speed=0.45,
    f0=1,
    f1=None,
    seed=37,
):
    """Drifting snowflakes with gentle lateral sway."""
    total = scene.frame_end
    f1 = f1 or total
    rng = random.Random(seed)

    mat = bpy.data.materials.new(f"{name}_Mat")
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (0.95, 0.97, 1.0, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.6

    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=0.06, location=(0, 0, -500))
    proto = bpy.context.active_object
    proto.data.materials.append(mat)
    mesh = proto.data
    bpy.data.objects.remove(proto, do_unlink=True)

    cx, cy, cz = center
    sx, sy, sz = span
    objs = []
    for i in range(count):
        obj = bpy.data.objects.new(f"{name}_{i:03d}", mesh)
        _link(obj)
        s = rng.uniform(0.6, 1.5)
        obj.scale = (s, s, s)
        x0 = cx + rng.uniform(-sx * 0.5, sx * 0.5)
        y0 = cy + rng.uniform(-sy * 0.5, sy * 0.5)
        z_top = cz + sz * 0.5
        cycle = max(24, int(round(rng.uniform(34, 52) / max(0.15, speed))))
        t_start = f0 - rng.randint(0, cycle - 1)
        while t_start < f1:
            t_end = t_start + cycle
            p0 = Vector((x0, y0, z_top))
            p_mid = p0 + Vector((drift[0] * 0.5 + rng.uniform(-1.0, 1.0), drift[1] * 0.5, -sz * 0.5))
            p1 = p0 + Vector((drift[0], drift[1], -sz))
            obj.location = p0
            obj.keyframe_insert("location", frame=t_start)
            obj.location = p_mid
            obj.keyframe_insert("location", frame=(t_start + t_end) // 2)
            obj.location = p1
            obj.keyframe_insert("location", frame=t_end - 1)
            obj.location = p0
            obj.keyframe_insert("location", frame=t_end)
            t_start = t_end
        _set_visible_window(obj, f0, f1, total)
        objs.append(obj)
    return objs


def clouds(
    scene,
    name="VE_Clouds",
    center=(0.0, 28.0, 34.0),
    size=(95.0, 65.0, 14.0),
    density=0.14,
    color=(0.94, 0.95, 0.98, 1.0),
    drift_speed=0.12,
    f0=1,
    f1=None,
):
    """Drifting 3D volumetric cloud deck (Principled Volume, EEVEE & Cycles)."""
    total = scene.frame_end
    f1 = f1 or total
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=center)
    dom = bpy.context.active_object
    dom.name = name
    dom.scale = size
    _link(dom)

    mat = bpy.data.materials.new(f"{name}_Mat")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    vol = nt.nodes.new("ShaderNodeVolumePrincipled")
    vol.inputs["Color"].default_value = color
    vol.inputs["Anisotropy"].default_value = 0.45

    tex = nt.nodes.new("ShaderNodeTexCoord")
    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.inputs["Location"].default_value = (0.0, 0.0, 0.0)
    mapping.inputs["Location"].keyframe_insert("default_value", frame=f0)
    mapping.inputs["Location"].default_value = (-drift_speed * (f1 - f0) * 0.06, 0.0, 0.0)
    mapping.inputs["Location"].keyframe_insert("default_value", frame=f1)

    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 2.6
    noise.inputs["Detail"].default_value = 6.0
    noise.inputs["Roughness"].default_value = 0.58

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.46
    ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    ramp.color_ramp.elements[1].position = 0.72
    ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)

    grad = nt.nodes.new("ShaderNodeTexGradient")
    grad.gradient_type = "SPHERICAL"
    g_map = nt.nodes.new("ShaderNodeMapping")
    g_map.inputs["Location"].default_value = (-1.0, -1.0, -1.0)
    g_map.inputs["Scale"].default_value = (2.0, 2.0, 2.0)

    mul1 = nt.nodes.new("ShaderNodeMath")
    mul1.operation = "MULTIPLY"
    mul2 = nt.nodes.new("ShaderNodeMath")
    mul2.operation = "MULTIPLY"
    mul2.inputs[1].default_value = density

    nt.links.new(tex.outputs["Generated"], mapping.inputs["Vector"])
    nt.links.new(mapping.outputs["Vector"], noise.inputs["Vector"])
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(tex.outputs["Generated"], g_map.inputs["Vector"])
    nt.links.new(g_map.outputs["Vector"], grad.inputs["Vector"])
    nt.links.new(ramp.outputs["Color"], mul1.inputs[0])
    nt.links.new(grad.outputs["Fac"], mul1.inputs[1])
    nt.links.new(mul1.outputs["Value"], mul2.inputs[0])
    nt.links.new(mul2.outputs["Value"], vol.inputs["Density"])
    nt.links.new(vol.outputs["Volume"], out.inputs["Volume"])

    dom.data.materials.append(mat)
    _set_visible_window(dom, f0, f1, total)
    return dom


def fog(
    scene,
    name="VE_GroundFog",
    center=(0.0, 0.0, 3.0),
    size=(70.0, 70.0, 6.5),
    density=0.045,
    color=(0.86, 0.89, 0.92, 1.0),
    f0=1,
    f1=None,
):
    """Ground-hugging architectural fog/mist volume."""
    return blowing_dust(
        scene,
        name=name,
        center=center,
        size=size,
        direction=(1.0, 0.2, 0.0),
        density=density,
        color=color,
        speed=0.12,
        f0=f0,
        f1=f1,
        peak_frame=f0 + 4,
    )


def lightning(
    scene,
    name="VE_Lightning",
    start=(-6.0, 12.0, 42.0),
    end=(2.0, 10.0, 2.0),
    strike_frames=(28, 30, 62),
    color=(0.76, 0.88, 1.0, 1.0),
    bolt_emission=85.0,
    flash_energy=9000.0,
    seed=41,
):
    """Procedural jagged branching lightning bolt + synchronized flash light."""
    rng = random.Random(seed)
    p0, p1 = Vector(start), Vector(end)
    curve = bpy.data.curves.new(f"{name}_Curve", "CURVE")
    curve.dimensions = "3D"
    curve.bevel_depth = 0.14
    curve.bevel_resolution = 2
    curve.splines.clear()

    # Main jagged trunk
    pts = [p0]
    segs = 14
    for i in range(1, segs):
        t = i / segs
        base = p0.lerp(p1, t)
        jitter = Vector((rng.uniform(-2.2, 2.2), rng.uniform(-1.2, 1.2), rng.uniform(-0.6, 0.6)))
        pts.append(base + jitter * math.sin(t * math.pi))
    pts.append(p1)

    sp = curve.splines.new("POLY")
    sp.points.add(len(pts) - 1)
    for i, pt in enumerate(pts):
        sp.points[i].co = (pt.x, pt.y, pt.z, 1.0)
        sp.points[i].radius = 1.0 - 0.55 * (i / len(pts))

    # 3 secondary branches
    for b_idx in (4, 7, 10):
        origin = pts[b_idx]
        b_sp = curve.splines.new("POLY")
        b_sp.points.add(4)
        cur = origin.copy()
        side = rng.choice((-1.0, 1.0))
        for j in range(5):
            b_sp.points[j].co = (cur.x, cur.y, cur.z, 1.0)
            b_sp.points[j].radius = max(0.15, 0.55 - j * 0.1)
            cur = cur + Vector((side * rng.uniform(1.0, 2.4), rng.uniform(-0.8, 0.8), -rng.uniform(1.5, 2.8)))

    bolt = bpy.data.objects.new(name, curve)
    _link(bolt)
    mat = bpy.data.materials.new(f"{name}_Mat")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    emis = nt.nodes.new("ShaderNodeEmission")
    emis.inputs["Color"].default_value = color
    emis.inputs["Strength"].default_value = bolt_emission
    nt.links.new(emis.outputs["Emission"], out.inputs["Surface"])
    bolt.data.materials.append(mat)

    # Flash light illuminating the structure on strike frames
    ldata = bpy.data.lights.new(f"{name}_Flash", "POINT")
    ldata.color = color[:3]
    ldata.shadow_soft_size = 4.0
    flash = bpy.data.objects.new(f"{name}_Flash", ldata)
    flash.location = p0.lerp(p1, 0.35) + Vector((0.0, -6.0, 0.0))
    _link(flash)

    # Default hidden/off, flash briefly on each strike frame
    for attr in ("hide_render", "hide_viewport"):
        setattr(bolt, attr, True)
        bolt.keyframe_insert(attr, frame=1)
    ldata.energy = 0.0
    ldata.keyframe_insert("energy", frame=1)

    for sf in strike_frames:
        for attr in ("hide_render", "hide_viewport"):
            setattr(bolt, attr, True)
            bolt.keyframe_insert(attr, frame=max(1, sf - 1))
            setattr(bolt, attr, False)
            bolt.keyframe_insert(attr, frame=sf)
            setattr(bolt, attr, True)
            bolt.keyframe_insert(attr, frame=sf + 2)
        ldata.energy = 0.0
        ldata.keyframe_insert("energy", frame=max(1, sf - 1))
        ldata.energy = flash_energy
        ldata.keyframe_insert("energy", frame=sf)
        ldata.energy = flash_energy * 0.35
        ldata.keyframe_insert("energy", frame=sf + 1)
        ldata.energy = 0.0
        ldata.keyframe_insert("energy", frame=sf + 3)

    return bolt, flash


# ---------------------------------------------------------------------------
# 3. ELEMENTAL & FLUIDS (Water, Fire, Smoke, Steam)
# ---------------------------------------------------------------------------

def water(
    scene,
    name="VE_Water",
    center=(0.0, 0.0, 0.15),
    size=(24.0, 24.0),
    color=(0.04, 0.24, 0.32, 1.0),
    wave_height=0.14,
    wave_scale=2.2,
    speed=0.65,
    absorption_depth=4.0,
    caustics=False,
    caustics_strength=0.45,
    f0=1,
    f1=None,
):
    """Animated procedural water surface with ripples, Fresnel reflection & transmission."""
    total = scene.frame_end
    f1 = f1 or total
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=48, y_subdivisions=48, size=1.0, location=center)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = (size[0], size[1], 1.0)
    for p in obj.data.polygons:
        p.use_smooth = True
    _link(obj)

    # Subtle animated Displace modifier driven by an empty
    tex = bpy.data.textures.new(f"{name}_WaveTex", "CLOUDS")
    tex.noise_scale = 0.65 / max(0.2, wave_scale)
    tex.noise_depth = 3
    ctrl = bpy.data.objects.new(f"{name}_WaveCtrl", None)
    ctrl.location = (0.0, 0.0, 0.0)
    ctrl.keyframe_insert("location", frame=f0)
    ctrl.location = (speed * (f1 - f0) * 0.08, speed * (f1 - f0) * 0.05, 0.0)
    ctrl.keyframe_insert("location", frame=f1)
    _link(ctrl)

    disp = obj.modifiers.new("Waves", "DISPLACE")
    disp.texture = tex
    disp.texture_coords = "OBJECT"
    disp.texture_coords_object = ctrl
    disp.strength = wave_height

    mat = bpy.data.materials.new(f"{name}_Mat")
    mat.use_nodes = True
    compat.set_if(mat, use_screen_refraction=True)
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = color
    bsdf.inputs["Roughness"].default_value = 0.05
    bsdf.inputs["IOR"].default_value = 1.333
    if "Transmission Weight" in bsdf.inputs:
        bsdf.inputs["Transmission Weight"].default_value = 0.82
    elif "Transmission" in bsdf.inputs:
        bsdf.inputs["Transmission"].default_value = 0.82

    tcoord = nt.nodes.new("ShaderNodeTexCoord")
    tmap = nt.nodes.new("ShaderNodeMapping")
    tmap.inputs["Location"].default_value = (0.0, 0.0, 0.0)
    tmap.inputs["Location"].keyframe_insert("default_value", frame=f0)
    tmap.inputs["Location"].default_value = (speed * (f1 - f0) * 0.04, 0.0, 0.0)
    tmap.inputs["Location"].keyframe_insert("default_value", frame=f1)
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 14.0 * wave_scale
    noise.inputs["Detail"].default_value = 6.0
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.16
    bump.inputs["Distance"].default_value = 0.08

    nt.links.new(tcoord.outputs["Object"], tmap.inputs["Vector"])
    nt.links.new(tmap.outputs["Vector"], noise.inputs["Vector"])
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # Beer-Lambert depth absorption for realistic shallow-to-deep water tint
    if absorption_depth > 0.0:
        vabs = nt.nodes.new("ShaderNodeVolumeAbsorption")
        vabs.inputs["Color"].default_value = color
        vabs.inputs["Density"].default_value = 1.0 / max(0.25, float(absorption_depth))
        nt.links.new(vabs.outputs["Volume"], out.inputs["Volume"])

    # Secondary cross-wave swell for multi-directional Gerstner-style surface motion
    swell_tex = bpy.data.textures.new(f"{name}_SwellTex", "WOOD")
    swell_tex.noise_scale = 0.9 / max(0.2, wave_scale)
    swell = obj.modifiers.new("Swell", "DISPLACE")
    swell.texture = swell_tex
    swell.texture_coords = "OBJECT"
    swell.texture_coords_object = ctrl
    swell.strength = wave_height * 0.45

    obj.data.materials.append(mat)
    _set_visible_window(obj, f0, f1, total)

    # Optional animated procedural Voronoi caustics layer just below the water surface
    if caustics:
        bpy.ops.mesh.primitive_plane_add(size=1.0, location=(center[0], center[1], center[2] - 0.08))
        c_obj = bpy.context.active_object
        c_obj.name = f"{name}_Caustics"
        c_obj.scale = (size[0] * 0.98, size[1] * 0.98, 1.0)
        _link(c_obj)
        cmat = bpy.data.materials.new(f"{name}_CausticsMat")
        cmat.use_nodes = True
        _set_blend_transparent(cmat)
        cnt = cmat.node_tree
        cnt.nodes.clear()
        cout = cnt.nodes.new("ShaderNodeOutputMaterial")
        cemit = cnt.nodes.new("ShaderNodeEmission")
        cemit.inputs["Color"].default_value = (0.72, 0.95, 1.0, 1.0)
        cemit.inputs["Strength"].default_value = float(caustics_strength) * 2.5
        ctrans = cnt.nodes.new("ShaderNodeBsdfTransparent")
        cmix = cnt.nodes.new("ShaderNodeMixShader")
        ctc = cnt.nodes.new("ShaderNodeTexCoord")
        cmap = cnt.nodes.new("ShaderNodeMapping")
        cmap.inputs["Location"].default_value = (0.0, 0.0, 0.0)
        cmap.inputs["Location"].keyframe_insert("default_value", frame=f0)
        cmap.inputs["Location"].default_value = (speed * (f1 - f0) * 0.03, speed * (f1 - f0) * 0.02, 0.0)
        cmap.inputs["Location"].keyframe_insert("default_value", frame=f1)
        cvor = cnt.nodes.new("ShaderNodeTexVoronoi")
        cvor.feature = "DISTANCE_TO_EDGE"
        cvor.inputs["Scale"].default_value = 4.5 * wave_scale
        cramp = cnt.nodes.new("ShaderNodeMapRange")
        cramp.inputs["From Min"].default_value = 0.0
        cramp.inputs["From Max"].default_value = 0.14
        cramp.inputs["To Min"].default_value = min(0.85, float(caustics_strength))
        cramp.inputs["To Max"].default_value = 0.0
        cnt.links.new(ctc.outputs["Object"], cmap.inputs["Vector"])
        cnt.links.new(cmap.outputs["Vector"], cvor.inputs["Vector"])
        cnt.links.new(cvor.outputs["Distance"], cramp.inputs["Value"])
        cnt.links.new(cramp.outputs["Result"], cmix.inputs["Fac"])
        cnt.links.new(ctrans.outputs["BSDF"], cmix.inputs[1])
        cnt.links.new(cemit.outputs["Emission"], cmix.inputs[2])
        cnt.links.new(cmix.outputs["Shader"], cout.inputs["Surface"])
        c_obj.data.materials.append(cmat)
        _set_visible_window(c_obj, f0, f1, total)

    return obj


def _volumetric_plume(
    scene,
    name,
    center,
    size,
    color,
    density,
    rise_speed,
    emission_strength=0.0,
    blackbody_intensity=0.0,
    temperature=2400.0,
    f0=1,
    f1=None,
):
    total = scene.frame_end
    f1 = f1 or total
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=center)
    dom = bpy.context.active_object
    dom.name = name
    dom.scale = size
    _link(dom)

    mat = bpy.data.materials.new(f"{name}_Mat")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    vol = nt.nodes.new("ShaderNodeVolumePrincipled")
    vol.inputs["Color"].default_value = color
    vol.inputs["Anisotropy"].default_value = 0.25
    if blackbody_intensity > 0.0:
        vol.inputs["Blackbody Intensity"].default_value = blackbody_intensity
        vol.inputs["Temperature"].default_value = temperature
    if emission_strength > 0.0:
        vol.inputs["Emission Strength"].default_value = emission_strength
        vol.inputs["Emission Color"].default_value = (1.0, 0.42, 0.08, 1.0)

    tex = nt.nodes.new("ShaderNodeTexCoord")
    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.inputs["Location"].default_value = (0.0, 0.0, 0.0)
    mapping.inputs["Location"].keyframe_insert("default_value", frame=f0)
    mapping.inputs["Location"].default_value = (0.0, 0.0, -rise_speed * (f1 - f0) * 0.14)
    mapping.inputs["Location"].keyframe_insert("default_value", frame=f1)

    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 4.2
    noise.inputs["Detail"].default_value = 6.0
    noise.inputs["Roughness"].default_value = 0.64

    grad = nt.nodes.new("ShaderNodeTexGradient")
    grad.gradient_type = "SPHERICAL"
    g_map = nt.nodes.new("ShaderNodeMapping")
    g_map.inputs["Location"].default_value = (-1.0, -1.0, -1.0)
    g_map.inputs["Scale"].default_value = (2.0, 2.0, 2.0)

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.34
    ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    ramp.color_ramp.elements[1].position = 0.72
    ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)

    mul1 = nt.nodes.new("ShaderNodeMath")
    mul1.operation = "MULTIPLY"
    mul2 = nt.nodes.new("ShaderNodeMath")
    mul2.operation = "MULTIPLY"
    mul2.inputs[1].default_value = density

    nt.links.new(tex.outputs["Generated"], mapping.inputs["Vector"])
    nt.links.new(mapping.outputs["Vector"], noise.inputs["Vector"])
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(tex.outputs["Generated"], g_map.inputs["Vector"])
    nt.links.new(g_map.outputs["Vector"], grad.inputs["Vector"])
    nt.links.new(ramp.outputs["Color"], mul1.inputs[0])
    nt.links.new(grad.outputs["Fac"], mul1.inputs[1])
    nt.links.new(mul1.outputs["Value"], mul2.inputs[0])
    nt.links.new(mul2.outputs["Value"], vol.inputs["Density"])
    nt.links.new(vol.outputs["Volume"], out.inputs["Volume"])

    dom.data.materials.append(mat)
    _set_visible_window(dom, f0, f1, total)
    return dom


def fire(scene, name="VE_Fire", center=(0.0, 0.0, 2.5), size=(3.2, 3.2, 5.2), intensity=1.0, f0=1, f1=None):
    """Procedural volumetric fire plume + flickering warm light (EEVEE & Cycles)."""
    dom = _volumetric_plume(
        scene, name=name, center=center, size=size,
        color=(0.15, 0.12, 0.10, 1.0),
        density=0.95 * intensity,
        rise_speed=1.35,
        emission_strength=1.4 * intensity,
        blackbody_intensity=1.0,
        temperature=2800.0,
        f0=f0, f1=f1,
    )
    ldata = bpy.data.lights.new(f"{name}_Light", "POINT")
    ldata.color = (1.0, 0.48, 0.14)
    ldata.shadow_soft_size = 1.2
    lobj = bpy.data.objects.new(f"{name}_Light", ldata)
    lobj.location = (center[0], center[1], center[2] + 0.5)
    _link(lobj)
    end = f1 or scene.frame_end
    rng = random.Random(53)
    for f in range(f0, end + 1, 3):
        ldata.energy = 1400.0 * intensity * rng.uniform(0.75, 1.25)
        ldata.keyframe_insert("energy", frame=f)
    return dom, lobj


def smoke(scene, name="VE_Smoke", center=(0.0, 0.0, 6.0), size=(6.0, 6.0, 10.0), density=0.45, color=(0.24, 0.24, 0.25, 1.0), f0=1, f1=None):
    """Billowing rising volumetric smoke plume (EEVEE & Cycles)."""
    return _volumetric_plume(
        scene, name=name, center=center, size=size,
        color=color, density=density, rise_speed=0.65, f0=f0, f1=f1,
    )


def steam(scene, name="VE_Steam", center=(0.0, 0.0, 3.5), size=(3.5, 3.5, 6.5), density=0.22, f0=1, f1=None):
    """Soft rising white steam/vapor wisps (EEVEE & Cycles)."""
    return _volumetric_plume(
        scene, name=name, center=center, size=size,
        color=(0.94, 0.96, 0.98, 1.0), density=density, rise_speed=0.85, f0=f0, f1=f1,
    )


# ---------------------------------------------------------------------------
# 4. PHYSICS & FORCE FIELDS (Wind/Turbulence/Vortex, Cloth Banner)
# ---------------------------------------------------------------------------

def force_field(
    scene,
    name="VE_ForceField",
    field_type="WIND",
    location=(-14.0, 0.0, 12.0),
    rotation=(0.0, math.pi / 2.0, 0.0),
    strength=1200.0,
    noise=0.4,
    flow=0.5,
    gusts=None,
):
    """Create a native Blender Force Field (WIND, TURBULENCE, VORTEX, FORCE, DRAG)."""
    bpy.ops.object.effector_add(type=field_type.upper(), location=location, rotation=rotation)
    ff = bpy.context.active_object
    ff.name = name
    ff.field.strength = strength
    ff.field.noise = noise
    compat.set_if(ff.field, flow=flow)
    _link(ff)
    if gusts:
        for frame, val in gusts:
            ff.field.strength = float(val)
            ff.field.keyframe_insert("strength", frame=int(frame))
    return ff


def cloth_flag(
    scene,
    name="VE_WindBanner",
    location=(-6.0, -5.0, 16.0),
    size=(3.2, 1.4),
    color=(0.82, 0.16, 0.14, 1.0),
):
    """Native Blender CLOTH banner pinned on one edge that whips visibly in wind."""
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=14, y_subdivisions=6, size=1.0, location=location)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = (size[0], size[1], 1.0)
    obj.rotation_euler = (math.pi / 2.0, 0.0, 0.0)
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    _link(obj)

    # Pin left-most column of vertices
    vg = obj.vertex_groups.new(name="Pin")
    min_x = min(v.co.x for v in obj.data.vertices)
    pin_ids = [v.index for v in obj.data.vertices if v.co.x <= min_x + 0.08]
    vg.add(pin_ids, 1.0, "REPLACE")

    mod = obj.modifiers.new("Cloth", "CLOTH")
    mod.settings.vertex_group_mass = "Pin"
    mod.settings.mass = 0.25
    mod.settings.air_damping = 0.8

    mat = bpy.data.materials.new(f"{name}_Mat")
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = color
        bsdf.inputs["Roughness"].default_value = 0.72
    obj.data.materials.append(mat)
    return obj


# ---------------------------------------------------------------------------
# 5. CAMERA & COMPOSITOR FX
# ---------------------------------------------------------------------------

def camera_dof(scene, focus_distance=32.0, fstop=2.8, focus_object=None):
    """Enable cinematic Depth of Field on the active camera."""
    cam = scene.camera
    if cam is None:
        return None
    cam.data.dof.use_dof = True
    if focus_object is not None:
        cam.data.dof.focus_object = focus_object
    else:
        cam.data.dof.focus_distance = float(focus_distance)
    cam.data.dof.aperture_fstop = float(fstop)
    return cam


def camera_shake(scene, f0=1, f1=None, amplitude=0.14, rot_amp=0.008, seed=71):
    """Add organic wind-buffeting / impact camera tremor over [f0, f1]."""
    cam = scene.camera
    if cam is None:
        return None
    f1 = f1 or scene.frame_end
    rng = random.Random(seed)
    base_loc = cam.location.copy()
    base_rot = cam.rotation_euler.copy()
    span = max(1, f1 - f0)
    for f in range(f0, f1 + 1, 2):
        u = (f - f0) / span
        env = math.sin(u * math.pi)
        cam.location = (
            base_loc.x + rng.uniform(-amplitude, amplitude) * env,
            base_loc.y + rng.uniform(-amplitude, amplitude) * env * 0.5,
            base_loc.z + rng.uniform(-amplitude, amplitude) * env,
        )
        cam.keyframe_insert("location", frame=f)
        if cam.rotation_mode != "QUATERNION":
            cam.rotation_euler = (
                base_rot.x + rng.uniform(-rot_amp, rot_amp) * env,
                base_rot.y + rng.uniform(-rot_amp, rot_amp) * env,
                base_rot.z + rng.uniform(-rot_amp, rot_amp) * env * 0.5,
            )
            cam.keyframe_insert("rotation_euler", frame=f)
    cam.location = base_loc
    cam.keyframe_insert("location", frame=f1 + 1)
    return cam


def _set_comp_param(node, attr, sock_names, value):
    """Set a Blender compositor parameter across 4.x (node attribute) and 5.x (input socket)."""
    if hasattr(node, attr):
        try:
            setattr(node, attr, value)
            return
        except Exception:
            pass
    inputs = getattr(node, "inputs", None) or {}
    for sname in sock_names:
        if sname in inputs:
            try:
                inputs[sname].default_value = value
                return
            except Exception:
                pass


def compositor_grade(scene, bloom=True, bloom_threshold=1.1, glare_mix=-0.35, dispersion=0.0, vignette=0.0, grain=0.0, saturation=1.0, contrast=0.0):
    """Attach a cross-version Blender Compositor node tree (Blender 4.x scene.node_tree & 5.0+ compositing_node_group)."""
    try:
        from . import compat as _compat
        nt = _compat.get_compositor_node_tree(scene)
    except Exception:
        if hasattr(scene, "compositing_node_group"):
            if scene.compositing_node_group is None:
                scene.compositing_node_group = bpy.data.node_groups.new("VE_Compositor", "CompositorNodeTree")
            nt = scene.compositing_node_group
        else:
            scene.use_nodes = True
            nt = scene.node_tree
    nt.nodes.clear()
    rl = nt.nodes.new("CompositorNodeRLayers")
    try:
        comp = nt.nodes.new("CompositorNodeComposite")
    except Exception:
        comp = nt.nodes.new("NodeGroupOutput")
        if "Image" not in getattr(comp, "inputs", {}) and hasattr(nt, "interface"):
            try:
                nt.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")
            except Exception:
                pass
    last = rl.outputs["Image"]

    if bloom:
        glare = nt.nodes.new("CompositorNodeGlare")
        _set_comp_param(glare, "glare_type", ("Type", "Glare Type"), "FOG_GLOW")
        _set_comp_param(glare, "quality", ("Quality",), "HIGH")
        _set_comp_param(glare, "threshold", ("Threshold",), float(bloom_threshold))
        _set_comp_param(glare, "mix", ("Mix", "Strength"), float(glare_mix))
        nt.links.new(last, glare.inputs["Image"])
        last = glare.outputs["Image"]

    if dispersion > 0.0:
        lens = nt.nodes.new("CompositorNodeLensdist")
        lens.inputs["Dispersion"].default_value = float(dispersion)
        nt.links.new(last, lens.inputs["Image"])
        last = lens.outputs["Image"]

    if vignette > 0.0:
        mask = nt.nodes.new("CompositorNodeEllipseMask")
        mask.width = 0.82
        mask.height = 0.82
        blur = nt.nodes.new("CompositorNodeBlur")
        blur.use_relative = True
        blur.factor_x = 28.0
        blur.factor_y = 28.0
        vmix = nt.nodes.new("CompositorNodeMixRGB")
        vmix.blend_type = "MULTIPLY"
        vmix.inputs["Fac"].default_value = min(0.6, float(vignette))
        nt.links.new(mask.outputs["Mask"], blur.inputs["Image"])
        nt.links.new(last, vmix.inputs[1])
        nt.links.new(blur.outputs["Image"], vmix.inputs[2])
        last = vmix.outputs["Image"]

    if grain > 0.0:
        gtex = bpy.data.textures.new("VE_FilmGrainTex", "NOISE")
        tnode = nt.nodes.new("CompositorNodeTexture")
        tnode.texture = gtex
        gmix = nt.nodes.new("CompositorNodeMixRGB")
        gmix.blend_type = "OVERLAY"
        gmix.inputs["Fac"].default_value = min(0.08, float(grain))
        nt.links.new(last, gmix.inputs[1])
        nt.links.new(tnode.outputs["Color"], gmix.inputs[2])
        last = gmix.outputs["Image"]

    if abs(float(saturation) - 1.0) > 1e-3:
        hsv = nt.nodes.new("CompositorNodeHueSat")
        hsv.inputs["Saturation"].default_value = float(saturation)
        nt.links.new(last, hsv.inputs["Image"])
        last = hsv.outputs["Image"]

    if abs(float(contrast)) > 1e-3:
        bc = nt.nodes.new("CompositorNodeBrightContrast")
        bc.inputs["Contrast"].default_value = float(contrast)
        nt.links.new(last, bc.inputs["Image"])
        last = bc.outputs["Image"]

    if "Image" in comp.inputs:
        nt.links.new(last, comp.inputs["Image"])
    elif len(comp.inputs) > 0:
        nt.links.new(last, comp.inputs[0])
    return nt


def god_rays(
    scene,
    name="VE_GodRays",
    center=(0.0, 0.0, 12.0),
    size=(48.0, 48.0, 26.0),
    density=0.014,
    anisotropy=0.72,
    color=(1.0, 0.96, 0.88, 1.0),
    f0=1,
    f1=None,
):
    """Forward-scattering volumetric haze box for architectural light shafts / god rays."""
    total = scene.frame_end
    f1 = f1 or total
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=center)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = size
    _link(obj)

    mat = bpy.data.materials.new(f"{name}_Mat")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    vol = nt.nodes.new("ShaderNodeVolumePrincipled")
    vol.inputs["Color"].default_value = color
    vol.inputs["Density"].default_value = float(density)
    if "Anisotropy" in vol.inputs:
        vol.inputs["Anisotropy"].default_value = float(anisotropy)
    nt.links.new(vol.outputs["Volume"], out.inputs["Volume"])
    obj.data.materials.append(mat)
    _set_visible_window(obj, f0, f1, total)
    return obj


def height_fog(
    scene,
    name="VE_HeightFog",
    center=(0.0, 0.0, 8.0),
    size=(120.0, 120.0, 22.0),
    density=0.035,
    falloff=2.2,
    anisotropy=0.35,
    color=(0.82, 0.88, 0.94, 1.0),
    f0=1,
    f1=None,
):
    """Exponential Z-height falloff fog volume for architectural aerial perspective."""
    total = scene.frame_end
    f1 = f1 or total
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=center)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = size
    _link(obj)

    mat = bpy.data.materials.new(f"{name}_Mat")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    vol = nt.nodes.new("ShaderNodeVolumePrincipled")
    vol.inputs["Color"].default_value = color
    if "Anisotropy" in vol.inputs:
        vol.inputs["Anisotropy"].default_value = float(anisotropy)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    inv = nt.nodes.new("ShaderNodeMapRange")
    inv.inputs["From Min"].default_value = 0.0
    inv.inputs["From Max"].default_value = 1.0
    inv.inputs["To Min"].default_value = 1.0
    inv.inputs["To Max"].default_value = 0.0
    pw = nt.nodes.new("ShaderNodeMath")
    pw.operation = "POWER"
    pw.inputs[1].default_value = float(falloff)
    mul = nt.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    mul.inputs[1].default_value = float(density)
    nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], inv.inputs["Value"])
    nt.links.new(inv.outputs["Result"], pw.inputs[0])
    nt.links.new(pw.outputs["Value"], mul.inputs[0])
    nt.links.new(mul.outputs["Value"], vol.inputs["Density"])
    nt.links.new(vol.outputs["Volume"], out.inputs["Volume"])
    obj.data.materials.append(mat)
    _set_visible_window(obj, f0, f1, total)
    return obj


def planar_reflection(
    scene,
    name="VE_ReflectionPlane",
    center=(0.0, 0.0, 0.16),
    size=(24.0, 24.0),
    f0=1,
    f1=None,
):
    """EEVEE Planar Reflection Probe for crisp water, wet floor, or glass reflections."""
    total = scene.frame_end
    f1 = f1 or total
    try:
        bpy.ops.object.lightprobe_add(type="PLANAR", location=center)
        obj = bpy.context.active_object
        obj.name = name
        obj.scale = (float(size[0]) * 0.5, float(size[1]) * 0.5, 1.0)
        _link(obj)
        _set_visible_window(obj, f0, f1, total)
        return obj
    except Exception:
        empty_obj = bpy.data.objects.new(name, None)
        empty_obj.location = center
        _link(empty_obj)
        return empty_obj


def physical_sky(
    scene,
    sun_elevation=28.0,
    sun_rotation=42.0,
    air_density=1.0,
    dust_density=1.2,
    ozone_density=1.0,
    strength=0.65,
    altitude=0.0,
):
    """Physically based Rayleigh & Mie atmospheric scattering sky (Nishita / Preetham)."""
    world = scene.world or bpy.data.worlds.new("VE_PhysicalSky")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = float(strength)
    sky = nt.nodes.new("ShaderNodeTexSky")
    try:
        _sky_enums = [it.identifier for it in sky.bl_rna.properties["sky_type"].enum_items]
        sky.sky_type = next((k for k in ("MULTIPLE_SCATTERING", "NISHITA", "SINGLE_SCATTERING", "PREETHAM") if k in _sky_enums), _sky_enums[0])
        sky.sun_elevation = math.radians(float(sun_elevation))
        sky.sun_rotation = math.radians(float(sun_rotation))
        sky.air_density = float(air_density)
        sky.dust_density = float(dust_density)
        sky.ozone_density = float(ozone_density)
        sky.altitude = float(altitude)
    except Exception:
        sky.sky_type = "PREETHAM"
    nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
    return world


def flow_mist(
    scene,
    name="VE_FlowMist",
    center=(0.0, 0.0, 1.5),
    size=(12.0, 2.5, 3.0),
    direction=(1.0, 0.0, -0.35),
    speed=1.4,
    foam=0.55,
    mist_density=0.22,
    color=(0.86, 0.94, 0.98, 1.0),
    f0=1,
    f1=None,
):
    """Directional flowing water/spillway sheet with animated foam streaks + spray mist."""
    total = scene.frame_end
    f1 = f1 or total
    bpy.ops.mesh.primitive_plane_add(size=1.0, location=center)
    sheet = bpy.context.active_object
    sheet.name = name
    sheet.scale = (float(size[0]), float(size[1]), 1.0)
    _link(sheet)

    mat = bpy.data.materials.new(f"{name}_FlowMat")
    mat.use_nodes = True
    _set_blend_transparent(mat)
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = color
    bsdf.inputs["Roughness"].default_value = 0.14
    bsdf.inputs["IOR"].default_value = 1.333
    trans = nt.nodes.new("ShaderNodeBsdfTransparent")
    mix = nt.nodes.new("ShaderNodeMixShader")

    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1.0, 6.0, 1.0)
    mp.inputs["Location"].default_value = (0.0, 0.0, 0.0)
    mp.inputs["Location"].keyframe_insert("default_value", frame=f0)
    dx, dy, dz = direction
    span = float(speed) * (f1 - f0) * 0.06
    mp.inputs["Location"].default_value = (-dx * span, -dy * span, -dz * span)
    mp.inputs["Location"].keyframe_insert("default_value", frame=f1)

    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 6.5
    noise.inputs["Detail"].default_value = 5.0
    ramp = nt.nodes.new("ShaderNodeMapRange")
    ramp.inputs["From Min"].default_value = 0.32
    ramp.inputs["From Max"].default_value = 0.72
    ramp.inputs["To Min"].default_value = 0.18
    ramp.inputs["To Max"].default_value = min(0.95, 0.35 + float(foam) * 0.6)

    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], noise.inputs["Vector"])
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Value"])
    nt.links.new(ramp.outputs["Result"], mix.inputs["Fac"])
    nt.links.new(trans.outputs["BSDF"], mix.inputs[1])
    nt.links.new(bsdf.outputs["BSDF"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    sheet.data.materials.append(mat)
    _set_visible_window(sheet, f0, f1, total)

    if mist_density > 0.0:
        _volumetric_plume(
            scene,
            name=f"{name}_Mist",
            center=(center[0], center[1], center[2] - float(size[2]) * 0.35),
            size=(float(size[0]) * 1.05, float(size[1]) * 1.4, float(size[2]) * 0.75),
            density=float(mist_density),
            color=color,
            rise_speed=0.25,
            f0=f0,
            f1=f1,
        )
    return sheet




def reflection_probe(
    scene,
    name="VE_ReflectionProbe",
    center=(0.0, 0.0, 4.0),
    radius=12.0,
    f0=1,
    f1=None,
):
    """Dynamic Sphere/Cubemap Reflection Probe for curved glossy surfaces (vehicles, cabs, curved glass)."""
    total = scene.frame_end
    f1 = f1 or total
    obj = None
    for probe_type in ("SPHERE", "CUBEMAP"):
        try:
            bpy.ops.object.lightprobe_add(type=probe_type, location=center)
            obj = bpy.context.active_object
            break
        except Exception:
            continue
    if obj is None:
        obj = bpy.data.objects.new(name, None)
        obj.location = center
    obj.name = name
    r = float(radius)
    obj.scale = (r, r, r)
    if hasattr(obj, "data") and obj.data is not None and hasattr(obj.data, "influence_distance"):
        obj.data.influence_distance = r
    _link(obj)
    _set_visible_window(obj, f0, f1, total)
    return obj


def ripple_splash(
    scene,
    name="VE_RippleSplash",
    center=(0.0, 0.0, 0.02),
    radius=1.8,
    rings=3,
    droplets=16,
    color=(0.86, 0.94, 0.98, 1.0),
    f0=1,
    f1=None,
    seed=73,
):
    """Interactive impact ripple rings and upward water splash droplets at contact points."""
    total = scene.frame_end
    f1 = f1 or total
    rng = random.Random(seed)
    parent = bpy.data.objects.new(name, None)
    parent.location = center
    _link(parent)

    mat = bpy.data.materials.new(f"{name}_Mat")
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = color
        bsdf.inputs["Roughness"].default_value = 0.06
        for sock in ("Transmission Weight", "Transmission"):
            if sock in bsdf.inputs:
                bsdf.inputs[sock].default_value = 0.85
                break
        if "IOR" in bsdf.inputs:
            bsdf.inputs["IOR"].default_value = 1.333

    span = max(8, f1 - f0)
    for i in range(max(1, int(rings))):
        bpy.ops.mesh.primitive_torus_add(
            major_radius=0.18, minor_radius=0.018, location=(0.0, 0.0, 0.0)
        )
        ring = bpy.context.active_object
        ring.name = f"{name}_Ring{i}"
        ring.parent = parent
        ring.data.materials.append(mat)
        start_f = f0 + int(i * span / max(1, int(rings)) * 0.45)
        end_f = min(f1, start_f + max(10, int(span * 0.7)))
        ring.scale = (0.2, 0.2, 1.0)
        ring.keyframe_insert("scale", frame=start_f)
        s_end = float(radius) / 0.18
        ring.scale = (s_end, s_end, 0.25)
        ring.keyframe_insert("scale", frame=end_f)
        _set_visible_window(ring, start_f, end_f, total)

    for j in range(max(0, int(droplets))):
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=rng.uniform(0.018, 0.045))
        drop = bpy.context.active_object
        drop.name = f"{name}_Drop{j}"
        drop.parent = parent
        drop.data.materials.append(mat)
        ang = rng.uniform(0.0, math.tau)
        dist = rng.uniform(0.15, float(radius) * 0.65)
        peak_z = rng.uniform(0.25, max(0.35, float(radius) * 0.55))
        mid_f = f0 + max(3, int(span * rng.uniform(0.18, 0.42)))
        end_f = min(f1, mid_f + max(4, int(span * 0.35)))
        drop.location = (0.0, 0.0, 0.02)
        drop.keyframe_insert("location", frame=f0)
        drop.location = (math.cos(ang) * dist * 0.55, math.sin(ang) * dist * 0.55, peak_z)
        drop.keyframe_insert("location", frame=mid_f)
        drop.location = (math.cos(ang) * dist, math.sin(ang) * dist, 0.0)
        drop.keyframe_insert("location", frame=end_f)
        _set_visible_window(drop, f0, end_f, total)
    return parent


def heat_haze(
    scene,
    name="VE_HeatHaze",
    center=(0.0, 0.0, 2.5),
    size=(2.5, 2.5, 4.0),
    strength=0.14,
    rise_speed=1.6,
    f0=1,
    f1=None,
):
    """Refractive air-distortion volume for hot machinery exhausts, engines, flames, or sun-baked asphalt."""
    total = scene.frame_end
    f1 = f1 or total
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=center)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = size
    _link(obj)

    mat = bpy.data.materials.new(f"{name}_Mat")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    refr = nt.nodes.new("ShaderNodeBsdfRefraction")
    trans = nt.nodes.new("ShaderNodeBsdfTransparent")
    mix = nt.nodes.new("ShaderNodeMixShader")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    bump = nt.nodes.new("ShaderNodeBump")

    mp.inputs["Location"].default_value = (0.0, 0.0, 0.0)
    mp.inputs["Location"].keyframe_insert("default_value", frame=f0)
    mp.inputs["Location"].default_value = (0.0, 0.0, -float(rise_speed) * max(1.0, (f1 - f0) / 24.0))
    mp.inputs["Location"].keyframe_insert("default_value", frame=f1)

    noise.inputs["Scale"].default_value = 6.5
    noise.inputs["Detail"].default_value = 5.0
    bump.inputs["Strength"].default_value = min(0.45, float(strength))
    refr.inputs["IOR"].default_value = 1.0 + min(0.06, float(strength) * 0.18)
    refr.inputs["Roughness"].default_value = 0.02
    mix.inputs["Fac"].default_value = min(0.6, float(strength) * 2.5)

    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], noise.inputs["Vector"])
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], refr.inputs["Normal"])
    nt.links.new(trans.outputs["BSDF"], mix.inputs[1])
    nt.links.new(refr.outputs["BSDF"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    obj.data.materials.append(mat)
    if hasattr(obj, "visible_shadow"):
        obj.visible_shadow = False
    _set_visible_window(obj, f0, f1, total)
    return obj


def motion_blur(
    scene,
    shutter=0.35,
    include_objects=None,
    exclude_objects=None,
):
    """Enable velocity-based motion blur with per-object filtering so tracked hero subjects stay sharp."""
    scene.render.use_motion_blur = True
    if hasattr(scene.render, "motion_blur_shutter"):
        scene.render.motion_blur_shutter = float(shutter)
    inc = set(include_objects or [])
    exc = set(exclude_objects or [])
    for obj in scene.objects:
        if obj.type != "MESH":
            continue
        enabled = True
        if inc:
            enabled = obj.name in inc
        if obj.name in exc:
            enabled = False
        if hasattr(obj, "cycles") and hasattr(obj.cycles, "use_motion_blur"):
            obj.cycles.use_motion_blur = enabled
        if hasattr(obj, "use_motion_blur"):
            obj.use_motion_blur = enabled
    return scene.render




def city_context(
    scene,
    name="VE_CityContext",
    hero_clearance=16.0,
    radius=95.0,
    buildings=32,
    trees=24,
    cars=10,
    seed=97,
):
    """Stylized architectural city block (streets, sidewalks, trees, cars, surrounding skyline) so hero towers never float in a void."""
    rng = random.Random(seed)
    root = bpy.data.objects.new(name, None)
    _link(root)

    def _mat(mname, rgba, rough=0.72, metal=0.0):
        m = bpy.data.materials.new(mname)
        m.use_nodes = True
        b = m.node_tree.nodes.get("Principled BSDF")
        if b:
            b.inputs["Base Color"].default_value = rgba
            b.inputs["Roughness"].default_value = rough
            b.inputs["Metallic"].default_value = metal
        return m

    road_m = _mat(f"{name}_Road", (0.19, 0.21, 0.24, 1.0), 0.78)
    walk_m = _mat(f"{name}_Sidewalk", (0.76, 0.78, 0.80, 1.0), 0.82)
    bldg_m = _mat(f"{name}_Bldg", (0.74, 0.77, 0.82, 1.0), 0.65)
    tree_m = _mat(f"{name}_Tree", (0.28, 0.52, 0.24, 1.0), 0.72)
    car_m = _mat(f"{name}_Car", (0.88, 0.90, 0.93, 1.0), 0.28, 0.35)

    # Ground asphalt plane
    bpy.ops.mesh.primitive_plane_add(size=float(radius) * 2.2, location=(0.0, 0.0, -0.06))
    ground = bpy.context.active_object
    ground.name = f"{name}_Ground"
    ground.parent = root
    ground.data.materials.append(road_m)

    # Perimeter sidewalk apron around hero lot
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 0.0, -0.02))
    apron = bpy.context.active_object
    apron.name = f"{name}_Apron"
    apron.scale = (float(hero_clearance) * 1.4, float(hero_clearance) * 1.4, 0.06)
    apron.parent = root
    apron.data.materials.append(walk_m)

    # Surrounding mid-rise and high-rise skyline blocks outside hero_clearance
    for i in range(max(0, int(buildings))):
        ang = rng.uniform(0.0, math.tau)
        dist = rng.uniform(float(hero_clearance) + 8.0, float(radius))
        bx, by = math.cos(ang) * dist, math.sin(ang) * dist
        bw, bd = rng.uniform(7.0, 16.0), rng.uniform(7.0, 16.0)
        bh = rng.uniform(10.0, 46.0 if dist > float(hero_clearance) + 28.0 else 24.0)
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(bx, by, bh * 0.5))
        b = bpy.context.active_object
        b.name = f"{name}_Tower{i}"
        b.scale = (bw, bd, bh)
        b.parent = root
        b.data.materials.append(bldg_m)

    for j in range(max(0, int(trees))):
        ang = rng.uniform(0.0, math.tau)
        dist = rng.uniform(float(hero_clearance) * 0.85, float(radius) * 0.65)
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=rng.uniform(1.1, 2.0), location=(math.cos(ang) * dist, math.sin(ang) * dist, 2.2))
        tr = bpy.context.active_object
        tr.name = f"{name}_Tree{j}"
        tr.parent = root
        tr.data.materials.append(tree_m)

    for k in range(max(0, int(cars))):
        side = 1 if k % 2 == 0 else -1
        cx = rng.uniform(-float(radius) * 0.5, float(radius) * 0.5)
        cy = side * (float(hero_clearance) * 0.92 + 2.2)
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(cx, cy, 0.7))
        c = bpy.context.active_object
        c.name = f"{name}_Car{k}"
        c.scale = (4.0, 1.8, 1.3)
        c.parent = root
        c.data.materials.append(car_m)
    return root


# ---------------------------------------------------------------------------
# 6. DECLARATIVE DISPATCHER (film.json -> world.fx)
# ---------------------------------------------------------------------------

BUILDERS = {
    "wind_streamlines": wind_streamlines,
    "blowing_dust": blowing_dust,
    "wind_debris": wind_debris_particles,
    "rain": rain,
    "snow": snow,
    "clouds": clouds,
    "fog": fog,
    "lightning": lightning,
    "water": water,
    "fire": fire,
    "smoke": smoke,
    "steam": steam,
    "force_field": force_field,
    "cloth_flag": cloth_flag,
    "camera_dof": camera_dof,
    "camera_shake": camera_shake,
    "compositor_grade": compositor_grade,
    "god_rays": god_rays,
    "height_fog": height_fog,
    "planar_reflection": planar_reflection,
    "physical_sky": physical_sky,
    "flow_mist": flow_mist,
    "reflection_probe": reflection_probe,
    "ripple_splash": ripple_splash,
    "heat_haze": heat_haze,
    "motion_blur": motion_blur,
    "city_context": city_context,
}


def build_fx(scene, ctx, fx_list, total_frames):
    """Build declarative Blender FX specs from `film.json` -> `world.fx`."""
    created = []
    if not fx_list:
        return created
    fps = scene.render.fps or 24
    for idx, raw in enumerate(fx_list):
        if not isinstance(raw, dict):
            continue
        spec = dict(raw)
        kind = spec.pop("type", None)
        if kind not in BUILDERS:
            raise ValueError(f"Unknown world.fx type {kind!r}; supported: {sorted(BUILDERS)}")
        spec.pop("id", None)
        # Convert optional t0/t1 seconds into f0/f1 frames
        if "t0" in spec:
            spec["f0"] = max(1, int(round(float(spec.pop("t0")) * fps)) + 1)
        if "t1" in spec:
            spec["f1"] = min(total_frames, int(round(float(spec.pop("t1")) * fps)) + 1)
        fn = BUILDERS[kind]
        created.append(fn(scene, **spec))
    return created
