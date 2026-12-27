"""
Blender 5.3.1 Pro Lookdev, Parametric SDF Cutaway, Precision Assembly & QA Kit.
100% headless-compatible (runs inside Blender 5.3+ bpy via uv + Python 3.13 or GUI Blender).
Zero generative 3D mesh dependencies. Zero asset-specific hardcoding.
"""
from __future__ import annotations

import math
from typing import Dict, Iterable, List, Optional, Sequence, Tuple


def apply_blender53_lookdev(
    scene,
    accent_keywords: Sequence[str] = ("arrow", "bearing", "dim", "load", "sway", "wind"),
    accent_energy: float = 650.0,
    accent_location: Tuple[float, float, float] = (-3.5, -10.0, 29.0),
    accent_target: Tuple[float, float, float] = (0.0, 0.0, 1.0),
    enable_compositor: bool = True,
    bloom_threshold: float = 1.05,
    bloom_strength: float = 0.14,
) -> Dict[str, object]:
    """
    Applies empirically verified Blender 5.3.1 lookdev upgrades:
      1. Principled BSDF 5.3.1 sockets: Transmission Dispersion + Coat (acrylic/water),
         Thin Wall (window glass), Anisotropic + Coat (steel/metal/bearings).
      2. Surgical Cycles Light Linking: raking rim light linked ONLY to accent/focus meshes
         (preserves matte arrow saturation and prevents blowing out concrete/background).
      3. Socket-safe Blender 5.3.1 Compositor: native Glare ('Bloom') + RGBA Color Balance.
    """
    import bpy
    from mathutils import Vector

    upgraded_mats: List[str] = []
    for mat in bpy.data.materials:
        if not getattr(mat, "node_tree", None):
            continue
        bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if not bsdf:
            continue
        mname = mat.name.lower()
        if any(k in mname for k in ("acrylic", "pool", "water")):
            if "Transmission Dispersion Scale" in bsdf.inputs:
                bsdf.inputs["Transmission Dispersion Scale"].default_value = 0.25
            if "Transmission Dispersion Abbe Number" in bsdf.inputs:
                bsdf.inputs["Transmission Dispersion Abbe Number"].default_value = 57.0
            if "Coat Weight" in bsdf.inputs:
                bsdf.inputs["Coat Weight"].default_value = 0.45
                bsdf.inputs["Coat Roughness"].default_value = 0.03
            upgraded_mats.append(f"{mat.name}:Dispersion+Coat")
        elif any(k in mname for k in ("glass", "window")):
            if "Thin Wall" in bsdf.inputs:
                bsdf.inputs["Thin Wall"].default_value = True
            upgraded_mats.append(f"{mat.name}:ThinWall")
        elif any(k in mname for k in ("steel", "metal", "bearing", "rebar")):
            if "Anisotropic" in bsdf.inputs:
                bsdf.inputs["Anisotropic"].default_value = 0.50
            if "Coat Weight" in bsdf.inputs:
                bsdf.inputs["Coat Weight"].default_value = 0.25
            upgraded_mats.append(f"{mat.name}:Aniso+Coat")

    linked_objs: List[str] = []
    ll_col = bpy.data.collections.get("LL_Accent_Focus_531") or bpy.data.collections.new("LL_Accent_Focus_531")
    for obj in scene.objects:
        if obj.type == "MESH" and any(k in obj.name.lower() for k in accent_keywords):
            if obj.name not in ll_col.objects:
                ll_col.objects.link(obj)
            linked_objs.append(obj.name)

    light_name = "Accent_Rim_LightLink_531"
    if linked_objs:
        old_l = bpy.data.objects.get(light_name)
        if old_l:
            bpy.data.objects.remove(old_l, do_unlink=True)
        ld = bpy.data.lights.new(name=light_name, type="AREA")
        ld.energy = accent_energy
        ld.color = (1.0, 0.97, 0.92)
        ld.size = 2.0
        lo = bpy.data.objects.new(name=light_name, object_data=ld)
        scene.collection.objects.link(lo)
        lo.location = accent_location
        direction = Vector(accent_target) - Vector(accent_location)
        lo.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        lo.light_linking.receiver_collection = ll_col

    comp_nodes: List[str] = []
    if enable_compositor:
        nt = getattr(scene, "compositing_node_group", None)
        if nt is None:
            nt = bpy.data.node_groups.new("Comp_531_Pro", "CompositorNodeTree")
            scene.compositing_node_group = nt
        scene.render.use_compositing = True
        nt.nodes.clear()
        nt.interface.clear()
        nt.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")

        rl = nt.nodes.new("CompositorNodeRLayers")
        glare = nt.nodes.new("CompositorNodeGlare")
        if "Type" in glare.inputs:
            glare.inputs["Type"].default_value = "Bloom"
        if "Quality" in glare.inputs:
            glare.inputs["Quality"].default_value = "High"
        if "Threshold" in glare.inputs:
            glare.inputs["Threshold"].default_value = bloom_threshold
        if "Strength" in glare.inputs:
            glare.inputs["Strength"].default_value = bloom_strength
        if "Size" in glare.inputs:
            glare.inputs["Size"].default_value = 0.55

        cb = nt.nodes.new("CompositorNodeColorBalance")
        for inp in cb.inputs:
            if inp.type == "RGBA":
                if inp.name == "Lift":
                    inp.default_value = (0.965, 0.97, 0.98, 1.0)
                elif inp.name == "Gamma":
                    inp.default_value = (1.00, 1.00, 0.995, 1.0)
                elif inp.name == "Gain":
                    inp.default_value = (1.03, 1.02, 1.00, 1.0)

        out_node = nt.nodes.new("NodeGroupOutput")
        nt.links.new(rl.outputs["Image"], glare.inputs["Image"])
        nt.links.new(glare.outputs["Image"], cb.inputs["Image"])
        nt.links.new(cb.outputs["Image"], out_node.inputs["Image"])
        comp_nodes = [n.type for n in nt.nodes]

    return {
        "upgraded_materials": upgraded_mats,
        "light_linked_count": len(linked_objs),
        "compositor_nodes": comp_nodes,
    }


