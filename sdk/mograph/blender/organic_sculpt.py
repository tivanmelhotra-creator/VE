"""Non-generative organic character sculpting & tailored cloth-fold SDK for Blender 5.2+.

Zero generative 3D mesh models, zero external pip dependencies (pure stdlib + native bpy/bmesh).
Directly breaks the rigid cylindrical-lofting ceiling on organic characters and garments via:
- Parametric Metaball + Voxel Remesh + Smooth + Polymer-Clay Micro-Relief sculpting
  (supporting negative metaballs to carve eye sockets, ear hollows, and facial planes)
- Expressive organic eyelid shells wrapping eyeballs (droopy/alert clay-sculpted lids)
- Tailored garment drape & cloth-fold modeling with border-pinned hems/cuffs/collars
  (zero sausage ballooning) and optional Blender Cloth physics bake against body collisions
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Iterable, Sequence


# ---------------------------------------------------------------------------
# 1. Pure-Python Parametric Blueprints & Fold Math (importable outside Blender)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class MetaPrimitive:
    """Single positive or negative metaball element for organic clay sculpting."""
    kind: str = "ELLIPSOID"  # BALL | CAPSULE | ELLIPSOID | PLANE | CUBE
    center: tuple[float, float, float] = (0.0, 0.0, 0.0)
    radius: float = 0.05
    scale: tuple[float, float, float] = (1.0, 1.0, 1.0)
    rotation_deg: tuple[float, float, float] = (0.0, 0.0, 0.0)
    stiffness: float = 2.0
    negative: bool = False


@dataclass(frozen=True)
class FoldSpec:
    """Deterministic garment fold/drape crease specification."""
    axis: str = "Z"          # Primary hang or crease axis ('X', 'Y', 'Z')
    amplitude: float = 0.004  # Displacement amplitude in meters
    frequency: float = 6.0    # Angular or spatial wave cycles
    phase: float = 0.0        # Phase offset in radians
    z_min: float = 0.0        # Normalized height [0, 1] start
    z_max: float = 1.0        # Normalized height [0, 1] end
    pin_margin: float = 0.08  # Smooth zero-displacement fade near z_min / z_max borders


def build_character_head_blueprint(
    head_height: float = 0.25,
    head_width: float = 0.155,
    jaw_taper: float = 0.70,
    brow_ridge: bool = True,
    eye_sockets: bool = True,
    cheek_fullness: float = 1.0,
    nose_length: float = 0.055,
    ear_size: float = 0.040,
    center_z: float = 1.62,
) -> list[MetaPrimitive]:
    """Generate a parametric positive+negative metaball recipe for an organic character head.

    Coordinates follow Blender convention: +X right, -Y front (facing camera), +Z up.
    """
    hh = float(head_height)
    hw = float(head_width)
    jt = max(0.45, min(1.0, float(jaw_taper)))
    cf = max(0.4, min(1.6, float(cheek_fullness)))
    nl = float(nose_length)
    es = float(ear_size)
    cz = float(center_z)

    prims: list[MetaPrimitive] = [
        # Cranium dome
        MetaPrimitive(
            kind="ELLIPSOID",
            center=(0.0, 0.008, cz + hh * 0.16),
            radius=hw * 0.56,
            scale=(0.94, 1.06, 1.02),
            stiffness=2.2,
        ),
        # Mid-face bridge
        MetaPrimitive(
            kind="ELLIPSOID",
            center=(0.0, -hw * 0.10, cz - hh * 0.02),
            radius=hw * 0.46,
            scale=(0.88, 0.92, 1.15),
            stiffness=2.0,
        ),
        # Lower jaw / chin taper
        MetaPrimitive(
            kind="ELLIPSOID",
            center=(0.0, -hw * 0.14, cz - hh * 0.30),
            radius=hw * 0.34 * jt,
            scale=(0.82, 0.95, 1.18),
            stiffness=2.4,
        ),
        # Chin tip
        MetaPrimitive(
            kind="BALL",
            center=(0.0, -hw * 0.26, cz - hh * 0.42),
            radius=hw * 0.16 * jt,
            stiffness=2.5,
        ),
        # Cheekbones (left & right)
        MetaPrimitive(
            kind="ELLIPSOID",
            center=(-hw * 0.30, -hw * 0.22, cz - hh * 0.06),
            radius=hw * 0.21 * cf,
            scale=(0.85, 0.78, 0.95),
            stiffness=1.8,
        ),
        MetaPrimitive(
            kind="ELLIPSOID",
            center=(hw * 0.30, -hw * 0.22, cz - hh * 0.06),
            radius=hw * 0.21 * cf,
            scale=(0.85, 0.78, 0.95),
            stiffness=1.8,
        ),
        # Nose bridge & sculpted tip
        MetaPrimitive(
            kind="CAPSULE",
            center=(0.0, -hw * 0.48, cz - hh * 0.02),
            radius=hw * 0.085,
            scale=(0.72, 1.0, max(0.8, nl / max(1e-4, hw * 0.35))),
            rotation_deg=(18.0, 0.0, 0.0),
            stiffness=2.8,
        ),
        MetaPrimitive(
            kind="BALL",
            center=(0.0, -hw * 0.54 - nl * 0.22, cz - hh * 0.10),
            radius=hw * 0.105,
            stiffness=2.6,
        ),
        # Smooth neck transition
        MetaPrimitive(
            kind="CAPSULE",
            center=(0.0, 0.015, cz - hh * 0.56),
            radius=hw * 0.25,
            scale=(0.92, 0.96, 1.35),
            stiffness=2.2,
        ),
    ]

    if brow_ridge:
        prims.append(
            MetaPrimitive(
                kind="CAPSULE",
                center=(0.0, -hw * 0.42, cz + hh * 0.13),
                radius=hw * 0.11,
                scale=(1.85, 0.62, 0.68),
                rotation_deg=(0.0, 90.0, 0.0),
                stiffness=2.3,
            )
        )

    if eye_sockets:
        # Negative metaballs carve soft organic eye sockets cleanly into the clay face
        for side in (-1.0, 1.0):
            prims.append(
                MetaPrimitive(
                    kind="ELLIPSOID",
                    center=(side * hw * 0.22, -hw * 0.46, cz + hh * 0.04),
                    radius=hw * 0.15,
                    scale=(1.05, 0.85, 0.88),
                    stiffness=2.4,
                    negative=True,
                )
            )

    if es > 0.0:
        for side in (-1.0, 1.0):
            # Ear outer shell
            prims.append(
                MetaPrimitive(
                    kind="ELLIPSOID",
                    center=(side * (hw * 0.52 + es * 0.28), 0.005, cz - hh * 0.04),
                    radius=es * 0.65,
                    scale=(0.45, 0.78, 1.15),
                    rotation_deg=(0.0, side * 12.0, side * -14.0),
                    stiffness=2.8,
                )
            )
            # Negative ear hollow
            prims.append(
                MetaPrimitive(
                    kind="ELLIPSOID",
                    center=(side * (hw * 0.54 + es * 0.36), -es * 0.16, cz - hh * 0.04),
                    radius=es * 0.34,
                    scale=(0.55, 0.72, 0.92),
                    stiffness=2.6,
                    negative=True,
                )
            )

    return prims


def build_character_torso_limb_blueprint(
    shoulder_width: float = 0.38,
    chest_depth: float = 0.20,
    waist_width: float = 0.27,
    torso_height: float = 0.50,
    pelvis_z: float = 0.96,
) -> list[MetaPrimitive]:
    """Generate a fused organic torso + shoulder/deltoid metaball recipe (zero rigid cylinder joints)."""
    sw = float(shoulder_width)
    cd = float(chest_depth)
    ww = float(waist_width)
    th = float(torso_height)
    pz = float(pelvis_z)

    prims: list[MetaPrimitive] = [
        # Upper ribcage / chest mass
        MetaPrimitive(
            kind="ELLIPSOID",
            center=(0.0, 0.0, pz + th * 0.72),
            radius=sw * 0.36,
            scale=(1.12, cd / max(1e-4, sw * 0.72), 0.96),
            stiffness=2.0,
        ),
        # Tapered waist / abdomen
        MetaPrimitive(
            kind="ELLIPSOID",
            center=(0.0, 0.005, pz + th * 0.36),
            radius=ww * 0.44,
            scale=(1.0, (cd * 0.85) / max(1e-4, ww * 0.88), 1.12),
            stiffness=1.9,
        ),
        # Pelvis / hips
        MetaPrimitive(
            kind="ELLIPSOID",
            center=(0.0, 0.01, pz + th * 0.08),
            radius=ww * 0.48,
            scale=(1.08, (cd * 0.92) / max(1e-4, ww * 0.96), 0.85),
            stiffness=2.1,
        ),
    ]
    # Rounded organic deltoid / shoulder caps
    for side in (-1.0, 1.0):
        prims.append(
            MetaPrimitive(
                kind="ELLIPSOID",
                center=(side * sw * 0.46, 0.0, pz + th * 0.82),
                radius=cd * 0.36,
                scale=(1.05, 0.92, 1.12),
                stiffness=2.2,
            )
        )
    return prims


def _smoothstep(edge0: float, edge1: float, x: float) -> float:
    if edge1 <= edge0:
        return 1.0 if x >= edge0 else 0.0
    t = max(0.0, min(1.0, (x - edge0) / (edge1 - edge0)))
    return t * t * (3.0 - 2.0 * t)


def compute_cloth_fold_displacement(
    angle_rad: float,
    z_norm: float,
    folds: Sequence[FoldSpec],
) -> float:
    """Compute radial cloth-fold displacement at (angle_rad, z_norm in [0, 1]) with pinned borders.

    Guarantees 0.0 displacement at z_norm == 0.0 and z_norm == 1.0 when pin_margin > 0 so hems,
    cuffs, and collars stay razor-crisp and never balloon.
    """
    z = max(0.0, min(1.0, float(z_norm)))
    total = 0.0
    for f in folds:
        if z < f.z_min or z > f.z_max:
            continue
        span = max(1e-6, f.z_max - f.z_min)
        u = (z - f.z_min) / span
        pm = max(0.0, min(0.45, float(f.pin_margin)))
        if pm > 0.0:
            env = _smoothstep(0.0, pm, u) * _smoothstep(0.0, pm, 1.0 - u)
        else:
            env = 1.0

        axis = str(f.axis).upper()
        if axis == "Z":
            # Vertical gravity drape pleats around circumference + gentle vertical modulation
            wave = math.sin(angle_rad * float(f.frequency) + float(f.phase))
            wave *= 0.65 + 0.35 * math.sin(math.pi * u)
        else:
            # Horizontal bend creases (elbows, knees, waist)
            wave = math.sin(u * math.pi * float(f.frequency) + float(f.phase))
            wave *= 0.70 + 0.30 * math.cos(angle_rad + float(f.phase))
        total += float(f.amplitude) * env * wave
    return total


# ---------------------------------------------------------------------------
# 2. Native Blender 5.2+ Sculpting, Voxel Remesh & Cloth-Fold Builders
# ---------------------------------------------------------------------------

def _link(obj, parent=None, collection=None):
    import bpy

    col = collection or bpy.context.scene.collection
    if obj.name not in col.objects:
        col.objects.link(obj)
    if parent is not None:
        obj.parent = parent
    return obj


def _set_smooth_shading(mesh) -> None:
    for poly in mesh.polygons:
        poly.use_smooth = True


def metaball_influence_radius(
    visual_radius: float,
    threshold: float = 0.6,
    stiffness: float = 2.0,
) -> float:
    """Convert desired physical visual surface radius (m) to Blender MetaElement influence radius.

    Blender's Wyvill metaball field satisfies stiffness * (1 - (r/R)^2)^3 = threshold, so a raw
    MetaElement with radius=R only surfaces at r_vis = R * sqrt(1 - (threshold/stiffness)^(1/3))
    (~0.575*R at default threshold=0.6, stiffness=2.0). Inverting this guarantees accurate scale.
    """
    vr = max(1e-4, float(visual_radius))
    ratio = max(1e-4, min(0.95, float(threshold) / max(1e-4, float(stiffness))))
    iso_frac = math.sqrt(max(0.05, 1.0 - (ratio ** (1.0 / 3.0))))
    return vr / iso_frac


def build_metaball_sculpt_mesh(
    name: str,
    primitives: Sequence[MetaPrimitive],
    resolution: float = 0.012,
    voxel_size: float = 0.008,
    smooth_iterations: int = 6,
    smooth_factor: float = 0.5,
    clay_micro_strength: float = 0.0014,
    clay_micro_scale: float = 0.055,
    mat=None,
    parent=None,
):
    """Sculpt a continuous organic mesh from positive & negative Metaballs + Voxel Remesh + Smooth.

    Returns a clean, manifold, smooth-shaded Blender Mesh object ready for rigging, UVs, or PBR.
    """
    import bpy
    from mathutils import Euler

    if not primitives:
        raise ValueError("primitives must contain at least one MetaPrimitive")

    mball_data = bpy.data.metaballs.new(name + "_MetaData")
    mball_data.resolution = max(0.003, float(resolution))
    mball_data.render_resolution = max(0.003, float(resolution) * 0.8)
    mball_data.threshold = 0.6

    for p in primitives:
        el = mball_data.elements.new()
        kind = str(p.kind).upper()
        el.type = kind if kind in {"BALL", "CAPSULE", "PLANE", "ELLIPSOID", "CUBE"} else "ELLIPSOID"
        el.co = tuple(float(v) for v in p.center)
        stiff = max(0.01, min(10.0, float(p.stiffness)))
        el.stiffness = stiff
        el.radius = metaball_influence_radius(p.radius, mball_data.threshold, stiff)
        # In Blender MetaElement, size_x/y/z are dimensionless multipliers of radius (not meters)
        el.size_x = max(1e-4, float(p.scale[0]))
        el.size_y = max(1e-4, float(p.scale[1]))
        el.size_z = max(1e-4, float(p.scale[2]))
        el.use_negative = bool(p.negative)
        rx, ry, rz = (math.radians(float(a)) for a in p.rotation_deg)
        el.rotation = Euler((rx, ry, rz), "XYZ").to_quaternion()

    mball_obj = bpy.data.objects.new(name + "_MetaTmp", mball_data)
    _link(mball_obj)

    depsgraph = bpy.context.evaluated_depsgraph_get()
    depsgraph.update()
    eval_obj = mball_obj.evaluated_get(depsgraph)
    mesh = bpy.data.meshes.new_from_object(eval_obj)
    mesh.name = name + "_Mesh"
    _set_smooth_shading(mesh)

    # Remove temporary metaball
    bpy.data.objects.remove(mball_obj, do_unlink=True)
    bpy.data.metaballs.remove(mball_data)

    obj = bpy.data.objects.new(name, mesh)
    _link(obj, parent=parent)
    if mat is not None:
        obj.data.materials.append(mat)

    apply_voxel_remesh_and_smooth(
        obj,
        voxel_size=voxel_size,
        smooth_iterations=smooth_iterations,
        smooth_factor=smooth_factor,
        clay_micro_strength=clay_micro_strength,
        clay_micro_scale=clay_micro_scale,
    )
    return obj


def apply_voxel_remesh_and_smooth(
    obj,
    voxel_size: float = 0.008,
    smooth_iterations: int = 5,
    smooth_factor: float = 0.5,
    clay_micro_strength: float = 0.0,
    clay_micro_scale: float = 0.055,
):
    """Attach Voxel Remesh + Smooth + optional Polymer-Clay Micro-Displacement to any organic mesh."""
    import bpy

    if voxel_size > 0.0:
        rm = obj.modifiers.new(name="OrganicVoxelRemesh", type="REMESH")
        rm.mode = "VOXEL"
        rm.voxel_size = max(0.001, float(voxel_size))
        rm.use_smooth_shade = True
        if hasattr(rm, "adaptivity"):
            rm.adaptivity = 0.0

    if smooth_iterations > 0:
        sm = obj.modifiers.new(name="OrganicSmooth", type="SMOOTH")
        sm.factor = max(0.0, min(1.0, float(smooth_factor)))
        sm.iterations = int(smooth_iterations)

    if clay_micro_strength > 0.0:
        tex = bpy.data.textures.new(obj.name + "_ClayMicroTex", type="CLOUDS")
        tex.noise_scale = max(0.005, float(clay_micro_scale))
        tex.noise_depth = 3
        disp = obj.modifiers.new(name="ClayMicroRelief", type="DISPLACE")
        disp.texture = tex
        disp.strength = float(clay_micro_strength)
        disp.mid_level = 0.5
        disp.direction = "NORMAL"

    return obj


def carve_eyelids_and_sockets(
    name: str,
    eye_centers: Sequence[tuple[float, float, float]],
    eye_radius: float = 0.017,
    upper_lid_droop: float = 0.35,
    lower_lid_puff: float = 0.18,
    thickness: float = 0.0032,
    mat=None,
    parent=None,
):
    """Build sculpted upper & lower clay eyelids wrapping eyeballs for expressive character faces."""
    import bpy
    import bmesh
    from mathutils import Vector

    created = []
    r_outer = float(eye_radius) * 1.14
    droop = max(0.0, min(0.75, float(upper_lid_droop)))
    puff = max(0.0, min(0.50, float(lower_lid_puff)))

    for idx, center in enumerate(eye_centers):
        cx, cy, cz = (float(c) for c in center)
        for lid_kind in ("Upper", "Lower"):
            bm = bmesh.new()
            bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=14, radius=r_outer)
            # Keep only front-facing dome shell for upper or lower lid
            to_delete = []
            for v in bm.verts:
                # Front is -Y in Blender character convention
                if v.co.y > r_outer * 0.25:
                    to_delete.append(v)
                    continue
                if lid_kind == "Upper":
                    # Upper lid covers from z >= -droop*r_outer up to top
                    cutoff = -droop * r_outer * 0.55
                    if v.co.z < cutoff:
                        to_delete.append(v)
                else:
                    # Lower lid covers bottom arc
                    cutoff = -r_outer * (0.28 + (0.35 - puff * 0.5))
                    if v.co.z > cutoff:
                        to_delete.append(v)

            if to_delete:
                bmesh.ops.delete(bm, geom=list(set(to_delete)), context="VERTS")

            mesh = bpy.data.meshes.new(f"{name}_{idx}_{lid_kind}_Mesh")
            bm.to_mesh(mesh)
            bm.free()
            _set_smooth_shading(mesh)

            lid_obj = bpy.data.objects.new(f"{name}_{idx}_{lid_kind}", mesh)
            lid_obj.location = Vector((cx, cy, cz))
            _link(lid_obj, parent=parent)
            if mat is not None:
                lid_obj.data.materials.append(mat)

            sol = lid_obj.modifiers.new(name="LidThickness", type="SOLIDIFY")
            sol.thickness = float(thickness)
            sol.offset = 1.0
            sol.use_rim = True

            sub = lid_obj.modifiers.new(name="LidSmooth", type="SUBSURF")
            sub.levels = 1
            sub.render_levels = 2
            created.append(lid_obj)

    return created


def create_tailored_garment_with_folds(
    garment_obj,
    folds: Sequence[FoldSpec] | None = None,
    solidify_thickness: float = 0.0042,
    preserve_border_margin: float = 0.08,
    subsurf_levels: int = 1,
    use_cloth_sim: bool = False,
    cloth_frames: int = 12,
    collision_objs: Sequence = (),
):
    """Apply border-pinned tailored cloth folds, real fabric thickness & optional Cloth physics bake.

    Directly prevents hem/cuff/collar sausage ballooning by zeroing fold displacement at borders,
    populating a `PinBorder` vertex group, and setting `boundary_smooth = 'PRESERVE_CORNERS'`.
    """
    import bpy
    from mathutils import Vector

    mesh = garment_obj.data
    if not mesh.vertices:
        return garment_obj

    zs = [v.co.z for v in mesh.vertices]
    z_min, z_max = min(zs), max(zs)
    z_span = max(1e-6, z_max - z_min)
    xs = [v.co.x for v in mesh.vertices]
    ys = [v.co.y for v in mesh.vertices]
    cx = 0.5 * (min(xs) + max(xs))
    cy = 0.5 * (min(ys) + max(ys))

    active_folds = list(folds) if folds is not None else [
        FoldSpec(axis="Z", amplitude=0.0035, frequency=5.0, phase=0.4, z_min=0.0, z_max=1.0, pin_margin=preserve_border_margin),
        FoldSpec(axis="X", amplitude=0.0025, frequency=3.0, phase=1.1, z_min=0.15, z_max=0.85, pin_margin=preserve_border_margin),
    ]

    pin_vg = garment_obj.vertex_groups.get("PinBorder") or garment_obj.vertex_groups.new(name="PinBorder")
    pm = max(0.01, min(0.45, float(preserve_border_margin)))

    for v in mesh.vertices:
        zn = (v.co.z - z_min) / z_span
        dx = v.co.x - cx
        dy = v.co.y - cy
        r = math.hypot(dx, dy)
        ang = math.atan2(dy, dx)

        # Pin top collar/waist & bottom hem/cuff borders
        edge_dist = min(zn, 1.0 - zn)
        pin_w = 1.0 - _smoothstep(0.0, pm, edge_dist)
        if pin_w > 0.01:
            pin_vg.add([v.index], float(pin_w), "REPLACE")

        if r > 1e-5 and active_folds:
            disp = compute_cloth_fold_displacement(ang, zn, active_folds)
            v.co = Vector((v.co.x + (dx / r) * disp, v.co.y + (dy / r) * disp, v.co.z))

    mesh.update()
    _set_smooth_shading(mesh)

    if use_cloth_sim and int(cloth_frames) > 0:
        for col_obj in collision_objs:
            if not any(m.type == "COLLISION" for m in col_obj.modifiers):
                col_mod = col_obj.modifiers.new(name="BodyCollision", type="COLLISION")
                if hasattr(col_mod, "settings"):
                    col_mod.settings.thickness_outer = 0.006
        cloth_mod = garment_obj.modifiers.new(name="TailoredClothSim", type="CLOTH")
        cloth_mod.settings.vertex_group_mass = "PinBorder"
        cloth_mod.settings.quality = 5
        cloth_mod.settings.mass = 0.25
        cloth_mod.settings.tension_stiffness = 18.0
        cloth_mod.settings.bending_stiffness = 0.8
        cloth_mod.collision_settings.distance_min = 0.005

        scene = bpy.context.scene
        orig_frame = scene.frame_current
        for f in range(1, int(cloth_frames) + 1):
            scene.frame_set(f)
        # Bake resting drape into mesh geometry so downstream rigging is clean & deterministic
        depsgraph = bpy.context.evaluated_depsgraph_get()
        eval_g = garment_obj.evaluated_get(depsgraph)
        baked_mesh = bpy.data.meshes.new_from_object(eval_g)
        baked_mesh.name = garment_obj.name + "_DrapedMesh"
        _set_smooth_shading(baked_mesh)
        old_mesh = garment_obj.data
        garment_obj.modifiers.remove(cloth_mod)
        garment_obj.data = baked_mesh
        if old_mesh.users == 0:
            bpy.data.meshes.remove(old_mesh)
        scene.frame_set(orig_frame)

    if solidify_thickness > 0.0:
        sol = garment_obj.modifiers.new(name="TailoredThickness", type="SOLIDIFY")
        sol.thickness = float(solidify_thickness)
        sol.offset = 1.0
        sol.use_rim = True

    if subsurf_levels > 0:
        sub = garment_obj.modifiers.new(name="TailoredSmooth", type="SUBSURF")
        sub.levels = int(subsurf_levels)
        sub.render_levels = max(1, int(subsurf_levels))
        if hasattr(sub, "boundary_smooth"):
            sub.boundary_smooth = "PRESERVE_CORNERS"

    return garment_obj
