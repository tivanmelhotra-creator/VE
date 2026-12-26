"""Blender 5.2+ organic modeling, rigging, articulated kinematics, grounded studio & 3D engineering diagrams.

Zero external pip dependencies (uses only bpy, bmesh, mathutils, math).
Designed for unrestricted native Blender workflows:
- Organic clay-like terrain / pits / lattice deformation (no blocky cube stacks)
- Multi-bone flexural sway Armatures & SimpleDeform bends (no rigid stick tilt)
- Articulated mechanical rigs: STRETCH_TO tension cables & paired DAMPED_TRACK telescoping dampers
- Infinite Z=0 Cycles Shadow-Catcher studio & thin transparent architectural glass
- Story-driven 3D engineering visuals: load arrows & animated wind streamlines
"""
from __future__ import annotations

import math
from typing import Iterable, Sequence

import bpy
import bmesh
from mathutils import Matrix, Vector


def _link(obj, parent=None, collection=None):
    col = collection or bpy.context.scene.collection
    if obj.name not in col.objects:
        col.objects.link(obj)
    if parent is not None:
        obj.parent = parent
    return obj


# ---------------------------------------------------------------------------
# 1. Organic Clay-Like Terrain / Pit Modeling & Lattice Deformation
# ---------------------------------------------------------------------------

def create_organic_terrain_or_pit(
    name: str,
    size: tuple[float, float] = (24.0, 24.0),
    subdivisions: int = 64,
    pit_center: tuple[float, float] = (0.0, 0.0),
    pit_radius: float = 0.0,
    pit_depth: float = 0.0,
    rim_berm: float = 0.0,
    noise_strength: float = 0.16,
    noise_scale: float = 2.4,
    noise_depth: int = 4,
    z_base: float = 0.0,
    mat=None,
    parent=None,
):
    """Build a smooth subdivided organic ground surface or excavated pit (zero blocky steps).

    Uses smooth cosine/Hermite radial falloff for the pit depression (plus optional rim berm)
    combined with a non-destructive Procedural Clouds Displace modifier and smooth shading.
    """
    bm = bmesh.new()
    bmesh.ops.create_grid(
        bm,
        x_segments=max(4, int(subdivisions)),
        y_segments=max(4, int(subdivisions)),
        size=1.0,
    )
    sx, sy = float(size[0]) * 0.5, float(size[1]) * 0.5
    cx, cy = float(pit_center[0]), float(pit_center[1])
    pr = max(0.0, float(pit_radius))
    pd = float(pit_depth)
    berm = float(rim_berm)

    for v in bm.verts:
        x = v.co.x * sx
        y = v.co.y * sy
        z = float(z_base)
        if pr > 1e-6 and (abs(pd) > 1e-6 or abs(berm) > 1e-6):
            r = math.hypot(x - cx, y - cy)
            if r < pr:
                u = r / pr
                # Smoothstep bowl profile (C1 continuous at center and rim)
                bowl = 0.5 * (1.0 + math.cos(math.pi * u))
                z -= pd * (bowl ** 1.35)
            if berm > 0.0 and pr * 0.85 < r < pr * 1.55:
                u = (r - pr * 0.85) / (pr * 0.70)
                z += berm * math.sin(math.pi * u) ** 2
        v.co = Vector((x, y, z))

    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    for p in mesh.polygons:
        p.use_smooth = True

    obj = bpy.data.objects.new(name, mesh)
    _link(obj, parent=parent)
    if mat is not None:
        obj.data.materials.append(mat)

    if noise_strength > 0.0:
        tex = bpy.data.textures.new(name + "_DispTex", type="CLOUDS")
        tex.noise_scale = float(noise_scale)
        tex.noise_depth = int(noise_depth)
        mod = obj.modifiers.new(name="OrganicDisplace", type="DISPLACE")
        mod.texture = tex
        mod.strength = float(noise_strength)
        mod.mid_level = 0.5
        mod.direction = "Z"

    return obj


