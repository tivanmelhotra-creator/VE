"""Nano Banana 3 mutually-exclusive RGBA layer extraction (.zip or directory of PNGs).

Supports both single-view RGBA layers and 2x2 four-view orthographic layer sheets
(*_4views.png -> FRONT, BACK, SIDE, TOP), extracting per-layer sub-components,
interior openings/windows (via RETR_CCOMP contour hierarchy), simplified silhouette
polygons (for chamfered footings/cavities), a per-layer 3D wireframe OBJ, and a
visual audit overlay sheet.
"""
from __future__ import annotations

import zipfile
from pathlib import Path

import cv2
import numpy as np


def _decode_rgba(raw: bytes) -> np.ndarray | None:
    arr = np.frombuffer(raw, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_UNCHANGED)
    if img is None:
        return None
    if img.ndim == 2:
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGRA)
    elif img.shape[2] == 3:
        alpha = np.full(img.shape[:2] + (1,), 255, dtype=np.uint8)
        img = np.concatenate([img, alpha], axis=2)
    return img


def load_rgba_layers(source: str | Path) -> list[tuple[str, np.ndarray]]:
    """Load all PNG layers from a .zip archive or folder as (stem, BGRA uint8)."""
    src = Path(source)
    if not src.exists():
        raise FileNotFoundError(f'layers source not found: {src}')
    layers: list[tuple[str, np.ndarray]] = []
    if src.is_file() and src.suffix.lower() == '.zip':
        with zipfile.ZipFile(src, 'r') as zf:
            names = sorted(n for n in zf.namelist()
                           if n.lower().endswith('.png') and not Path(n).name.startswith('._'))
            # Prefer layers/ subfolder if archive is a full lookdev pack
            sub = [n for n in names if '/layers/' in f'/{n.lower()}']
            if sub:
                names = sub
            for name in names:
                img = _decode_rgba(zf.read(name))
                if img is not None:
                    layers.append((Path(name).stem, img))
    elif src.is_dir():
        for p in sorted(src.glob('*.png')):
            if p.name.startswith('._'):
                continue
            img = _decode_rgba(p.read_bytes())
            if img is not None:
                layers.append((p.stem, img))
    else:
        raise ValueError(f'layers source must be a .zip file or directory of PNGs: {src}')
    if not layers:
        raise ValueError(f'no PNG layers found in {src}')
    return layers


def _is_background_layer(name: str, bgra: np.ndarray, alpha_thresh: int = 24) -> bool:
    low = name.lower()
    if any(tok in low for tok in ('background', 'backdrop', '_bg')) or low == 'bg':
        return True
    alpha = bgra[:, :, 3]
    if (alpha > alpha_thresh).mean() > 0.96:
        std = float(bgra[:, :, :3].std())
        if std < 18.0:
            return True
    return False


def composite_layers(layers: list[tuple[str, np.ndarray]], bg_bgr=(242, 242, 240)) -> np.ndarray:
    """Alpha-composite foreground RGBA layers onto a clean orthographic studio backdrop (BGR)."""
    h, w = layers[0][1].shape[:2]
    canvas = np.empty((h, w, 3), dtype=np.float32)
    canvas[:, :, 0], canvas[:, :, 1], canvas[:, :, 2] = bg_bgr
    for name, bgra in layers:
        if _is_background_layer(name, bgra):
            continue
        if bgra.shape[:2] != (h, w):
            bgra = cv2.resize(bgra, (w, h), interpolation=cv2.INTER_AREA)
        a = (bgra[:, :, 3:4].astype(np.float32)) / 255.0
        rgb = bgra[:, :, :3].astype(np.float32)
        canvas = rgb * a + canvas * (1.0 - a)
    return np.clip(canvas, 0, 255).astype(np.uint8)


