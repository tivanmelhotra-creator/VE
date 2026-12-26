"""
Non-Generative Dual-Track 3D Reconstruction & Detail-Completion SDK (VE v8)
===========================================================================
100% non-generative (ZERO Hunyuan3D / TRELLIS / TripoSR / Meshy / Rodin) and
100% reference-driven (ZERO character-specific or asset-specific hardcoding).

Architecture:
  - Active 2D Image-Gen Deconstruction Specs:
      Isolated orthographic elevations, 3-4 view sub-assembly close-ups, and
      flat evenly-lit albedo plates (PBR Normal/Roughness/Height derived
      mathematically on real mesh UVs; never rely on 2D-generated UV/Normal maps).
  - Track A (Organic / Character Sculpting — 80% Base + 20% Sculpted + 3D-Native Shader):
      1. Auto 4-view turnaround extraction (0, -90, 180, +90) with watermark mask
         and profile mirror symmetry lock.
      2. Auto anatomical landmark & clay palette sensor (ear box, ear Y-anchor,
         depth+shading orbital eye sockets strictly below brow band, mouth crease).
      3. Earless CC0 base mesh + Piecewise-Z alignment + 3-stage symmetric 4-view FFD
         + Orbital-Gated Depth Anything V2 ONNX + photometric normal relief + Taubin.
      4. Complementary 20% true 3D sculpted details: concave orbital bowl + seated
         closed eyelid domes, carved mouth crease, Y-Z oriented VoxelRemesh modular
         ears with rolled C-Helix, Antihelix, concha bowl, and forward cup flare.
      5. 100% 3D-Native Procedural Clay/Skin Shader (Cycles native Ambient Occlusion
         cavity darkening + 3D spatial blush; ZERO 2D photo projection on skin/clay).
  - Track B (Hard-Surface / Architectural Modular CAD):
      Clean bmesh + Bevel modular assemblies + physical glass/water shaders
      (Transmission + Volume Absorption) + X-Ray silhouette IoU audit.
"""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Tuple
import numpy as np

try:
    import cv2
except ImportError:
    cv2 = None

try:
    from scipy.ndimage import distance_transform_edt, binary_erosion, gaussian_filter1d
except ImportError:
    distance_transform_edt = binary_erosion = gaussian_filter1d = None


# ------------------------------------------------------------------------------
# 0. ACTIVE 2D IMAGE-GEN AS A 3D DECONSTRUCTION INSTRUMENT
# ------------------------------------------------------------------------------
def build_deconstruction_specs(
    subject_name: str,
    ambiguous_junctions: Optional[List[str]] = None,
    materials: Optional[List[str]] = None,
    is_organic: bool = False,
) -> Dict[str, List[Dict[str, str]]]:
    """Return structured prompt blueprints for active 2D image_gen deconstruction.

    Always attach the primary hero reference image as visual input when invoking
    image_gen with these specs. Never ask 2D image_gen for raw UV maps or raw
    tangent-space normal maps — generate flat albedo plates and derive PBR maps
    mathematically via pbr_synth.py.
    """
    junctions = ambiguous_junctions or (
        ["ear cartilage and earlobe", "eye socket and eyelid fold"]
        if is_organic
        else ["primary structural bearing junction", "facade bay and louver rhythm"]
    )
    mats = materials or (
        ["sculpting clay skin surface"]
        if is_organic
        else ["exposed architectural concrete", "vertical warm wood louvers"]
    )

    if is_organic:
        orthos = [{
            "name": f"{subject_name}_bald_clay_4view_ortho",
            "prompt": (
                f"Clean orthographic 4-view turnaround (Front 0deg, Right Profile -90deg, "
                f"Back 180deg, Left Profile +90deg) of the bald clay head/bust of {subject_name} "
                f"matching the reference proportions, neutral matte clay, pure white background, "
                f"zero perspective distortion, aligned horizontal eye and chin levels."
            ),
        }]
    else:
        orthos = [{
            "name": f"{subject_name}_isolated_single_unit_ortho",
            "prompt": (
                f"Architectural orthographic elevation sheet isolating a single primary tower/unit "
                f"of {subject_name} from the reference image: flat zero-perspective Front elevation, "
                f"Side elevation, and Top roof plan on pure white background, crisp measurable "
                f"floor slabs, columns, window bays, and louvers."
            ),
        }]

    sub_assemblies = [
        {
            "name": f"{subject_name}_subassembly_{idx+1}",
            "target": j,
            "prompt": (
                f"Isolated 4-view studio close-up turnaround (Front, Left, Back, 3/4) of ONLY "
                f"the {j} from {subject_name} in the reference image, pure white background, "
                f"crisp sculptural/structural readability, zero background clutter."
            ),
        }
        for idx, j in enumerate(junctions)
    ]

    material_plates = [
        {
            "name": f"{subject_name}_flat_albedo_{idx+1}",
            "material": m,
            "prompt": (
                f"Seamless flat top-down orthographic 1:1 albedo texture plate of {m} "
                f"matching the exact color and micro-grain of the reference image, "
                f"perfectly even shadowless diffuse lighting, zero perspective, tileable."
            ),
        }
        for idx, m in enumerate(mats)
    ]

    return {
        "isolated_orthos": orthos,
        "sub_assembly_turnarounds": sub_assemblies,
        "flat_albedo_plates": material_plates,
    }