def apply_lattice_deform(
    objs: Sequence,
    resolution: tuple[int, int, int] = (3, 3, 4),
    margin: float = 0.05,
    name: str = "OrganicLattice",
):
    """Wrap one or more mesh objects in a fitted 3D Lattice cage for clay-like organic deformation."""
    if not isinstance(objs, (list, tuple)):
        objs = [objs]
    xs, ys, zs = [], [], []
    for o in objs:
        for corner in o.bound_box:
            w = o.matrix_world @ Vector(corner)
            xs.append(w.x)
            ys.append(w.y)
            zs.append(w.z)
    min_v = Vector((min(xs), min(ys), min(zs)))
    max_v = Vector((max(xs), max(ys), max(zs)))
    center = (min_v + max_v) * 0.5
    dims = max_v - min_v
    dims = Vector((max(dims.x, 1e-3) * (1.0 + margin),
                   max(dims.y, 1e-3) * (1.0 + margin),
                   max(dims.z, 1e-3) * (1.0 + margin)))

    lat_data = bpy.data.lattices.new(name + "_Data")
    lat_data.points_u = max(2, int(resolution[0]))
    lat_data.points_v = max(2, int(resolution[1]))
    lat_data.points_w = max(2, int(resolution[2]))
    lat_data.interpolation_type_u = "KEY_BSPLINE"
    lat_data.interpolation_type_v = "KEY_BSPLINE"
    lat_data.interpolation_type_w = "KEY_BSPLINE"

    lat_obj = bpy.data.objects.new(name, lat_data)
    lat_obj.location = center
    lat_obj.scale = dims
    _link(lat_obj)

    for o in objs:
        mod = o.modifiers.new(name=name + "_Mod", type="LATTICE")
        mod.object = lat_obj
    return lat_obj


# ---------------------------------------------------------------------------
# 2. Flexural Sway Armature & SimpleDeform Bend (No Rigid Stick Rotation)
# ---------------------------------------------------------------------------

def rig_flexural_sway_armature(
    objs: Sequence,
    base_z: float = 0.0,
    top_z: float = 40.0,
    num_bones: int = 6,
    center_xy: tuple[float, float] = (0.0, 0.0),
    name: str = "FlexSwayArmature",
    parent=None,
):
    """Build a vertical multi-bone Armature and bind mesh objects with smooth height weights.

    Prevents stiff rigid-body tilting on tall buildings, trees, poles, or flexible columns:
    base remains anchored at base_z while upper stories flex smoothly in a cantilever curve.
    """
    if not isinstance(objs, (list, tuple)):
        objs = [objs]
    n = max(2, int(num_bones))
    arm_data = bpy.data.armatures.new(name + "_Data")
    arm_obj = bpy.data.objects.new(name, arm_data)
    arm_obj.location = (float(center_xy[0]), float(center_xy[1]), float(base_z))
    _link(arm_obj, parent=parent)

    height = max(1e-3, float(top_z) - float(base_z))
    seg_h = height / n

    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")
    prev = None
    bone_names = []
    for i in range(n):
        bname = f"Flex_{i:02d}"
        bone_names.append(bname)
        b = arm_data.edit_bones.new(bname)
        b.head = Vector((0.0, 0.0, i * seg_h))
        b.tail = Vector((0.0, 0.0, (i + 1) * seg_h))
        if prev is not None:
            b.parent = prev
            b.use_connect = True
        prev = b
    bpy.ops.object.mode_set(mode="OBJECT")

    # Assign smooth overlapping vertical Gaussian weights per vertex
    for o in objs:
        if o.type != "MESH":
            continue
        vgroups = []
        for bname in bone_names:
            vg = o.vertex_groups.get(bname) or o.vertex_groups.new(name=bname)
            vgroups.append(vg)
        mw = o.matrix_world
        sigma = seg_h * 0.75
        for v in o.data.vertices:
            wz = (mw @ v.co).z
            h_rel = max(0.0, min(height, wz - base_z))
            weights = []
            for i in range(n):
                b_mid = (i + 0.5) * seg_h
                d = (h_rel - b_mid) / max(sigma, 1e-4)
                weights.append(math.exp(-0.5 * d * d))
            total = sum(weights) or 1.0
            for i, w in enumerate(weights):
                nw = w / total
                if nw > 1e-4:
                    vgroups[i].add([v.index], nw, "REPLACE")
        mod = o.modifiers.new(name=name + "_Mod", type="ARMATURE")
        mod.object = arm_obj
    return arm_obj