def add_sdf_cutaway_modifier(
    obj,
    cut_size: Tuple[float, float, float] = (0.90, 0.90, 2.20),
    cut_xy: Tuple[float, float] = (0.28, -0.28),
    z_keyframes: Sequence[Tuple[int, float]] = ((1, 2.35), (24, 1.10), (48, 0.25)),
    voxel_size: float = 0.014,
    band_width: int = 3,
    fillet_iterations: int = 2,
    adaptivity: float = 0.015,
    material=None,
    modifier_name: str = "SDF_Cutaway_531",
):
    """
    Adds a single-object, zero-glitch parametric Blender 5.3.1 Geometry Nodes SDF Cutaway:
      MeshToSDFGrid -> SDFGridBoolean(DIFFERENCE) -> SDFGridFillet -> GridToMesh(Threshold=0.0).
    CRITICAL 5.3.1 INVARIANT: GridToMesh Threshold MUST be 0.0 for SDF zero-isosurface!
    Keyframes CombineXYZ.inputs['Z'] directly inside the node tree (no external cutter object).
    """
    import bpy

    mod = obj.modifiers.new(name=modifier_name, type="NODES")
    ng = bpy.data.node_groups.new(f"GN_{modifier_name}_{obj.name}", "GeometryNodeTree")
    mod.node_group = ng
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")

    n_in = ng.nodes.new("NodeGroupInput")
    n_out = ng.nodes.new("NodeGroupOutput")

    n_cube = ng.nodes.new("GeometryNodeMeshCube")
    n_cube.inputs["Size"].default_value = cut_size
    n_comb = ng.nodes.new("ShaderNodeCombineXYZ")
    n_comb.inputs["X"].default_value = cut_xy[0]
    n_comb.inputs["Y"].default_value = cut_xy[1]
    n_tr = ng.nodes.new("GeometryNodeTransform")

    for frame_num, z_val in z_keyframes:
        n_comb.inputs["Z"].default_value = z_val
        n_comb.inputs["Z"].keyframe_insert("default_value", frame=frame_num)

    n_sdf_src = ng.nodes.new("GeometryNodeMeshToSDFGrid")
    n_sdf_cut = ng.nodes.new("GeometryNodeMeshToSDFGrid")
    for n_sdf in (n_sdf_src, n_sdf_cut):
        n_sdf.inputs["Voxel Size"].default_value = voxel_size
        n_sdf.inputs["Band Width"].default_value = band_width

    n_bool = ng.nodes.new("GeometryNodeSDFGridBoolean")
    n_bool.operation = "DIFFERENCE"

    n_fillet = ng.nodes.new("GeometryNodeSDFGridFillet")
    n_fillet.inputs["Iterations"].default_value = fillet_iterations

    n_to_mesh = ng.nodes.new("GeometryNodeGridToMesh")
    n_to_mesh.inputs["Threshold"].default_value = 0.0  # Mandatory for SDF!
    n_to_mesh.inputs["Adaptivity"].default_value = adaptivity

    n_set_smooth = ng.nodes.new("GeometryNodeSetShadeSmooth")
    n_set_smooth.inputs["Shade Smooth"].default_value = True

    ng.links.new(n_cube.outputs["Mesh"], n_tr.inputs["Geometry"])
    ng.links.new(n_comb.outputs["Vector"], n_tr.inputs["Translation"])
    ng.links.new(n_in.outputs["Geometry"], n_sdf_src.inputs["Mesh"])
    ng.links.new(n_tr.outputs["Geometry"], n_sdf_cut.inputs["Mesh"])
    ng.links.new(n_sdf_src.outputs["SDF Grid"], n_bool.inputs["Grid 1"])
    ng.links.new(n_sdf_cut.outputs["SDF Grid"], n_bool.inputs["Grid 2"])
    ng.links.new(n_bool.outputs[0], n_fillet.inputs["Grid"])
    ng.links.new(n_fillet.outputs[0], n_to_mesh.inputs["Grid"])

    if material is not None:
        n_set_mat = ng.nodes.new("GeometryNodeSetMaterial")
        n_set_mat.inputs["Material"].default_value = material
        ng.links.new(n_to_mesh.outputs[0], n_set_mat.inputs["Geometry"])
        ng.links.new(n_set_mat.outputs["Geometry"], n_set_smooth.inputs["Geometry"])
    else:
        ng.links.new(n_to_mesh.outputs[0], n_set_smooth.inputs["Geometry"])

    ng.links.new(n_set_smooth.outputs["Geometry"], n_out.inputs["Geometry"])
    return mod