def _is_four_view_sheet(name: str, mask: np.ndarray) -> bool:
    """Detect whether an RGBA layer is a 2x2 four-view ortho sheet (FRONT, BACK, SIDE, TOP)."""
    low = name.lower()
    if '4view' in low or 'four_view' in low or '2x2' in low:
        return True
    h, w = mask.shape
    mh, mw = h // 2, w // 2
    if mh < 64 or mw < 64:
        return False
    # Check if all 4 quadrants have foreground AND center cross strip is mostly empty
    quads = [
        mask[:mh, :mw].sum(),
        mask[:mh, mw:].sum(),
        mask[mh:, :mw].sum(),
        mask[mh:, mw:].sum(),
    ]
    if min(quads) < 64:
        return False
    band_h = max(2, h // 80)
    band_w = max(2, w // 80)
    h_strip = mask[mh - band_h:mh + band_h, :].mean()
    v_strip = mask[:, mw - band_w:mw + band_w].mean()
    return h_strip < 0.02 and v_strip < 0.02


def _analyse_view_mask(
    mask_u8: np.ndarray,
    min_component_area: int = 36,
    min_opening_area: int = 24,
) -> dict:
    """Extract tight bbox, connected sub-components, interior openings/windows, and silhouette polygon."""
    h, w = mask_u8.shape
    ys, xs = np.where(mask_u8 > 0)
    if len(xs) == 0:
        return {
            'bbox_px': [0, 0, 0, 0],
            'bbox_norm': [0.0, 0.0, 0.0, 0.0],
            'pixel_count': 0,
            'component_count': 0,
            'components': [],
            'opening_count': 0,
            'openings': [],
            'profile_poly_norm': [],
            'non_rectangular_profile': False,
        }
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    bw = max(x1 - x0, 1)
    bh = max(y1 - y0, 1)

    # 1. Connected sub-components (e.g., 10 individual arrow rows, 5 floor slabs, etc.)
    num, _, stats, _ = cv2.connectedComponentsWithStats(mask_u8, connectivity=8)
    comps = []
    for c in range(1, num):
        area = int(stats[c, cv2.CC_STAT_AREA])
        if area < min_component_area:
            continue
        cx0 = int(stats[c, cv2.CC_STAT_LEFT])
        cy0 = int(stats[c, cv2.CC_STAT_TOP])
        cx1 = cx0 + int(stats[c, cv2.CC_STAT_WIDTH])
        cy1 = cy0 + int(stats[c, cv2.CC_STAT_HEIGHT])
        comps.append({
            'bbox_px': [cx0, cy0, cx1, cy1],
            'bbox_rel': [
                round((cx0 - x0) / bw, 4), round((cy0 - y0) / bh, 4),
                round((cx1 - x0) / bw, 4), round((cy1 - y0) / bh, 4),
            ],
            'area_px': area,
        })
    comps.sort(key=lambda d: (d['bbox_px'][1], d['bbox_px'][0]))

    # 2. Contours with hierarchy: outer silhouette polygon + interior openings (windows/bays)
    contours, hierarchy = cv2.findContours(mask_u8, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    openings = []
    outer_poly_norm = []
    non_rect = False
    if hierarchy is not None and len(contours) > 0:
        hier = hierarchy[0]
        largest_outer_idx = -1
        largest_outer_area = 0.0
        for idx, cnt in enumerate(contours):
            parent = int(hier[idx][3])
            area = float(cv2.contourArea(cnt))
            if parent == -1:
                if area > largest_outer_area:
                    largest_outer_area = area
                    largest_outer_idx = idx
            else:
                if area >= min_opening_area:
                    ox, oy, ow, oh = cv2.boundingRect(cnt)
                    openings.append({
                        'bbox_px': [int(ox), int(oy), int(ox + ow), int(oy + oh)],
                        'bbox_rel': [
                            round((ox - x0) / bw, 4), round((oy - y0) / bh, 4),
                            round((ox + ow - x0) / bw, 4), round((oy + oh - y0) / bh, 4),
                        ],
                        'area_px': int(round(area)),
                    })
        if largest_outer_idx >= 0:
            cnt = contours[largest_outer_idx]
            peri = cv2.arcLength(cnt, True)
            approx = cv2.approxPolyDP(cnt, 0.012 * peri, True)
            outer_poly_norm = [
                [round((float(pt[0][0]) - x0) / bw, 4), round((float(pt[0][1]) - y0) / bh, 4)]
                for pt in approx
            ]
            fill_ratio = largest_outer_area / float(bw * bh)
            non_rect = len(outer_poly_norm) > 4 and fill_ratio < 0.93

    openings.sort(key=lambda d: (d['bbox_px'][1], d['bbox_px'][0]))

    # Cluster opening X-centers and Y-centers to infer horizontal bay/window columns & floor rows
    def _cluster_1d(vals: list[float], tol: float = 0.06) -> list[float]:
        if not vals:
            return []
        s = sorted(vals)
        gs = [[s[0]]]
        for v in s[1:]:
            if v - gs[-1][-1] <= tol:
                gs[-1].append(v)
            else:
                gs.append([v])
        return [round(sum(g) / len(g), 3) for g in gs]

    op_x = _cluster_1d([(o['bbox_rel'][0] + o['bbox_rel'][2]) * 0.5 for o in openings], tol=0.055)
    op_y = _cluster_1d([(o['bbox_rel'][1] + o['bbox_rel'][3]) * 0.5 for o in openings], tol=0.08)

    return {
        'bbox_px': [x0, y0, x1, y1],
        'bbox_norm': [round(x0 / w, 4), round(y0 / h, 4), round(x1 / w, 4), round(y1 / h, 4)],
        'pixel_count': int((mask_u8 > 0).sum()),
        'component_count': len(comps),
        'components': comps[:64],
        'opening_count': len(openings),
        'openings': openings[:64],
        'opening_cols_rel': op_x,
        'opening_rows_rel': op_y,
        'profile_poly_norm': outer_poly_norm[:32],
        'non_rectangular_profile': non_rect,
    }


def extract_layer_masks(
    source: str | Path,
    alpha_thresh: int = 24,
    min_component_area: int = 36,
    front_axis: dict | None = None,
    img_scale: int = 1,
) -> dict:
    """Extract per-layer tight masks, 4-view sub-components, openings/windows, profiles & exclusivity."""
    raw_layers = load_rgba_layers(source)
    h, w = raw_layers[0][1].shape[:2]
    overlap_count = np.zeros((h, w), dtype=np.uint16)
    entries = []

    for name, bgra in raw_layers:
        if bgra.shape[:2] != (h, w):
            bgra = cv2.resize(bgra, (w, h), interpolation=cv2.INTER_AREA)
        if _is_background_layer(name, bgra, alpha_thresh):
            continue
        mask = bgra[:, :, 3] > alpha_thresh
        px_count = int(mask.sum())
        if px_count < min_component_area:
            continue
        overlap_count += mask.astype(np.uint16)
        ys, xs = np.where(mask)
        x0, x1 = int(xs.min()), int(xs.max()) + 1
        y0, y1 = int(ys.min()), int(ys.max()) + 1
        bgr_med = np.median(bgra[mask, :3], axis=0)
        dom_hex = f'#{int(bgr_med[2]):02x}{int(bgr_med[1]):02x}{int(bgr_med[0]):02x}'

        is_4v = _is_four_view_sheet(name, mask)
        views_out = {}
        if is_4v:
            mh, mw = h // 2, w // 2
            quads = {
                'FRONT': mask[:mh, :mw].astype(np.uint8),
                'BACK':  mask[:mh, mw:].astype(np.uint8),
                'SIDE':  mask[mh:, :mw].astype(np.uint8),
                'TOP':   mask[mh:, mw:].astype(np.uint8),
            }
            for vname, qmask in quads.items():
                views_out[vname] = _analyse_view_mask(qmask, min_component_area=min_component_area)
            primary = views_out['FRONT']
            comps = primary['components']
        else:
            primary = _analyse_view_mask(mask.astype(np.uint8), min_component_area=min_component_area)
            views_out['FRONT'] = primary
            comps = primary['components']

        entry = {
            'name': name,
            'is_four_view': is_4v,
            'bbox_px': [x0, y0, x1, y1],
            'bbox_norm': [round(x0 / w, 4), round(y0 / h, 4), round(x1 / w, 4), round(y1 / h, 4)],
            'pixel_count': px_count,
            'coverage': round(px_count / float(h * w), 4),
            'dominant_hex': dom_hex,
            'component_count': len(comps),
            'components': comps[:64],
            'opening_count_front': views_out['FRONT']['opening_count'],
            'opening_count_back': views_out.get('BACK', {}).get('opening_count', 0),
            'non_rectangular_profile': views_out['FRONT']['non_rectangular_profile'],
            'views': views_out,
        }
        if front_axis is not None:
            _ax = (lambda k, d: float(front_axis.get(k, d)) if isinstance(front_axis, dict) else float(getattr(front_axis, k, d)))
            s = _ax('scale', 1.0)
            u0 = _ax('u0', w / 2.0)
            v0 = _ax('v0', h)
            k = float(img_scale)
            fb = views_out['FRONT']['bbox_px']
            mx0 = round((fb[0] * k - u0) * s, 2)
            mx1 = round((fb[2] * k - u0) * s, 2)
            mz0 = round((v0 - fb[3] * k) * s, 2)
            mz1 = round((v0 - fb[1] * k) * s, 2)
            entry['xz_m'] = [min(mx0, mx1), max(mx0, mx1), min(mz0, mz1), max(mz0, mz1)]
        entries.append(entry)

    fg_total = int((overlap_count > 0).sum())
    exclusive_px = int((overlap_count == 1).sum())
    exclusivity = round(exclusive_px / max(fg_total, 1), 4)
    return {
        'source': str(source),
        'canvas_px': [w, h],
        'layer_count': len(entries),
        'exclusivity_score': exclusivity,
        'layers': entries,
    }


def write_layers_wireframe_obj(layer_info: dict, out_obj: str | Path, width_m: float = 26.0, depth_m: float = 14.0, height_m: float = 15.0) -> Path:
    """Export per-layer 3D wireframe OBJ grouping each layer's sub-components and openings."""
    out = Path(out_obj)
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = ['# VE Skeleton v2 Per-Layer 3D Wireframe (from RGBA layers/*_4views.png)\n']
    v_offset = 1

    def _emit_box(x0, x1, y0, y1, z0, z1):
        nonlocal v_offset
        verts = [
            (x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
            (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1),
        ]
        for vx, vy, vz in verts:
            lines.append(f'v {vx:.3f} {vy:.3f} {vz:.3f}\n')
        o = v_offset
        faces = [
            (o, o + 3, o + 2, o + 1), (o + 4, o + 5, o + 6, o + 7),
            (o, o + 1, o + 5, o + 4), (o + 2, o + 3, o + 7, o + 6),
            (o, o + 4, o + 7, o + 3), (o + 1, o + 2, o + 6, o + 5),
        ]
        for f in faces:
            lines.append(f'f {f[0]} {f[1]} {f[2]} {f[3]}\n')
        v_offset += 8

    for layer in layer_info.get('layers', []):
        lname = layer['name']
        lines.append(f'\no {lname}\n')
        fv = layer.get('views', {}).get('FRONT', {})
        tv = layer.get('views', {}).get('TOP', {})
        xz = layer.get('xz_m')
        if xz:
            lx0, lx1, lz0, lz1 = xz
        else:
            fn = fv.get('bbox_norm', [0.1, 0.1, 0.9, 0.9])
            lx0, lx1 = (fn[0] - 0.5) * width_m, (fn[2] - 0.5) * width_m
            lz0, lz1 = (1.0 - fn[3]) * height_m, (1.0 - fn[1]) * height_m
        tn = tv.get('bbox_norm', [0.1, 0.1, 0.9, 0.9]) if tv else [0.1, 0.1, 0.9, 0.9]
        ly0, ly1 = (tn[1] - 0.5) * depth_m, (tn[3] - 0.5) * depth_m
        if abs(ly1 - ly0) < 0.2:
            ly0, ly1 = -depth_m * 0.5, depth_m * 0.5

        lw = max(lx1 - lx0, 0.1)
        lh = max(lz1 - lz0, 0.1)
        comps = fv.get('components', [])
        if comps:
            for c in comps:
                r = c['bbox_rel']
                cx0 = lx0 + r[0] * lw
                cx1 = lx0 + r[2] * lw
                cz0 = lz0 + (1.0 - r[3]) * lh
                cz1 = lz0 + (1.0 - r[1]) * lh
                _emit_box(cx0, cx1, ly0, ly1, cz0, cz1)
        else:
            _emit_box(lx0, lx1, ly0, ly1, lz0, lz1)

        # Also emit detected back/front openings as tagged sub-objects for visual inspection
        for side_key, y_pos in (('FRONT', ly0 - 0.05), ('BACK', ly1 + 0.05)):
            ops = layer.get('views', {}).get(side_key, {}).get('openings', [])
            if ops:
                lines.append(f'g {lname}_{side_key}_openings\n')
                for op in ops:
                    r = op['bbox_rel']
                    ox0 = lx0 + r[0] * lw
                    ox1 = lx0 + r[2] * lw
                    oz0 = lz0 + (1.0 - r[3]) * lh
                    oz1 = lz0 + (1.0 - r[1]) * lh
                    _emit_box(ox0, ox1, y_pos - 0.04, y_pos + 0.04, oz0, oz1)

    out.write_text(''.join(lines), encoding='utf-8')
    return out


def render_layers_overlay(source: str | Path, layer_info: dict, out_png: str | Path) -> Path:
    """Render a visual diagnostic overlay sheet showing per-layer components, openings & profiles."""
    raw = dict(load_rgba_layers(source))
    out = Path(out_png)
    out.parent.mkdir(parents=True, exist_ok=True)
    layers = layer_info.get('layers', [])
    if not layers:
        return out

    tile_w, tile_h = 460, 260
    hdr_h = 34
    cols = 2  # FRONT + BACK (or TOP if single-view)
    rows = len(layers)
    sheet = np.full((rows * (tile_h + hdr_h) + 36, cols * tile_w, 3), 245, dtype=np.uint8)

    for row_idx, entry in enumerate(layers):
        name = entry['name']
        bgra = raw.get(name)
        if bgra is None:
            continue
        h, w = bgra.shape[:2]
        mh, mw = h // 2, w // 2
        is_4v = entry.get('is_four_view', False)
        panels_cfg = [
            ('FRONT', bgra[:mh, :mw] if is_4v else bgra),
            ('BACK',  bgra[:mh, mw:] if is_4v else bgra),
        ]
        y_base = row_idx * (tile_h + hdr_h)
        cv2.rectangle(sheet, (0, y_base), (cols * tile_w, y_base + hdr_h), (32, 34, 40), -1)
        summary = (
            f"{name}  |  FRONT comps:{entry['component_count']}  "
            f"FRONT openings:{entry['opening_count_front']}  "
            f"BACK openings:{entry['opening_count_back']}  "
            f"non-rect:{'YES' if entry['non_rectangular_profile'] else 'no'}"
        )
        cv2.putText(sheet, summary, (12, y_base + 23), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (245, 220, 130), 1, cv2.LINE_AA)

        for col_idx, (vname, crop) in enumerate(panels_cfg):
            ch, cw = crop.shape[:2]
            a = crop[:, :, 3:4].astype(np.float32) / 255.0
            rgb = crop[:, :, :3].astype(np.float32)
            bg = np.full_like(rgb, 240.0)
            vis = np.clip(rgb * a + bg * (1.0 - a), 0, 255).astype(np.uint8)

            vdata = entry.get('views', {}).get(vname, {})
            # Draw sub-components in green
            for c in vdata.get('components', []):
                bx0, by0, bx1, by1 = c['bbox_px']
                cv2.rectangle(vis, (bx0, by0), (bx1, by1), (40, 175, 70), 2)
            # Draw interior openings/windows in crisp blue
            for op in vdata.get('openings', []):
                ox0, oy0, ox1, oy1 = op['bbox_px']
                cv2.rectangle(vis, (ox0, oy0), (ox1, oy1), (220, 95, 25), 2)
            # Draw simplified outer silhouette polygon in orange-red
            fb = vdata.get('bbox_px', [0, 0, 0, 0])
            poly = vdata.get('profile_poly_norm', [])
            if len(poly) >= 3 and fb[2] > fb[0] and fb[3] > fb[1]:
                pts = np.array([
                    [int(fb[0] + px * (fb[2] - fb[0])), int(fb[1] + py * (fb[3] - fb[1]))]
                    for px, py in poly
                ], dtype=np.int32)
                cv2.polylines(vis, [pts], True, (20, 95, 240), 2)

            resized = cv2.resize(vis, (tile_w, tile_h), interpolation=cv2.INTER_AREA)
            cv2.putText(resized, vname, (10, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (40, 40, 45), 2, cv2.LINE_AA)
            x_base = col_idx * tile_w
            sheet[y_base + hdr_h:y_base + hdr_h + tile_h, x_base:x_base + tile_w] = resized

    # Legend bar at bottom
    ly = rows * (tile_h + hdr_h)
    cv2.rectangle(sheet, (0, ly), (cols * tile_w, ly + 36), (28, 30, 36), -1)
    cv2.putText(
        sheet,
        "GREEN = isolated sub-components (slabs/arrows)   |   BLUE = openings/windows/bays   |   ORANGE = silhouette profile polygon",
        (12, ly + 23), cv2.FONT_HERSHEY_SIMPLEX, 0.44, (230, 235, 240), 1, cv2.LINE_AA,
    )
    cv2.imwrite(str(out), sheet)
    return out