def animate_flexural_sway(
    arm_obj,
    frame_start: int,
    frame_end: int,
    max_tip_deg: float = 4.5,
    cycles: float = 2.0,
    axis: str = "X",
    steps: int = 24,
):
    """Keyframe smooth sinusoidal cantilever sway across all pose bones of an Armature."""
    bones = list(arm_obj.pose.bones)
    if not bones:
        return
    axis_idx = {"X": 0, "Y": 1, "Z": 2}.get(axis.upper(), 0)
    per_bone_rad = math.radians(max_tip_deg) / max(1, len(bones))
    span = max(1, int(frame_end) - int(frame_start))
    n_steps = max(4, int(steps))
    for k in range(n_steps + 1):
        u = k / n_steps
        f = int(round(frame_start + u * span))
        env = math.sin(math.pi * u)  # smooth ramp in & out
        val = math.sin(2.0 * math.pi * cycles * u) * env
        for idx, pb in enumerate(bones):
            pb.rotation_mode = "XYZ"
            # Upper bones flex slightly more than base bone
            gain = 0.4 + 1.2 * (idx / max(1, len(bones) - 1))
            rot = [0.0, 0.0, 0.0]
            rot[axis_idx] = per_bone_rad * gain * val
            pb.rotation_euler = tuple(rot)
            pb.keyframe_insert(data_path="rotation_euler", frame=f)


def add_flexural_bend_modifier(
    obj,
    angle_rad: float = 0.0,
    deform_axis: str = "Z",
    origin_at: tuple[float, float, float] | None = None,
    name: str = "FlexBend",
):
    """Add a SIMPLE_DEFORM (BEND) modifier with an optional pivot Empty for organic sway/bending."""
    mod = obj.modifiers.new(name=name, type="SIMPLE_DEFORM")
    mod.deform_method = "BEND"
    mod.deform_axis = deform_axis.upper()
    mod.angle = float(angle_rad)
    origin = None
    if origin_at is not None:
        origin = bpy.data.objects.new(f"{obj.name}_{name}_Origin", None)
        origin.location = Vector(origin_at)
        _link(origin, parent=obj.parent)
        mod.origin = origin
    return mod, origin


# ---------------------------------------------------------------------------
# 3. Articulated Mechanical Rigs (Zero Detached Cables or Pistons)
# ---------------------------------------------------------------------------

def _unit_y_cylinder(name: str, radius: float, length: float = 1.0, sides: int = 16, mat=None):
    """Create a cylinder mesh extending from local Y=0 to Y=length (ideal for STRETCH_TO / DAMPED_TRACK)."""
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=False,
        segments=sides,
        radius1=radius,
        radius2=radius,
        depth=length,
        matrix=Matrix.Translation((0.0, length * 0.5, 0.0)) @ Matrix.Rotation(math.radians(-90.0), 4, "X"),
    )
    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    for p in mesh.polygons:
        p.use_smooth = True
    obj = bpy.data.objects.new(name, mesh)
    if mat is not None:
        obj.data.materials.append(mat)
    return obj


def rig_tension_cable(
    name: str,
    anchor_top_obj,
    anchor_bot_obj,
    radius: float = 0.04,
    mat=None,
    parent=None,
):
    """Create a tension cable that stays locked to both anchors via COPY_LOCATION + STRETCH_TO."""
    bpy.context.view_layer.update()
    p0 = anchor_top_obj.matrix_world.translation
    p1 = anchor_bot_obj.matrix_world.translation
    rest_len = max(0.05, (p1 - p0).length)

    cable = _unit_y_cylinder(name, radius=radius, length=rest_len, sides=14, mat=mat)
    _link(cable, parent=parent)

    cl = cable.constraints.new(type="COPY_LOCATION")
    cl.target = anchor_top_obj

    st = cable.constraints.new(type="STRETCH_TO")
    st.target = anchor_bot_obj
    st.rest_length = rest_len
    st.volume = "NO_VOLUME"
    st.keep_axis = "PLANE_Z"
    return cable