def verify_world_bounds(obj) -> Dict[str, Tuple[float, float, float]]:
    """Returns exact world-space AABB (min, max, dims) for precision assembly checks."""
    from mathutils import Vector

    corners = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    min_v = (min(c.x for c in corners), min(c.y for c in corners), min(c.z for c in corners))
    max_v = (max(c.x for c in corners), max(c.y for c in corners), max(c.z for c in corners))
    dims = (max_v[0] - min_v[0], max_v[1] - min_v[1], max_v[2] - min_v[2])
    return {"min": min_v, "max": max_v, "dims": dims}


def verify_joint_contact(obj_a, obj_b, tolerance: float = 0.002) -> Dict[str, object]:
    """Checks whether two world-space AABBs touch/overlap cleanly or have a floating gap."""
    ba = verify_world_bounds(obj_a)
    bb = verify_world_bounds(obj_b)
    overlaps = [min(ba["max"][i], bb["max"][i]) - max(ba["min"][i], bb["min"][i]) for i in range(3)]
    min_axis_overlap = min(overlaps)
    return {
        "in_contact": min_axis_overlap >= -tolerance,
        "axis_overlaps_m": tuple(round(v, 5) for v in overlaps),
        "min_overlap_m": round(min_axis_overlap, 5),
        "status": "CONTACT_OK" if min_axis_overlap >= -tolerance else "FLOATING_GAP",
    }


def make_directional_beam(
    name: str,
    p_start: Sequence[float],
    p_end: Sequence[float],
    radius: float = 0.025,
    segments: int = 16,
    material=None,
    collection=None,
):
    """
    Builds an exact cylindrical beam/strut from p_start to p_end using bmesh + track quaternion.
    Eliminates Euler-angle cylinder rotation bugs completely.
    """
    import bpy
    import bmesh
    from mathutils import Matrix, Vector

    v0 = Vector(p_start)
    v1 = Vector(p_end)
    delta = v1 - v0
    length = delta.length
    if length < 1e-6:
        raise ValueError(f"Zero-length beam {name}")

    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=False,
        segments=segments,
        radius1=radius,
        radius2=radius,
        depth=length,
    )
    rot_q = delta.normalized().to_track_quat("Z", "Y")
    mid = (v0 + v1) * 0.5
    bmesh.ops.transform(bm, matrix=Matrix.Translation(mid) @ rot_q.to_matrix().to_4x4(), verts=bm.verts)
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new(name, mesh)
    target_col = collection or bpy.context.scene.collection
    target_col.objects.link(obj)
    if material is not None:
        obj.data.materials.append(material)
    return obj