def srgb_to_lin(rgb: Tuple[float, float, float], gain: float = 1.0) -> Tuple[float, float, float, float]:
    out = []
    for c in rgb:
        v = min(1.0, max(0.0, float(c) * gain / 255.0))
        out.append(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4)
    return (out[0], out[1], out[2], 1.0)


# ------------------------------------------------------------------------------
# 1. TRACK A (ORGANIC): AUTO 4-VIEW EXTRACTION & LANDMARK / PALETTE SENSORS
# ------------------------------------------------------------------------------
def extract_4view_turnaround(
    rgba_image: np.ndarray,
    size: int = 768,
    target_h_frac: float = 0.80,
    mask_watermark: bool = True,
) -> Tuple[Dict[int, np.ndarray], Dict[int, np.ndarray], List[int]]:
    """Extract canonical 4-view (0, -90, 180, +90) RGB & binary masks from a sheet."""
    if cv2 is None:
        raise RuntimeError("OpenCV (cv2) is required for turnaround extraction.")
    im = rgba_image.copy()
    H_raw, W_raw = im.shape[:2]
    if mask_watermark and im.shape[2] == 4:
        im[int(H_raw * 0.90):, int(W_raw * 0.91):, 3] = 0

    if im.shape[2] == 4 and (im[:, :, 3] < 200).sum() > 0.05 * H_raw * W_raw:
        fg_mask = im[:, :, 3] > 128
    else:
        fg_mask = np.linalg.norm(255.0 - im[:, :, :3].astype(np.float32), axis=2) > 14.0
        bg_seed = np.zeros((H_raw + 2, W_raw + 2), np.uint8)
        inv_u8 = (~fg_mask).astype(np.uint8) * 255
        cv2.floodFill(inv_u8, bg_seed, (0, 0), 128)
        fg_mask = cv2.morphologyEx((inv_u8 != 128).astype(np.uint8), cv2.MORPH_OPEN, np.ones((5, 5), np.uint8)) > 0

    num_cc, labels, stats, _ = cv2.connectedComponentsWithStats(fg_mask.astype(np.uint8), connectivity=8)
    comps = sorted(
        [
            {"id": i, "x": stats[i, 0], "y": stats[i, 1], "w": stats[i, 2], "h": stats[i, 3], "cx": stats[i, 0] + stats[i, 2] / 2.0}
            for i in range(1, num_cc)
            if stats[i, 4] > 15000
        ],
        key=lambda c: c["cx"],
    )
    if len(comps) != 4:
        raise ValueError(f"Expected 4 turnaround views, detected {len(comps)}.")

    raw_views = []
    for c in comps:
        x, y, w, h = c["x"], c["y"], c["w"], c["h"]
        m_crop = labels[y:y + h, x:x + w] == c["id"]
        rgb_crop = im[y:y + h, x:x + w, :3].copy()
        scale = (target_h_frac * size) / float(h)
        nw, nh = max(1, int(round(w * scale))), max(1, int(round(h * scale)))
        rgb_rs = cv2.resize(rgb_crop, (nw, nh), interpolation=cv2.INTER_AREA)
        m_rs = cv2.resize(m_crop.astype(np.uint8) * 255, (nw, nh), interpolation=cv2.INTER_LINEAR) > 127
        canvas_rgb = np.full((size, size, 3), 245, np.uint8)
        canvas_msk = np.zeros((size, size), bool)
        ys, xs = np.where(m_rs)
        cx_m = int(round(xs.mean()))
        y0 = (size - nh) // 2
        x0 = (size // 2) - cx_m
        sx0, dx0 = max(0, -x0), max(0, x0)
        sy0, dy0 = max(0, -y0), max(0, y0)
        cw, ch = min(nw - sx0, size - dx0), min(nh - sy0, size - dy0)
        canvas_rgb[dy0:dy0 + ch, dx0:dx0 + cw] = rgb_rs[sy0:sy0 + ch, sx0:sx0 + cw]
        canvas_msk[dy0:dy0 + ch, dx0:dx0 + cw] = m_rs[sy0:sy0 + ch, sx0:sx0 + cw]
        canvas_rgb[~canvas_msk] = 245
        raw_views.append((canvas_rgb, canvas_msk))

    def _nose_side(msk: np.ndarray) -> float:
        ys, xs = np.where(msk)
        y_a = ys.min() + int(0.35 * (ys.max() - ys.min()))
        y_b = ys.min() + int(0.62 * (ys.max() - ys.min()))
        mid_xs = xs[(ys >= y_a) & (ys <= y_b)]
        return float((mid_xs.max() - xs.mean()) - (xs.mean() - mid_xs.min()))

    view_degs = [0, -90, 180, 90] if _nose_side(raw_views[1][1]) > 0 else [0, 90, 180, -90]
    views_rgb, views_msk = {}, {}
    for idx, d in enumerate(view_degs):
        rgb, msk = raw_views[idx]
        ys, xs = np.where(msk)
        if d in (0, 180):
            sh = int(round((size / 2.0) - 0.5 * (xs.min() + xs.max())))
            rgb = np.roll(rgb, sh, axis=1)
            msk = np.roll(msk, sh, axis=1)
        views_rgb[d] = rgb
        views_msk[d] = msk

    # Lock +/-90 profile mirror symmetry
    m_r, m_l = views_msk[-90], views_msk[90][:, ::-1]
    best_sh, best_iou = 0, -1.0
    for sh in range(-25, 26):
        iou = (m_r & np.roll(m_l, sh, axis=1)).sum() / max(1, (m_r | np.roll(m_l, sh, axis=1)).sum())
        if iou > best_iou:
            best_iou, best_sh = iou, sh
    if best_sh != 0:
        s1 = best_sh // 2
        s2 = best_sh - s1
        views_msk[-90] = np.roll(views_msk[-90], -s1, axis=1)
        views_rgb[-90] = np.roll(views_rgb[-90], -s1, axis=1)
        views_msk[90] = np.roll(views_msk[90], -s2, axis=1)
        views_rgb[90] = np.roll(views_rgb[90], -s2, axis=1)

    return views_rgb, views_msk, view_degs


def detect_orbital_eye_center(
    rgb0: np.ndarray,
    m0: np.ndarray,
    depth_relief_0: np.ndarray,
    z_top_r: float,
    z_nose_r: float,
    x_skull_attach: float,
) -> Tuple[float, float, float]:
    """Detect bilaterally symmetric eye socket center strictly below the brow band."""
    S = rgb0.shape[0]
    gray0 = cv2.cvtColor(rgb0, cv2.COLOR_RGB2GRAY).astype(np.float32)
    x_mid = S // 2
    z_band_hi = z_nose_r + 0.46 * (z_top_r - z_nose_r)
    z_band_lo = z_nose_r + 0.24 * (z_top_r - z_nose_r)
    y_hi = int((0.5 - z_band_hi) * S)
    y_lo = int((0.5 - z_band_lo) * S)

    d_socket = cv2.GaussianBlur(-depth_relief_0, (0, 0), 10.0)
    dark_socket = cv2.GaussianBlur((255.0 - gray0) / 255.0, (0, 0), 10.0)
    denom = max(1e-4, float(np.percentile(d_socket[m0], 98)))
    eye_score = (d_socket / denom) * 0.65 + dark_socket * 0.35
    eye_sym = 0.5 * (eye_score + eye_score[:, ::-1])

    x_e0 = x_mid + int(0.032 * S)
    x_e1 = x_mid + int(x_skull_attach * 0.68 * S)
    roi = np.zeros_like(eye_sym)
    roi[y_hi:y_lo, x_e0:x_e1] = eye_sym[y_hi:y_lo, x_e0:x_e1]
    ye_pk, xe_pk = np.unravel_index(np.argmax(roi), roi.shape)

    eye_x = (xe_pk - x_mid) / float(S)
    eye_z = 0.5 - ye_pk / float(S)
    eye_r = max(0.024, min(0.042, eye_x * 0.56))
    return float(eye_x), float(eye_z), float(eye_r)


def taubin_smooth(
    P: np.ndarray,
    ei: np.ndarray,
    ej: np.ndarray,
    dg: np.ndarray,
    lam: float = 0.40,
    mu: float = -0.42,
    iters: int = 2,
) -> np.ndarray:
    """Volume-preserving Taubin Laplacian smoothing."""
    Q = P.copy()
    for _ in range(iters):
        for w_step in (lam, mu):
            acc = np.zeros_like(Q)
            np.add.at(acc, ei, Q[ej])
            np.add.at(acc, ej, Q[ei])
            Q = Q + w_step * (acc / dg - Q)
    return Q


# ------------------------------------------------------------------------------
# 2. BLENDER 3D SCULPTED MODULAR PARTS & 100% 3D-NATIVE SHADERS
# ------------------------------------------------------------------------------
def build_modular_sculpted_ears_yz(
    x_surf_ear: float,
    x_ear_outer: float,
    y_ref_ear: float,
    z_ref_ear: float,
    ear_h_world: float,
    voxel_size: float = 0.0022,
):
    """Build true 3D sculpted ears (Helix + Antihelix + Concha + Tragus -> VoxelRemesh)
    oriented in the Y-Z plane with forward outward cup flare so ALL 4 views read cleanly.
    """
    import bpy, bmesh
    from mathutils import Vector

    scene = bpy.context.scene
    eh = ear_h_world
    ed = eh * 0.78
    et = eh * 0.26
    target_x_span = max(0.035, x_ear_outer - x_surf_ear + 0.012)
    flare_rad = math.asin(float(np.clip(target_x_span / max(ed * 0.92, 1e-4), 0.35, 0.82)))
    cf, sf = math.cos(flare_rad), math.sin(flare_rad)

    ear_objs = []
    for sign, tag in [(+1.0, "R"), (-1.0, "L")]:
        bm_e = bmesh.new()
        bmesh.ops.create_uvsphere(bm_e, u_segments=32, v_segments=20, radius=1.0)
        for v in bm_e.verts:
            lu, lv, lw = v.co.x, v.co.y, v.co.z
            u_scale = 0.82 + 0.22 * float(np.clip((lw + 1.0) * 0.5, 0.0, 1.0))
            r_concha = math.sqrt(((lu + 0.06) * 1.15) ** 2 + ((lw + 0.05) * 1.05) ** 2)
            bowl = -0.68 * math.exp(-((r_concha / 0.48) ** 2)) * float(np.clip((lv + 0.20) / 0.70, 0.0, 1.0)) if lv > -0.20 else 0.0
            cup_curve = -0.22 * (lu ** 2 + lw ** 2)
            v.co = Vector((lu * u_scale * ed * 0.48, (lv * 0.50 + bowl + cup_curve) * et * 0.75, lw * eh * 0.48))

        # Rolled outer C-Helix rim
        for k in range(26):
            ang = math.radians(-110 + 245 * (k / 25.0))
            hu = (0.04 + 0.43 * math.cos(ang)) * ed
            hw = 0.44 * math.sin(ang) * eh
            hv = (0.14 - 0.14 * (hu / max(ed, 1e-4))) * et
            r_t = (0.135 - 0.025 * (k / 25.0)) * eh
            res_s = bmesh.ops.create_icosphere(bm_e, subdivisions=2, radius=r_t)
            for v in res_s["verts"]:
                v.co = Vector((v.co.x * 0.90, v.co.y * 0.80, v.co.z * 1.0)) + Vector((hu, hv, hw))

        # Inner Antihelix C-ridge
        for k in range(14):
            ang = math.radians(-75 + 170 * (k / 13.0))
            au = (-0.02 + 0.24 * math.cos(ang)) * ed
            aw = 0.24 * math.sin(ang) * eh
            av = 0.12 * et
            res_a = bmesh.ops.create_icosphere(bm_e, subdivisions=2, radius=0.085 * eh)
            for v in res_a["verts"]:
                v.co = Vector((v.co.x * 0.85, v.co.y * 0.75, v.co.z * 1.0)) + Vector((au, av, aw))

        # Tragus
        res_tr = bmesh.ops.create_icosphere(bm_e, subdivisions=2, radius=0.08 * eh)
        for v in res_tr["verts"]:
            v.co = Vector((v.co.x * 0.75, v.co.y * 0.80, v.co.z * 1.05)) + Vector((-0.26 * ed, 0.16 * et, -0.06 * eh))

        for v in bm_e.verts:
            lu, lv, lw = v.co.x, v.co.y, v.co.z
            lu_p = lu + 0.44 * ed
            wx = sign * (x_surf_ear - 0.012 + lu_p * sf + lv * cf)
            wy = (y_ref_ear - 0.40 * ed * cf) + (lu_p * cf - lv * sf)
            wz = z_ref_ear + 0.005 + lw
            v.co = Vector((wx, wy, wz))

        me = bpy.data.meshes.new(f"Mod_Ear_{tag}_Mesh")
        bm_e.to_mesh(me)
        bm_e.free()
        eo = bpy.data.objects.new(f"Mod_Ear_{tag}", me)
        scene.collection.objects.link(eo)
        rm = eo.modifiers.new("VoxelRemesh", "REMESH")
        rm.mode = "VOXEL"
        rm.voxel_size = voxel_size
        rm.use_smooth_shade = True
        sm = eo.modifiers.new("Smooth", "SMOOTH")
        sm.factor = 0.45
        sm.iterations = 4
        bpy.context.view_layer.objects.active = eo
        bpy.ops.object.modifier_apply(modifier="VoxelRemesh")
        bpy.ops.object.modifier_apply(modifier="Smooth")
        for p in eo.data.polygons:
            p.use_smooth = True
        ear_objs.append(eo)

    return ear_objs


def make_3d_native_clay_shader(
    name: str,
    base_rgb: Tuple[float, float, float],
    blush_rgb: Tuple[float, float, float],
    cavity_rgb: Tuple[float, float, float],
    nose_tip_xyz: Optional[Tuple[float, float, float]] = None,
    is_ear: bool = False,
):
    """100% 3D-Native Procedural Clay/Skin Shader (ZERO 2D photo projection!)."""
    import bpy

    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.36
    if "Specular" in bsdf.inputs:
        bsdf.inputs["Specular"].default_value = 0.44
    elif "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.44
    if hasattr(bsdf, "subsurface_method"):
        bsdf.subsurface_method = "BURLEY"
    if "Subsurface" in bsdf.inputs:
        bsdf.inputs["Subsurface"].default_value = 0.035
    elif "Subsurface Weight" in bsdf.inputs:
        bsdf.inputs["Subsurface Weight"].default_value = 0.035

    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 16
    ao.inputs["Distance"].default_value = 0.055 if not is_ear else 0.036
    ao_ramp = nt.nodes.new("ShaderNodeValToRGB")
    ao_ramp.color_ramp.elements[0].position = 0.34
    ao_ramp.color_ramp.elements[0].color = srgb_to_lin(cavity_rgb, gain=1.02)
    ao_ramp.color_ramp.elements[1].position = 0.90
    ao_ramp.color_ramp.elements[1].color = srgb_to_lin(base_rgb, gain=1.08)
    nt.links.new(ao.outputs["AO"], ao_ramp.inputs["Fac"])

    col_out = ao_ramp.outputs["Color"]
    if not is_ear and nose_tip_xyz is not None:
        tex_coord = nt.nodes.new("ShaderNodeTexCoord")
        vec_dist = nt.nodes.new("ShaderNodeVectorMath")
        vec_dist.operation = "DISTANCE"
        vec_dist.inputs[1].default_value = nose_tip_xyz
        nt.links.new(tex_coord.outputs["Object"], vec_dist.inputs[0])

        blush_ramp = nt.nodes.new("ShaderNodeMapRange")
        blush_ramp.inputs["From Min"].default_value = 0.015
        blush_ramp.inputs["From Max"].default_value = 0.090
        blush_ramp.inputs["To Min"].default_value = 0.78
        blush_ramp.inputs["To Max"].default_value = 0.0
        blush_ramp.clamp = True
        nt.links.new(vec_dist.outputs["Value"], blush_ramp.inputs["Value"])

        mix_blush = nt.nodes.new("ShaderNodeMixRGB")
        mix_blush.blend_type = "MIX"
        mix_blush.inputs["Color2"].default_value = srgb_to_lin(blush_rgb, gain=1.08)
        nt.links.new(blush_ramp.outputs["Result"], mix_blush.inputs["Fac"])
        nt.links.new(ao_ramp.outputs["Color"], mix_blush.inputs["Color1"])
        col_out = mix_blush.outputs["Color"]

    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 22.0
    noise.inputs["Detail"].default_value = 2.0
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.008
    bump.inputs["Distance"].default_value = 0.001
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    nt.links.new(col_out, bsdf.inputs["Base Color"])
    if "Subsurface Color" in bsdf.inputs:
        nt.links.new(col_out, bsdf.inputs["Subsurface Color"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def make_physical_pool_water_shader(
    name: str = "Mat_PhysicalPoolWater",
    absorption_rgb: Tuple[float, float, float] = (0.14, 0.68, 0.74),
    density: float = 0.85,
):
    """Track B Hard-Surface/Arch helper: Physical acrylic/pool water with Volume Absorption."""
    import bpy

    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.88, 0.98, 1.0, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.03
    bsdf.inputs["IOR"].default_value = 1.333
    if "Transmission" in bsdf.inputs:
        bsdf.inputs["Transmission"].default_value = 0.96
    elif "Transmission Weight" in bsdf.inputs:
        bsdf.inputs["Transmission Weight"].default_value = 0.96

    vol = nt.nodes.new("ShaderNodeVolumeAbsorption")
    vol.inputs["Color"].default_value = (*absorption_rgb, 1.0)
    vol.inputs["Density"].default_value = density

    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    nt.links.new(vol.outputs["Volume"], out.inputs["Volume"])
    return mat


def audit_silhouette_iou(mask_render: np.ndarray, mask_ref: np.ndarray) -> Tuple[float, np.ndarray]:
    """Return IoU percentage and an X-Ray diff RGB image (Yellow=Match, Green=Missing, Red=Extra)."""
    m_ren = mask_render.astype(bool)
    m_ref = mask_ref.astype(bool)
    iou = 100.0 * float((m_ren & m_ref).sum()) / max(1.0, float((m_ren | m_ref).sum()))
    diff = np.full((m_ren.shape[0], m_ren.shape[1], 3), 24, np.uint8)
    diff[m_ren & m_ref] = (245, 225, 65)
    diff[m_ref & ~m_ren] = (45, 215, 95)
    diff[m_ren & ~m_ref] = (235, 65, 65)
    return iou, diff