def rig_telescoping_damper(
    name: str,
    base_anchor_obj,
    moving_anchor_obj,
    barrel_radius: float = 0.14,
    piston_radius: float = 0.07,
    barrel_ratio: float = 0.58,
    piston_ratio: float = 0.68,
    mat_barrel=None,
    mat_piston=None,
    parent=None,
):
    """Build a physically articulated hydraulic damper: swiveling barrel + telescoping piston rod.

    Both halves track each other via DAMPED_TRACK ('TRACK_Y') so the piston slides smoothly
    inside the barrel without ever detaching or floating at any swing amplitude.
    """
    bpy.context.view_layer.update()
    p0 = base_anchor_obj.matrix_world.translation
    p1 = moving_anchor_obj.matrix_world.translation
    rest_len = max(0.1, (p1 - p0).length)

    barrel = _unit_y_cylinder(
        f"{name}_Barrel", radius=barrel_radius, length=rest_len * barrel_ratio, sides=18, mat=mat_barrel
    )
    piston = _unit_y_cylinder(
        f"{name}_Piston", radius=piston_radius, length=rest_len * piston_ratio, sides=16, mat=mat_piston
    )
    _link(barrel, parent=parent)
    _link(piston, parent=parent)

    c_b_loc = barrel.constraints.new(type="COPY_LOCATION")
    c_b_loc.target = base_anchor_obj
    c_b_trk = barrel.constraints.new(type="DAMPED_TRACK")
    c_b_trk.target = moving_anchor_obj
    c_b_trk.track_axis = "TRACK_Y"

    c_p_loc = piston.constraints.new(type="COPY_LOCATION")
    c_p_loc.target = moving_anchor_obj
    c_p_trk = piston.constraints.new(type="DAMPED_TRACK")
    c_p_trk.target = base_anchor_obj
    c_p_trk.track_axis = "TRACK_Y"

    return barrel, piston


# ---------------------------------------------------------------------------
# 4. Seamless Z=0 Cycles Shadow-Catcher Studio & Thin Architectural Glass
# ---------------------------------------------------------------------------

def setup_shadow_catcher_studio(
    backdrop_rgb: tuple[float, float, float] = (0.93, 0.93, 0.93),
    floor_size: float = 280.0,
    z: float = 0.0,
    name: str = "Studio_ShadowCatcher",
):
    """Create an infinite-feel Z=0 Cycles Shadow-Catcher floor + matching bright studio World.

    Eliminates hard tabletop horizon seams and floating maquette plinths.
    """
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=2, y_segments=2, size=float(floor_size) * 0.5)
    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(mesh)
    bm.free()

    floor = bpy.data.objects.new(name, mesh)
    floor.location = (0.0, 0.0, float(z))
    floor.is_shadow_catcher = True
    _link(floor)

    scene = bpy.context.scene
    if scene.world is None:
        scene.world = bpy.data.worlds.new("StudioWorld")
    w = scene.world
    if hasattr(w, "use_nodes") and not w.use_nodes:
        w.use_nodes = True
    nt = w.node_tree
    bg = next((n for n in nt.nodes if n.type == "BACKGROUND"), None)
    if bg is None:
        bg = nt.nodes.new("ShaderNodeBackground")
        out = next((n for n in nt.nodes if n.type == "OUTPUT_WORLD"), None) or nt.nodes.new("ShaderNodeOutputWorld")
        nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
    bg.inputs["Color"].default_value = (backdrop_rgb[0], backdrop_rgb[1], backdrop_rgb[2], 1.0)
    bg.inputs["Strength"].default_value = 1.0
    return floor


def make_thin_arch_glass(
    name: str = "ArchGlass_Thin",
    tint: tuple[float, float, float, float] = (0.72, 0.84, 0.92, 1.0),
    base_alpha: float = 0.16,
    fresnel_alpha: float = 0.52,
    roughness: float = 0.04,
):
    """Physical thin-glass architectural curtain-wall shader (clear interior visibility + grazing sheen)."""
    mat = bpy.data.materials.new(name)
    if hasattr(mat, "use_nodes"):
        mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = tint
    bsdf.inputs["Roughness"].default_value = float(roughness)
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.85

    transp = nt.nodes.new("ShaderNodeBsdfTransparent")
    transp.inputs["Color"].default_value = (0.94, 0.97, 1.0, 1.0)

    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.28

    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.clamp = True
    mr.inputs["To Min"].default_value = float(base_alpha)
    mr.inputs["To Max"].default_value = float(fresnel_alpha)
    nt.links.new(lw.outputs["Facing"], mr.inputs["Value"])

    mix_vis = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(mr.outputs["Result"], mix_vis.inputs["Fac"])
    nt.links.new(transp.outputs["BSDF"], mix_vis.inputs[1])
    nt.links.new(bsdf.outputs["BSDF"], mix_vis.inputs[2])

    # Let shadow rays pass cleanly through curtain-wall glass
    lp = nt.nodes.new("ShaderNodeLightPath")
    mix_shad = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(lp.outputs["Is Shadow Ray"], mix_shad.inputs["Fac"])
    nt.links.new(mix_vis.outputs["Shader"], mix_shad.inputs[1])
    nt.links.new(transp.outputs["BSDF"], mix_shad.inputs[2])

    nt.links.new(mix_shad.outputs["Shader"], out.inputs["Surface"])
    return mat