def audit_camera_framing_range(
    scene,
    cam_obj,
    target_objs: Iterable,
    frames: Sequence[int],
    safe: Tuple[float, float, float, float] = (0.05, 0.05, 0.95, 0.95),
) -> Dict[str, object]:
    """
    Multi-frame NDC safe-area camera framing audit (inspired by EL4CTEO/blender-camera-framing).
    Checks all 8 world corners of every target object across frames without mutating camera;
    restores the original scene frame afterward.
    safe = (left, bottom, right, top) in [0, 1].
    """
    from bpy_extras.object_utils import world_to_camera_view
    from mathutils import Vector

    orig_frame = scene.frame_current
    targets = list(target_objs)
    l_min, b_min, r_max, t_max = safe
    violations: List[Dict[str, object]] = []

    try:
        for f in frames:
            scene.frame_set(f)
            for obj in targets:
                if obj.type != "MESH":
                    continue
                for c in obj.bound_box:
                    co_ndc = world_to_camera_view(scene, cam_obj, obj.matrix_world @ Vector(c))
                    if co_ndc.z < 0 or not (l_min <= co_ndc.x <= r_max and b_min <= co_ndc.y <= t_max):
                        violations.append({
                            "frame": f,
                            "object": obj.name,
                            "ndc": (round(co_ndc.x, 3), round(co_ndc.y, 3), round(co_ndc.z, 3)),
                        })
                        break
    finally:
        scene.frame_set(orig_frame)

    return {
        "pass": len(violations) == 0,
        "frames_checked": len(frames),
        "safe_box": safe,
        "violation_count": len(violations),
        "violations": violations[:20],
    }


def audit_asset_qa(objs: Iterable) -> Dict[str, object]:
    """
    Fast headless Asset QA gate: checks unapplied scale, missing materials,
    and missing/unpacked external image files.
    """
    import os
    import bpy

    unapplied_scale: List[str] = []
    missing_materials: List[str] = []
    unpacked_or_missing_images: List[str] = []

    for obj in objs:
        if obj.type != "MESH":
            continue
        sx, sy, sz = obj.scale
        if any(abs(v - 1.0) > 1e-3 for v in (sx, sy, sz)):
            unapplied_scale.append(obj.name)
        if len(obj.data.materials) == 0:
            missing_materials.append(obj.name)

    for img in bpy.data.images:
        if img.source == "FILE" and img.packed_file is None:
            abspath = bpy.path.abspath(img.filepath)
            if not abspath or not os.path.exists(abspath):
                unpacked_or_missing_images.append(img.name)

    ok = not (unapplied_scale or missing_materials or unpacked_or_missing_images)
    return {
        "pass": ok,
        "unapplied_scale": unapplied_scale,
        "missing_materials": missing_materials,
        "unpacked_or_missing_images": unpacked_or_missing_images,
    }


