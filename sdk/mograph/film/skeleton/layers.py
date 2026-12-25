"""Nano Banana 3 mutually-exclusive RGBA layer extraction (.zip or directory of PNGs)."""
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
        # Full-canvas opaque layer with very low color variance is a backdrop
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


def extract_layer_masks(
    source: str | Path,
    alpha_thresh: int = 24,
    min_component_area: int = 36,
    front_axis: dict | None = None,
    img_scale: int = 1,
) -> dict:
    """Extract per-layer tight masks, sub-components, dominant colors, and exclusivity audit."""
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

        num, _, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), connectivity=8)
        comps = []
        for c in range(1, num):
            area = int(stats[c, cv2.CC_STAT_AREA])
            if area < min_component_area:
                continue
            cx0 = int(stats[c, cv2.CC_STAT_LEFT])
            cy0 = int(stats[c, cv2.CC_STAT_TOP])
            cx1 = cx0 + int(stats[c, cv2.CC_STAT_WIDTH])
            cy1 = cy0 + int(stats[c, cv2.CC_STAT_HEIGHT])
            comps.append({'bbox_px': [cx0, cy0, cx1, cy1], 'area_px': area})
        comps.sort(key=lambda d: -d['area_px'])

        entry = {
            'name': name,
            'bbox_px': [x0, y0, x1, y1],
            'bbox_norm': [round(x0 / w, 4), round(y0 / h, 4), round(x1 / w, 4), round(y1 / h, 4)],
            'pixel_count': px_count,
            'coverage': round(px_count / float(h * w), 4),
            'dominant_hex': dom_hex,
            'component_count': len(comps),
            'components': comps[:64],
        }
        if front_axis is not None:
            # Convert FRONT pixel coords (u, v) to calibrated metres (X, Z) — supports both Axis dataclass and dict
            _ax = (lambda k, d: float(front_axis.get(k, d)) if isinstance(front_axis, dict) else float(getattr(front_axis, k, d)))
            s = _ax('scale', 1.0)
            u0 = _ax('u0', w / 2.0)
            v0 = _ax('v0', h)
            k = float(img_scale)
            mx0 = round((x0 * k - u0) * s, 2)
            mx1 = round((x1 * k - u0) * s, 2)
            mz0 = round((v0 - y1 * k) * s, 2)
            mz1 = round((v0 - y0 * k) * s, 2)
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