# ---------------------------------------------------------------------------
# 5. Story-Driven 3D Engineering Diagrams (Load Arrows & Wind Streamlines)
# ---------------------------------------------------------------------------

def _accent_emissive_mat(name: str, rgba: tuple[float, float, float, float], emit_strength: float = 0.45):
    mat = bpy.data.materials.new(name)
    if hasattr(mat, "use_nodes"):
        mat.use_nodes = True
    bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf:
        bsdf.inputs["Base Color"].default_value = rgba
        bsdf.inputs["Roughness"].default_value = 0.35
        if "Emission Color" in bsdf.inputs:
            bsdf.inputs["Emission Color"].default_value = rgba
            bsdf.inputs["Emission Strength"].default_value = float(emit_strength)
    return mat


def make_animated_load_arrow(
    name: str,
    start: Sequence[float],
    end: Sequence[float],
    radius: float = 0.14,
    head_ratio: float = 0.28,
    color_rgba: tuple[float, float, float, float] = (0.90, 0.18, 0.14, 1.0),
    parent=None,
):
    """Create a crisp 3D force/load arrow mesh from start -> end."""
    p0 = Vector(start)
    p1 = Vector(end)
    vec = p1 - p0
    length = max(0.05, vec.length)
    head_len = length * max(0.15, min(0.5, head_ratio))
    shaft_len = max(0.01, length - head_len)

    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        segments=18,
        radius1=radius,
        radius2=radius,
        depth=shaft_len,
        matrix=Matrix.Translation((0.0, 0.0, shaft_len * 0.5)),
    )
    bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        segments=18,
        radius1=radius * 2.3,
        radius2=0.0,
        depth=head_len,
        matrix=Matrix.Translation((0.0, 0.0, shaft_len + head_len * 0.5)),
    )
    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    for p in mesh.polygons:
        p.use_smooth = True

    obj = bpy.data.objects.new(name, mesh)
    obj.location = p0
    obj.rotation_mode = "QUATERNION"
    obj.rotation_quaternion = vec.normalized().to_track_quat("Z", "Y")
    obj.data.materials.append(_accent_emissive_mat(name + "_Mat", color_rgba))
    _link(obj, parent=parent)
    return obj


def make_wind_streamline(
    name: str,
    points: Iterable[Sequence[float]],
    radius: float = 0.07,
    color_rgba: tuple[float, float, float, float] = (0.16, 0.64, 0.94, 1.0),
    frame_start: int | None = None,
    frame_end: int | None = None,
    parent=None,
):
    """Create a smooth 3D airflow streamline curve with optional animated travelling bevel."""
    pts = [Vector(p) for p in points]
    curve_data = bpy.data.curves.new(name + "_Curve", type="CURVE")
    curve_data.dimensions = "3D"
    curve_data.bevel_depth = float(radius)
    curve_data.bevel_resolution = 4
    curve_data.use_fill_caps = True

    spline = curve_data.splines.new("NURBS")
    spline.points.add(max(0, len(pts) - 1))
    for i, pt in enumerate(pts):
        spline.points[i].co = (pt.x, pt.y, pt.z, 1.0)
    spline.use_endpoint_u = True

    obj = bpy.data.objects.new(name, curve_data)
    obj.data.materials.append(_accent_emissive_mat(name + "_Mat", color_rgba, emit_strength=0.6))
    _link(obj, parent=parent)

    if frame_start is not None and frame_end is not None and frame_end > frame_start:
        f0, f1 = int(frame_start), int(frame_end)
        f_mid = f0 + int((f1 - f0) * 0.35)
        f_tail = f0 + int((f1 - f0) * 0.65)
        curve_data.bevel_factor_start = 0.0
        curve_data.bevel_factor_end = 0.0
        curve_data.keyframe_insert("bevel_factor_start", frame=f0)
        curve_data.keyframe_insert("bevel_factor_end", frame=f0)
        curve_data.bevel_factor_end = 1.0
        curve_data.keyframe_insert("bevel_factor_end", frame=f_mid)
        curve_data.bevel_factor_start = 0.0
        curve_data.keyframe_insert("bevel_factor_start", frame=f_tail)
        curve_data.bevel_factor_start = 1.0
        curve_data.keyframe_insert("bevel_factor_start", frame=f1)

    return obj