def audit_animation_collisions_and_smoothness(
    scene,
    target_objs: Iterable,
    frames: Sequence[int],
    *,
    penetration_eps: float = 0.005,
    ignore_pairs: Optional[Sequence[Tuple[str, str]]] = None,
    clearance_objs: Optional[Iterable] = None,
    min_clearance: float = 0.05,
    jerk_ratio_threshold: float = 6.0,
    min_motion_eps: float = 0.01,
) -> Dict[str, object]:
    """
    Deterministic multi-frame Motion & Collision Auditor (Blender 5.3+):
      1. Exact 3D mesh-to-mesh interpenetration check via AABB broad-phase + world-space BVHTree
         across all sampled frames (catching solid-into-solid clipping like concrete slabs sliding
         into tower walls during wind sway). Flush contact (gap >= -penetration_eps) is allowed.
      2. Pairwise clearance check on `clearance_objs` (e.g., Flat-3D arrows, rings, dimension bars)
         ensuring arrows never intersect or crowd each other or solid structures closer than `min_clearance`.
      3. Animation smoothness check detecting sudden unintended velocity/jerk spikes on moving meshes.
    Restores `scene.frame_current` on exit.
    """
    import bpy
    import bmesh
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree

    orig_frame = scene.frame_current
    targets = [o for o in target_objs if getattr(o, "type", None) == "MESH"]
    clearance_set = {o.name for o in (clearance_objs or []) if getattr(o, "type", None) == "MESH"}
    ignored = {tuple(sorted((a, b))) for a, b in (ignore_pairs or [])}

    collisions: List[Dict[str, object]] = []
    clearance_violations: List[Dict[str, object]] = []
    smoothness_issues: List[Dict[str, object]] = []
    pos_history: Dict[str, List[Tuple[int, Vector]]] = {o.name: [] for o in targets}

    def _world_aabb(obj) -> Tuple[Vector, Vector]:
        pts = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
        mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
        mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
        return mn, mx

    def _aabb_penetration(mn_a, mx_a, mn_b, mx_b) -> float:
        ox = min(mx_a.x, mx_b.x) - max(mn_a.x, mn_b.x)
        oy = min(mx_a.y, mx_b.y) - max(mn_a.y, mn_b.y)
        oz = min(mx_a.z, mx_b.z) - max(mn_a.z, mn_b.z)
        return min(ox, oy, oz)

    def _aabb_gap(mn_a, mx_a, mn_b, mx_b) -> float:
        dx = max(0.0, max(mn_a.x - mx_b.x, mn_b.x - mx_a.x))
        dy = max(0.0, max(mn_a.y - mx_b.y, mn_b.y - mx_a.y))
        dz = max(0.0, max(mn_a.z - mx_b.z, mn_b.z - mx_a.z))
        return (dx * dx + dy * dy + dz * dz) ** 0.5

    def _build_world_bvh(obj, depsgraph):
        eval_obj = obj.evaluated_get(depsgraph)
        mesh = eval_obj.to_mesh()
        bm = bmesh.new()
        try:
            bm.from_mesh(mesh)
            bmesh.ops.transform(bm, matrix=eval_obj.matrix_world, verts=bm.verts)
            bmesh.ops.triangulate(bm, faces=bm.faces)
            bvh = BVHTree.FromBMesh(bm)
        finally:
            bm.free()
            eval_obj.to_mesh_clear()
        return bvh

    try:
        for f in frames:
            scene.frame_set(f)
            depsgraph = bpy.context.evaluated_depsgraph_get()
            visible = [o for o in targets if not o.hide_render and not o.hide_viewport]
            aabbs = {}
            for o in visible:
                mn, mx = _world_aabb(o)
                aabbs[o.name] = (mn, mx)
                pos_history[o.name].append((f, (mn + mx) * 0.5))

            bvh_cache: Dict[str, object] = {}
            n = len(visible)
            for i in range(n):
                oa = visible[i]
                mn_a, mx_a = aabbs[oa.name]
                for j in range(i + 1, n):
                    ob = visible[j]
                    pair_key = tuple(sorted((oa.name, ob.name)))
                    if pair_key in ignored:
                        continue
                    mn_b, mx_b = aabbs[ob.name]
                    pen = _aabb_penetration(mn_a, mx_a, mn_b, mx_b)

                    if pen > penetration_eps:
                        if oa.name not in bvh_cache:
                            bvh_cache[oa.name] = _build_world_bvh(oa, depsgraph)
                        if ob.name not in bvh_cache:
                            bvh_cache[ob.name] = _build_world_bvh(ob, depsgraph)
                        overlap = bvh_cache[oa.name].overlap(bvh_cache[ob.name])
                        if overlap:
                            collisions.append({
                                "frame": f,
                                "obj_a": oa.name,
                                "obj_b": ob.name,
                                "overlap_tris": len(overlap),
                                "aabb_penetration_m": round(pen, 4),
                            })
                            continue

                    if clearance_set and (oa.name in clearance_set or ob.name in clearance_set):
                        gap = _aabb_gap(mn_a, mx_a, mn_b, mx_b)
                        if gap < min_clearance:
                            clearance_violations.append({
                                "frame": f,
                                "obj_a": oa.name,
                                "obj_b": ob.name,
                                "gap_m": round(gap, 4),
                                "required_gap_m": round(min_clearance, 4),
                            })

        for name, hist in pos_history.items():
            if len(hist) < 3:
                continue
            deltas = [(hist[k][0], (hist[k][1] - hist[k - 1][1]).length) for k in range(1, len(hist))]
            for k in range(1, len(deltas)):
                f_cur, d_cur = deltas[k]
                _, d_prev = deltas[k - 1]
                if d_prev >= min_motion_eps and d_cur > d_prev * jerk_ratio_threshold:
                    smoothness_issues.append({
                        "frame": f_cur,
                        "object": name,
                        "delta_m": round(d_cur, 4),
                        "prev_delta_m": round(d_prev, 4),
                        "reason": "sudden_velocity_spike",
                    })
    finally:
        scene.frame_set(orig_frame)

    ok = not (collisions or clearance_violations or smoothness_issues)
    return {
        "pass": ok,
        "frames_checked": len(frames),
        "collision_count": len(collisions),
        "collisions": collisions[:25],
        "clearance_violation_count": len(clearance_violations),
        "clearance_violations": clearance_violations[:25],
        "smoothness_issue_count": len(smoothness_issues),
        "smoothness_issues": smoothness_issues[:25],
    }


