"""Deterministic mathematical Ortho-to-3D Wireframe Skeleton & Blueprint Extractor.

Zero generative AI: uses pure OpenCV / NumPy / SciPy computer vision and descriptive
geometry (silhouette intersection, Sobel/LSD line projection, peak detection, and
color-space palette sampling) to turn a 5-panel orthographic blueprint sheet
(FRONT | RIGHT | BACK | LEFT | TOP) or a front elevation image into:
  1. skeleton_blueprint.json — exact numeric measurements, storeys, bays, masses, palette
  2. skeleton_3d.obj         — 3D wireframe + mass bounding boxes (Z-up, meters)
  3. load_skeleton_blender.py — Blender script importing locked REF_SKELETON + Image Empties
  4. skeleton_overlay.png    — annotated 2D line-detection + isometric 3D wireframe preview
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from scipy.signal import find_peaks


PANEL_NAMES = ('FRONT', 'RIGHT', 'BACK', 'LEFT', 'TOP')


def _split_panels(img_bgr: np.ndarray) -> dict[str, np.ndarray]:
    """Split a 5-panel horizontal ortho sheet into named panels, or return {'FRONT': img}."""
    h, w = img_bgr.shape[:2]
    if w / max(h, 1) >= 2.2:
        step = w / 5.0
        panels: dict[str, np.ndarray] = {}
        for idx, name in enumerate(PANEL_NAMES):
            x0 = int(round(idx * step + step * 0.03))
            x1 = int(round((idx + 1) * step - step * 0.03))
            y0 = int(round(h * 0.11))  # strip top uppercase header label bar
            panels[name] = img_bgr[y0:h, x0:x1].copy()
        return panels
    return {'FRONT': img_bgr.copy()}


def _segment_foreground(panel_bgr: np.ndarray) -> tuple[np.ndarray, tuple[int, int, int, int]]:
    """Background-aware LAB distance segmentation returning binary mask and tight bbox."""
    h, w = panel_bgr.shape[:2]
    lab = cv2.cvtColor(panel_bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
    border = np.concatenate([
        lab[0:max(4, h // 40), :, :].reshape(-1, 3),
        lab[:, 0:max(4, w // 40), :].reshape(-1, 3),
        lab[:, w - max(4, w // 40):w, :].reshape(-1, 3),
    ], axis=0)
    bg_med = np.median(border, axis=0)
    dist = np.linalg.norm(lab - bg_med[None, None, :], axis=2)
    d_norm = np.clip(dist / max(float(np.percentile(dist, 99)), 1.0) * 255.0, 0, 255).astype(np.uint8)
    otsu_t, _ = cv2.threshold(d_norm, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    thresh = max(12.0, min(float(otsu_t) * 0.55, 28.0))
    mask = (dist > thresh).astype(np.uint8) * 255

    k_close = cv2.getStructuringElement(cv2.MORPH_RECT, (max(5, w // 80), max(5, h // 80)))
    k_open = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, k_close)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, k_open)

    # Keep only significant components (> 0.5% of image area)
    num, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    clean = np.zeros_like(mask)
    min_area = h * w * 0.004
    for cid in range(1, num):
        if stats[cid, cv2.CC_STAT_AREA] >= min_area:
            clean[labels == cid] = 255
    if clean.sum() == 0:
        clean = mask

    ys, xs = np.where(clean > 0)
    if len(xs) == 0:
        return clean, (0, 0, w - 1, h - 1)
    return clean, (int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max()))


def _detect_masses_and_grid(
    panel_bgr: np.ndarray,
    mask: np.ndarray,
    bbox: tuple[int, int, int, int],
) -> dict[str, Any]:
    """Extract horizontal slab lines, vertical column/bay lines, split towers, bridges, and penthouses."""
    x0, y0, x1, y1 = bbox
    bw = max(1, x1 - x0 + 1)
    bh = max(1, y1 - y0 + 1)
    crop_bgr = panel_bgr[y0:y1 + 1, x0:x1 + 1]
    crop_mask = (mask[y0:y1 + 1, x0:x1 + 1] > 0)
    gray = cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2GRAY)

    # 1. Detect horizontal structural split (e.g. twin towers with central air gap)
    lower_mid = crop_mask[int(bh * 0.30):int(bh * 0.88), :]
    col_occ = lower_mid.mean(axis=0)
    solid_cols = col_occ > 0.35
    runs: list[tuple[int, int]] = []
    in_run = False
    r0 = 0
    for i, val in enumerate(solid_cols):
        if val and not in_run:
            r0, in_run = i, True
        elif not val and in_run:
            if i - r0 >= max(10, int(bw * 0.12)):
                runs.append((r0, i - 1))
            in_run = False
    if in_run and bw - r0 >= max(10, int(bw * 0.12)):
        runs.append((r0, bw - 1))
    if not runs:
        runs = [(0, bw - 1)]

    # 2. Horizontal slab line detection using Sobel Y inside tower columns
    gy = np.abs(cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3))
    tower_mask = np.zeros_like(crop_mask)
    for rx0, rx1 in runs:
        tower_mask[:, rx0:rx1 + 1] = crop_mask[:, rx0:rx1 + 1]
    h_prof = (gy * tower_mask).sum(axis=1) / np.maximum(tower_mask.sum(axis=1), 1.0)
    h_smooth = cv2.GaussianBlur(h_prof.reshape(-1, 1), (1, 9), 0).ravel()
    min_storey_px = max(14, int(bh / 16))
    peaks_y, _ = find_peaks(
        h_smooth,
        distance=min_storey_px,
        prominence=float(np.percentile(h_smooth, 65)) * 0.35,
    )
    # Filter peaks to main body (exclude very top penthouse tip and bottom plinth edge)
    body_peaks_y = [int(p) for p in peaks_y if int(bh * 0.08) <= p <= int(bh * 0.96)]
    if len(body_peaks_y) >= 2:
        diffs = np.diff(body_peaks_y)
        med_sh = float(np.median(diffs))
        storeys = max(1, min(14, int(round((bh * 0.85) / max(med_sh, 10.0)))))
    else:
        med_sh = bh / 5.0
        storeys = 5

    # 3. Main roof line per tower (topmost row where > 70% of tower width is solid)
    towers: list[dict[str, Any]] = []
    penthouses: list[dict[str, Any]] = []
    gx = np.abs(cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3))

    for tidx, (rx0, rx1) in enumerate(runs):
        tw = max(1, rx1 - rx0 + 1)
        sub_m = crop_mask[:, rx0:rx1 + 1]
        row_occ = sub_m.mean(axis=1)
        solid_rows = np.where(row_occ > 0.86)[0]
        roof_y = int(solid_rows[0]) if len(solid_rows) else 0
        base_y = int(solid_rows[-1]) if len(solid_rows) else bh - 1

        # Vertical column/bay rhythm inside this tower
        v_zone = gx[max(0, roof_y + int(bh * 0.05)):max(roof_y + 10, base_y - int(bh * 0.05)), rx0:rx1 + 1]
        v_prof = v_zone.mean(axis=0) if v_zone.size else np.zeros(tw, dtype=np.float32)
        v_smooth = cv2.GaussianBlur(v_prof.reshape(1, -1), (7, 1), 0).ravel()
        v_peaks, _ = find_peaks(
            v_smooth,
            distance=max(8, int(tw / 8)),
            prominence=float(np.percentile(v_smooth, 60)) * 0.30,
        )
        grid_u = [0.0] + [round(float(vp) / tw, 3) for vp in v_peaks if 0.12 < vp / tw < 0.88] + [1.0]
        bays = max(1, len(grid_u) - 1)

        towers.append({
            'id': f'tower_{tidx + 1}',
            'x0_px': int(x0 + rx0),
            'x1_px': int(x0 + rx1),
            'roof_y_px': int(y0 + roof_y),
            'base_y_px': int(y0 + base_y),
            'u_range': [round(rx0 / bw, 4), round(rx1 / bw, 4)],
            'z_range': [round(1.0 - base_y / bh, 4), round(1.0 - roof_y / bh, 4)],
            'bays': bays,
            'grid_u': grid_u,
        })

        # Detect protruding rooftop volume (penthouse) above main roof_y (ignoring thin glass railings)
        if roof_y > max(8, int(bh * 0.04)):
            top_slice = sub_m[0:max(1, roof_y - 2), :]
            ph_cols = np.where(top_slice.mean(axis=0) > 0.45)[0]
            if len(ph_cols) >= max(8, int(tw * 0.15)):
                sub_ph = top_slice[:, ph_cols.min():ph_cols.max() + 1]
                py = np.where(sub_ph.mean(axis=1) > 0.50)[0]
                px = ph_cols
                if len(py) >= 6:
                    penthouses.append({
                        'id': f'penthouse_{tidx + 1}',
                        'tower_id': f'tower_{tidx + 1}',
                        'x0_px': int(x0 + rx0 + px.min()),
                        'x1_px': int(x0 + rx0 + px.max()),
                        'y0_px': int(y0 + py.min()),
                        'y1_px': int(y0 + roof_y),
                        'u_range': [round((rx0 + px.min()) / bw, 4), round((rx0 + px.max()) / bw, 4)],
                        'z_range': [round(1.0 - roof_y / bh, 4), round(1.0 - py.min() / bh, 4)],
                    })

    # 4. Detect elevated spanning bridge / sky-pool between adjacent towers
    spans: list[dict[str, Any]] = []
    for i in range(len(runs) - 1):
        gx0 = runs[i][1] + 2
        gx1 = runs[i + 1][0] - 2
        if gx1 - gx0 < max(8, int(bw * 0.06)):
            continue
        gap_m = crop_mask[:, gx0:gx1 + 1]
        gap_occ = gap_m.mean(axis=1)
        # Find contiguous vertical bands spanning > 65% of the gap width
        band_rows = np.where(gap_occ > 0.65)[0]
        if len(band_rows) >= 6:
            # Split into contiguous segments (e.g. top sky-pool vs bottom lobby bridge)
            splits = np.where(np.diff(band_rows) > 6)[0] + 1
            for seg in np.split(band_rows, splits):
                if len(seg) < 6:
                    continue
                sy0, sy1 = int(seg[0]), int(seg[-1])
                span_hsv = cv2.cvtColor(crop_bgr[sy0:sy1 + 1, gx0:gx1 + 1], cv2.COLOR_BGR2HSV)
                # Detect cyan/aqua water hue (OpenCV H in [75..115], S > 35)
                aqua = ((span_hsv[:, :, 0] >= 75) & (span_hsv[:, :, 0] <= 115) & (span_hsv[:, :, 1] >= 35)).mean()
                spans.append({
                    'id': f'span_{len(spans) + 1}',
                    'kind': 'acrylic_pool' if aqua > 0.18 else 'bridge',
                    'aqua_ratio': round(float(aqua), 3),
                    'x0_px': int(x0 + gx0),
                    'x1_px': int(x0 + gx1),
                    'y0_px': int(y0 + sy0),
                    'y1_px': int(y0 + sy1),
                    'u_range': [round(gx0 / bw, 4), round(gx1 / bw, 4)],
                    'z_range': [round(1.0 - sy1 / bh, 4), round(1.0 - sy0 / bh, 4)],
                })

    # 5. Material & Palette Sampling (wood louvers/frames, wood plinth, concrete albedo)
    hsv = cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2HSV)
    fg_pixels_bgr = crop_bgr[crop_mask]
    fg_pixels_hsv = hsv[crop_mask]
    # Warm wood/timber pixels: H in [8..28], S in [45..200], V in [70..230]
    wood_mask = (fg_pixels_hsv[:, 0] >= 8) & (fg_pixels_hsv[:, 0] <= 28) & (fg_pixels_hsv[:, 1] >= 45) & (fg_pixels_hsv[:, 2] >= 70)
    wood_ratio = float(wood_mask.mean()) if len(fg_pixels_hsv) else 0.0
    # Low-saturation architectural concrete/stone median color
    stone_mask = (fg_pixels_hsv[:, 1] < 40) & (fg_pixels_hsv[:, 2] > 110)
    if stone_mask.sum() > 50:
        med_bgr = np.median(fg_pixels_bgr[stone_mask], axis=0)
    else:
        med_bgr = np.median(fg_pixels_bgr, axis=0) if len(fg_pixels_bgr) else np.array([210, 210, 210])
    concrete_hex = '#{:02x}{:02x}{:02x}'.format(int(med_bgr[2]), int(med_bgr[1]), int(med_bgr[0]))

    # Check bottom 10% for warm wood plinth
    bot_slice = hsv[int(bh * 0.90):bh, :]
    bot_m = crop_mask[int(bh * 0.90):bh, :]
    bot_hsv = bot_slice[bot_m]
    bot_wood = float(((bot_hsv[:, 0] >= 8) & (bot_hsv[:, 0] <= 28) & (bot_hsv[:, 1] >= 40)).mean()) if len(bot_hsv) else 0.0

    return {
        'bbox_px': [x0, y0, x1, y1],
        'aspect_w_over_h': round(bw / bh, 4),
        'storeys': storeys,
        'slab_lines_y_px': [int(y0 + p) for p in body_peaks_y],
        'slab_z_norm': [round(1.0 - p / bh, 4) for p in body_peaks_y],
        'towers': towers,
        'penthouses': penthouses,
        'spans': spans,
        'palette_hints': {
            'concrete_hex': concrete_hex,
            'wood_facade_ratio': round(wood_ratio, 3),
            'has_wood_louvers': wood_ratio > 0.07,
            'frame_material': 'wood' if wood_ratio > 0.07 else 'dark',
            'plinth_material': 'wood' if bot_wood > 0.25 else 'plinth',
        },
    }


def _box_wireframe_and_faces(
    x0: float, x1: float, y0: float, y1: float, z0: float, z1: float,
    slab_zs: list[float] | None = None,
    grid_xs: list[float] | None = None,
) -> tuple[list[tuple[float, float, float]], list[tuple[int, int]], list[tuple[int, int, int, int]]]:
    """Return vertices, wireframe edges, and quad faces for a 3D architectural box + floor/bay grid lines."""
    verts = [
        (x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
        (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1),
    ]
    edges = [
        (0, 1), (1, 2), (2, 3), (3, 0),
        (4, 5), (5, 6), (6, 7), (7, 4),
        (0, 4), (1, 5), (2, 6), (3, 7),
    ]
    faces = [
        (0, 3, 2, 1), (4, 5, 6, 7),
        (0, 1, 5, 4), (2, 3, 7, 6),
        (1, 2, 6, 5), (3, 0, 4, 7),
    ]
    for sz in (slab_zs or []):
        if z0 + 0.2 < sz < z1 - 0.2:
            b = len(verts)
            verts.extend([(x0, y0, sz), (x1, y0, sz), (x1, y1, sz), (x0, y1, sz)])
            edges.extend([(b, b + 1), (b + 1, b + 2), (b + 2, b + 3), (b + 3, b)])
    for gx in (grid_xs or []):
        if x0 + 0.15 < gx < x1 - 0.15:
            b = len(verts)
            verts.extend([(gx, y0, z0), (gx, y0, z1), (gx, y1, z0), (gx, y1, z1)])
            edges.extend([(b, b + 1), (b + 2, b + 3)])
    return verts, edges, faces


def _write_obj(obj_path: Path, masses_3d: list[dict[str, Any]], slab_zs: list[float]) -> dict[str, Any]:
    """Export 3D wireframe + bounding mass geometry to Wavefront OBJ (Z-up, meters)."""
    lines = ['# VE Mathematical Ortho-to-3D Wireframe Skeleton (Z-up, meters)\n']
    v_offset = 1
    all_verts: list[tuple[float, float, float]] = []
    all_edges: list[tuple[int, int]] = []

    for m in masses_3d:
        x0, x1, y0, y1, z0, z1 = m['aabb_m']
        m_slabs = slab_zs if m['kind'] == 'tower' else []
        m_grids = m.get('grid_x_m', []) if m['kind'] == 'tower' else []
        verts, edges, faces = _box_wireframe_and_faces(x0, x1, y0, y1, z0, z1, m_slabs, m_grids)
        lines.append(f"o {m['id']}\n")
        for vx, vy, vz in verts:
            lines.append(f"v {vx:.4f} {vy:.4f} {vz:.4f}\n")
        for a, b in edges:
            lines.append(f"l {v_offset + a} {v_offset + b}\n")
            all_edges.append((len(all_verts) + a, len(all_verts) + b))
        for f0, f1, f2, f3 in faces:
            lines.append(f"f {v_offset + f0} {v_offset + f1} {v_offset + f2} {v_offset + f3}\n")
        all_verts.extend(verts)
        v_offset += len(verts)

    obj_path.write_text(''.join(lines), encoding='utf-8')
    return {'verts': all_verts, 'edges': all_edges}


def _render_wireframe_iso(verts: list[tuple[float, float, float]], edges: list[tuple[int, int]], size: tuple[int, int]) -> np.ndarray:
    """Render a crisp 3D isometric wireframe projection on a clean architectural drafting canvas."""
    w, h = size
    canvas = np.full((h, w, 3), (242, 240, 236), dtype=np.uint8)
    if not verts:
        return canvas
    pts = np.array(verts, dtype=np.float64)
    center = (pts.min(axis=0) + pts.max(axis=0)) * 0.5
    pts = pts - center

    # Isometric 3/4 rotation (az = -32 deg, el = 22 deg)
    az, el = np.deg2rad(-32.0), np.deg2rad(22.0)
    ca, sa = np.cos(az), np.sin(az)
    ce, se = np.cos(el), np.sin(el)
    xr = pts[:, 0] * ca - pts[:, 1] * sa
    yr = pts[:, 0] * sa + pts[:, 1] * ca
    px = xr
    py = -(pts[:, 2] * ce - yr * se)

    span = max(float(px.max() - px.min()), float(py.max() - py.min()), 1e-4)
    scale = min(w, h) * 0.78 / span
    cx, cy = w * 0.5, h * 0.52
    sx = (px - (px.min() + px.max()) * 0.5) * scale + cx
    sy = (py - (py.min() + py.max()) * 0.5) * scale + cy

    for a, b in edges:
        p1 = (int(round(sx[a])), int(round(sy[a])))
        p2 = (int(round(sx[b])), int(round(sy[b])))
        cv2.line(canvas, p1, p2, (42, 68, 120), 2, cv2.LINE_AA)

    cv2.putText(canvas, '3D WIREFRAME SKELETON (OBJ)', (16, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (35, 35, 40), 2, cv2.LINE_AA)
    return canvas


def _write_blender_loader(script_path: Path, obj_path: Path, ref_path: Path) -> None:
    """Emit a ready-to-run Blender script loading locked REF_SKELETON wireframe + front Image Empty."""
    script_path.write_text(
        f'''"""Load VE Mathematical 3D Wireframe Skeleton into Blender as locked REF_SKELETON."""
import bpy
from pathlib import Path

OBJ_PATH = Path(r"{obj_path.resolve()}")
REF_PATH = Path(r"{ref_path.resolve()}")

col = bpy.data.collections.get("REF_SKELETON") or bpy.data.collections.new("REF_SKELETON")
if col.name not in bpy.context.scene.collection.children:
    bpy.context.scene.collection.children.link(col)
col.hide_render = True

bpy.ops.wm.obj_import(filepath=str(OBJ_PATH))
for obj in list(bpy.context.selected_objects):
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    col.objects.link(obj)
    obj.display_type = 'WIRE'
    obj.hide_render = True
    obj.lock_location = (True, True, True)
    obj.lock_rotation = (True, True, True)
    obj.lock_scale = (True, True, True)

if REF_PATH.exists():
    empty = bpy.data.objects.new("REF_FRONT_IMAGE", None)
    empty.empty_display_type = 'IMAGE'
    empty.data = bpy.data.images.load(str(REF_PATH))
    empty.rotation_euler = (1.5707963, 0.0, 0.0)
    empty.use_empty_image_alpha = True
    empty.color[3] = 0.35
    empty.hide_render = True
    col.objects.link(empty)

print("Loaded REF_SKELETON:", OBJ_PATH)
''',
        encoding='utf-8',
    )


def extract_skeleton(
    project_dir: str | Path,
    ref_path: str | Path,
    out_dir: str | Path | None = None,
    height_m: float = 0.0,
) -> dict[str, Any]:
    """Run mathematical 2D-to-3D wireframe skeleton extraction on a reference or 5-panel ortho sheet."""
    proj = Path(project_dir)
    ref = Path(ref_path)
    out = Path(out_dir) if out_dir else proj / 'build' / 'skeleton'
    out.mkdir(parents=True, exist_ok=True)

    img = cv2.imread(str(ref))
    if img is None:
        raise FileNotFoundError(f'Could not read reference image: {ref}')

    panels = _split_panels(img)
    front_img = panels['FRONT']
    front_mask, front_bbox = _segment_foreground(front_img)
    front_data = _detect_masses_and_grid(front_img, front_mask, front_bbox)

    # Estimate depth ratio from RIGHT/LEFT/TOP panel if present, else architectural default 0.38
    depth_ratio = 0.38
    side_data = None
    for side_key in ('RIGHT', 'LEFT'):
        if side_key in panels:
            sm, sb = _segment_foreground(panels[side_key])
            side_data = _detect_masses_and_grid(panels[side_key], sm, sb)
            depth_ratio = max(0.18, min(1.2, side_data['aspect_w_over_h']))
            break

    storeys = front_data['storeys']
    total_h = float(height_m) if height_m > 0.1 else round(storeys * 3.2 + 2.0, 2)
    total_w = round(total_h * front_data['aspect_w_over_h'], 2)
    total_d = round(total_h * depth_ratio, 2)

    slab_zs = sorted({round(z * total_h, 2) for z in front_data['slab_z_norm']})

    masses_3d: list[dict[str, Any]] = []
    # Plinth
    plinth_h = 0.55
    masses_3d.append({
        'id': 'plinth',
        'kind': 'plinth',
        'material': front_data['palette_hints']['plinth_material'],
        'aabb_m': [round(-total_w * 0.56, 2), round(total_w * 0.56, 2),
                   round(-total_d * 0.65, 2), round(total_d * 0.65, 2), -plinth_h, 0.0],
    })

    for tw in front_data['towers']:
        x0 = round((tw['u_range'][0] - 0.5) * total_w, 2)
        x1 = round((tw['u_range'][1] - 0.5) * total_w, 2)
        z0 = round(tw['z_range'][0] * total_h, 2)
        z1 = round(tw['z_range'][1] * total_h, 2)
        grid_x_m = [round(x0 + u * (x1 - x0), 2) for u in tw['grid_u']]
        masses_3d.append({
            'id': tw['id'],
            'kind': 'tower',
            'bays': tw['bays'],
            'grid_x_m': grid_x_m,
            'aabb_m': [x0, x1, round(-total_d * 0.5, 2), round(total_d * 0.5, 2), z0, z1],
        })

    for ph in front_data['penthouses']:
        x0 = round((ph['u_range'][0] - 0.5) * total_w, 2)
        x1 = round((ph['u_range'][1] - 0.5) * total_w, 2)
        z0 = round(ph['z_range'][0] * total_h, 2)
        z1 = round(ph['z_range'][1] * total_h, 2)
        masses_3d.append({
            'id': ph['id'],
            'kind': 'penthouse',
            'aabb_m': [x0, x1, round(-total_d * 0.28, 2), round(total_d * 0.28, 2), z0, z1],
        })

    for sp in front_data['spans']:
        x0 = round((sp['u_range'][0] - 0.5) * total_w, 2)
        x1 = round((sp['u_range'][1] - 0.5) * total_w, 2)
        z0 = round(sp['z_range'][0] * total_h, 2)
        z1 = round(sp['z_range'][1] * total_h, 2)
        y_half = round(total_d * (0.24 if sp['kind'] == 'acrylic_pool' else 0.35), 2)
        masses_3d.append({
            'id': sp['id'],
            'kind': sp['kind'],
            'aabb_m': [x0, x1, -y_half, y_half, z0, z1],
        })

    obj_path = out / 'skeleton_3d.obj'
    wf = _write_obj(obj_path, masses_3d, slab_zs)

    blender_script = out / 'load_skeleton_blender.py'
    _write_blender_loader(blender_script, obj_path, ref)

    # Render annotated 2D + 3D wireframe overlay
    annot = front_img.copy()
    bx0, by0, bx1, by1 = front_bbox
    cv2.rectangle(annot, (bx0, by0), (bx1, by1), (40, 190, 60), 2)
    for sy in front_data['slab_lines_y_px']:
        cv2.line(annot, (bx0, sy), (bx1, sy), (220, 180, 0), 2)
    for tw in front_data['towers']:
        cv2.rectangle(annot, (tw['x0_px'], tw['roof_y_px']), (tw['x1_px'], tw['base_y_px']), (40, 200, 80), 3)
        for u in tw['grid_u'][1:-1]:
            vx = int(round(tw['x0_px'] + u * (tw['x1_px'] - tw['x0_px'])))
            cv2.line(annot, (vx, tw['roof_y_px']), (vx, tw['base_y_px']), (0, 210, 240), 2)
    for ph in front_data['penthouses']:
        cv2.rectangle(annot, (ph['x0_px'], ph['y0_px']), (ph['x1_px'], ph['y1_px']), (220, 60, 220), 3)
    for sp in front_data['spans']:
        col = (240, 160, 20) if sp['kind'] == 'acrylic_pool' else (60, 130, 240)
        cv2.rectangle(annot, (sp['x0_px'], sp['y0_px']), (sp['x1_px'], sp['y1_px']), col, 3)

    iso = _render_wireframe_iso(wf['verts'], wf['edges'], (annot.shape[1], annot.shape[0]))
    overlay = np.hstack([annot, iso])
    overlay_path = out / 'skeleton_overlay.png'
    cv2.imwrite(str(overlay_path), overlay)

    blueprint = {
        'source_ref': str(ref),
        'panels_detected': list(panels.keys()),
        'dimensions_m': {'width': total_w, 'depth': total_d, 'height': total_h},
        'storeys': storeys,
        'slab_z_m': slab_zs,
        'palette_hints': front_data['palette_hints'],
        'masses_3d': masses_3d,
        'files': {
            'obj': str(obj_path),
            'overlay': str(overlay_path),
            'blender_loader': str(blender_script),
        },
    }
    bp_path = out / 'skeleton_blueprint.json'
    bp_path.write_text(json.dumps(blueprint, indent=2), encoding='utf-8')
    return blueprint