def enforce_vse_single_tonemap(vse_scene) -> None:
    """
    Prevent Double Tone-Mapping foggy washout on VSE edit scenes.
    When the 3D Scene already renders through AgX/Filmic, the VSE Master_Edit scene MUST use 'Standard'.
    """
    vse_scene.view_settings.view_transform = "Standard"
    vse_scene.view_settings.look = "None"
    vse_scene.view_settings.exposure = 0.0
    vse_scene.view_settings.gamma = 1.0


def apply_camera_facing_flat_arrow(
    arrow_obj,
    cam_obj,
    shaft_axis: str = "X",
    face_axis: str = "NEGATIVE_Y",
) -> object:
    """
    Attach a LOCKED_TRACK constraint to a Flat-3D extruded arrow so its pointing shaft stays
    100% locked along its true 3D force vector while its broad flat face continuously rotates
    around the shaft to face the moving camera (never turning edge-on or skewed during orbits).
    """
    for c in list(arrow_obj.constraints):
        if c.type == "LOCKED_TRACK" and c.name == "VE_FlatArrow_CamFace":
            arrow_obj.constraints.remove(c)
    con = arrow_obj.constraints.new(type="LOCKED_TRACK")
    con.name = "VE_FlatArrow_CamFace"
    con.target = cam_obj
    con.track_axis = f"TRACK_{face_axis}"
    con.lock_axis = f"LOCK_{shaft_axis}"
    return con


def setup_real_nishita_sky_backdrop(
    scene,
    *,
    sun_elevation_deg: float = 26.0,
    sun_rotation_deg: float = 40.0,
    air_density: float = 1.15,
    dust_density: float = 1.0,
    cloud_opacity: float = 0.42,
    sky_strength: float = 0.045,
    camera_only: bool = True,
) -> None:
    """
    Replace flat fog or synthetic 3-stop gradients with a real physical Blender 5.3 Nishita Sky
    blended with soft procedural wispy clouds. When `camera_only=True`, routes via Light Path
    `Is Camera Ray` so existing studio/sun lighting stays untouched while the camera sees a
    photorealistic sunlit sky with natural clouds.
    """
    import math

    world = scene.world
    if world is None:
        world = bpy.data.worlds.new("World")
        scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nodes = nt.nodes
    links = nt.links

    wout = next((n for n in nodes if n.type == "OUTPUT_WORLD"), None)
    if wout is None:
        wout = nodes.new("ShaderNodeOutputMaterial") if False else nodes.new("ShaderNodeOutputWorld")

    # Preserve existing lighting shader (first Background node not named VE_RealSky_BG)
    old_bg = next((n for n in nodes if n.type == "BACKGROUND" and n.name != "VE_RealSky_BG"), None)
    if old_bg is None:
        old_bg = nodes.new("ShaderNodeBackground")
        old_bg.inputs["Color"].default_value = (0.85, 0.90, 0.96, 1.0)
        old_bg.inputs["Strength"].default_value = 0.8

    # Remove previous VE_RealSky nodes if re-running
    for n in list(nodes):
        if n.name.startswith("VE_RealSky_"):
            nodes.remove(n)

    def _add(bl_id, name):
        n = nodes.new(bl_id)
        n.name = f"VE_RealSky_{name}"
        return n

    sky_tex = _add("ShaderNodeTexSky", "Nishita")
    sky_enums = [it.identifier for it in sky_tex.bl_rna.properties["sky_type"].enum_items]
    for _pref in ("MULTIPLE_SCATTERING", "NISHITA", "SINGLE_SCATTERING", "HOSEK_WILKIE"):
        if _pref in sky_enums:
            sky_tex.sky_type = _pref
            break
    sky_tex.sun_disc = False
    sky_tex.sun_elevation = math.radians(sun_elevation_deg)
    sky_tex.sun_rotation = math.radians(sun_rotation_deg)
    if hasattr(sky_tex, "air_density"):
        sky_tex.air_density = air_density
    if hasattr(sky_tex, "dust_density"):
        sky_tex.dust_density = dust_density
    elif hasattr(sky_tex, "aerosol_density"):
        sky_tex.aerosol_density = dust_density
    if hasattr(sky_tex, "ozone_density"):
        sky_tex.ozone_density = 1.4

    # Procedural wispy clouds projected onto upper sky hemisphere
    tc = _add("ShaderNodeTexCoord", "TexCoord")
    mapping = _add("ShaderNodeMapping", "CloudMap")
    mapping.inputs["Scale"].default_value = (1.6, 1.6, 6.5)

    noise = _add("ShaderNodeTexNoise", "CloudNoise")
    noise.inputs["Scale"].default_value = 3.2
    noise.inputs["Detail"].default_value = 6.0
    noise.inputs["Roughness"].default_value = 0.58

    ramp = _add("ShaderNodeValToRGB", "CloudRamp")
    ramp.color_ramp.elements[0].position = 0.48
    ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    ramp.color_ramp.elements[1].position = 0.78
    ramp.color_ramp.elements[1].color = (cloud_opacity, cloud_opacity, cloud_opacity, 1.0)

    # Mask clouds so they only appear above horizon (Z > 0.02)
    sep = _add("ShaderNodeSeparateXYZ", "SepZ")
    hmask = _add("ShaderNodeMapRange", "HorizonMask")
    hmask.clamp = True
    hmask.inputs["From Min"].default_value = 0.02
    hmask.inputs["From Max"].default_value = 0.22

    mult = _add("ShaderNodeMath", "CloudMask")
    mult.operation = "MULTIPLY"

    mix_col = _add("ShaderNodeMix", "SkyCloudMix")
    mix_col.data_type = "RGBA"
    mix_col.inputs["B"].default_value = (9.5, 10.0, 10.8, 1.0)  # sunlit warm-white clouds in linear space

    bg_sky = _add("ShaderNodeBackground", "BG")
    bg_sky.inputs["Strength"].default_value = sky_strength

    links.new(tc.outputs["Generated"], mapping.inputs["Vector"])
    links.new(mapping.outputs["Vector"], noise.inputs["Vector"])
    links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    links.new(tc.outputs["Generated"], sep.inputs["Vector"])
    links.new(sep.outputs["Z"], hmask.inputs["Value"])
    links.new(ramp.outputs["Color"], mult.inputs[0])
    links.new(hmask.outputs["Result"], mult.inputs[1])
    links.new(mult.outputs["Value"], mix_col.inputs["Factor"])
    links.new(sky_tex.outputs["Color"], mix_col.inputs["A"])
    links.new(mix_col.outputs["Result"], bg_sky.inputs["Color"])

    if camera_only:
        lp = _add("ShaderNodeLightPath", "LightPath")
        mix_sh = _add("ShaderNodeMixShader", "CamMix")
        links.new(lp.outputs["Is Camera Ray"], mix_sh.inputs["Fac"])
        links.new(old_bg.outputs["Background"], mix_sh.inputs[1])
        links.new(bg_sky.outputs["Background"], mix_sh.inputs[2])
        links.new(mix_sh.outputs["Shader"], wout.inputs["Surface"])
    else:
        links.new(bg_sky.outputs["Background"], wout.inputs["Surface"])
