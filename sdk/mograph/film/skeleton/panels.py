"""Split an orthographic reference sheet into named view panels."""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

VIEW_ORDER = ('FRONT', 'RIGHT', 'BACK', 'LEFT', 'TOP')
DEFAULT_NAMES = {1: ('FRONT',), 2: ('FRONT', 'RIGHT'), 3: ('FRONT', 'RIGHT', 'TOP'),
                 4: ('FRONT', 'RIGHT', 'BACK', 'LEFT'), 5: VIEW_ORDER}

@dataclass
class Panel:
    name: str
    image: np.ndarray          # BGR crop
    x0: int                    # crop origin inside the sheet
    y0: int

def _runs(flags: np.ndarray) -> list[tuple[int, int]]:
    """[start, end) runs of True values."""
    d = np.diff(np.concatenate([[0], flags.astype(np.int8), [0]]))
    return list(zip(np.where(d == 1)[0].tolist(), np.where(d == -1)[0].tolist()))

def divider_columns(img: np.ndarray) -> list[tuple[int, int]]:
    """Full-height separators: thin ruled lines, or the edges of solid gutters between tiles."""
    lab_l = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)[:, :, 0].astype(np.float32)
    h, w = lab_l.shape
    if w < 40:
        return []
    off = 3
    left = np.roll(lab_l, off, axis=1)
    right = np.roll(lab_l, -off, axis=1)
    # a ruled line is darker (or lighter) than BOTH neighbours; neighbouring tiles may differ in tone
    dark = np.minimum(left, right) - lab_l > 4
    light = lab_l - np.maximum(left, right) > 4
    frac = np.maximum(dark.mean(axis=0), light.mean(axis=0))
    frac[:off + 1] = frac[-off - 1:] = 0
    cols = frac > 0.8
    # a gutter edge is a step that runs the whole height
    step = np.abs(np.diff(lab_l, axis=1, prepend=lab_l[:, :1])) > 25
    cols |= step.mean(axis=0) > 0.92
    cols[:2] = cols[-2:] = False
    merged: list[tuple[int, int]] = []
    for a, b in _runs(cols):
        if merged and a - merged[-1][1] <= 6:
            merged[-1] = (merged[-1][0], b)
        else:
            merged.append((a, b))
    return merged

def _blob_columns(img: np.ndarray) -> list[tuple[int, int]]:
    """Column ranges of separate large drawings (sheets without divider lines)."""
    from . import segment
    fg = segment.foreground(img).fg
    num, _, stats, _ = cv2.connectedComponentsWithStats(fg.astype(np.uint8), connectivity=8)
    big = [s for s in stats[1:num] if s[cv2.CC_STAT_AREA] > 0.01 * fg.size
           and s[cv2.CC_STAT_HEIGHT] > 0.12 * fg.shape[0]]
    spans = sorted((int(s[cv2.CC_STAT_LEFT]), int(s[cv2.CC_STAT_LEFT] + s[cv2.CC_STAT_WIDTH])) for s in big)
    merged: list[tuple[int, int]] = []
    for a, b in spans:
        if merged and a <= merged[-1][1] + 2:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        else:
            merged.append((a, b))
    return merged

def _split_grid_2x2(img: np.ndarray, names: list[str] | None = None) -> list[Panel] | None:
    """Split a 2x2 orthographic sheet (e.g. Nano Banana 3 4-view sheet) into 4 named panels."""
    h, w = img.shape[:2]
    if h < 120 or w < 120:
        return None
    # Border median gives a robust background reference for both white-studio AI sheets and synthetic test sheets
    border = np.concatenate([img[0, :], img[-1, :], img[:, 0], img[:, -1]], axis=0).astype(np.float32)
    bg = np.median(border, axis=0)
    dist = np.abs(img.astype(np.float32) - bg).max(axis=2)
    fg = dist > 14.0
    mid_y0, mid_y1 = int(h * 0.30), int(h * 0.70)
    mid_x0, mid_x1 = int(w * 0.30), int(w * 0.70)
    row_dens = fg[mid_y0:mid_y1, :].mean(axis=1)
    col_dens = fg[:, mid_x0:mid_x1].mean(axis=0)
    if float(row_dens.min()) > 0.015 or float(col_dens.min()) > 0.015:
        return None
    # Pick the middle of the widest clean whitespace band around center
    zero_r = np.where(row_dens <= 0.015)[0]
    zero_c = np.where(col_dens <= 0.015)[0]
    cy = mid_y0 + int(zero_r[len(zero_r) // 2])
    cx = mid_x0 + int(zero_c[len(zero_c) // 2])
    quads = [(0, 0, cx, cy), (cx, 0, w, cy), (0, cy, cx, h), (cx, cy, w, h)]
    non_empty = sum(1 for x0, y0, x1, y1 in quads if fg[y0:y1, x0:x1].mean() > 0.0015)
    if non_empty < 3:
        return None
    labels = list(names) if names else ['FRONT', 'RIGHT', 'BACK', 'TOP']
    return [Panel(labels[i], img[y0:y1, x0:x1], x0, y0)
            for i, (x0, y0, x1, y1) in enumerate(quads) if i < len(labels)]


def split(img: np.ndarray, names: list[str] | None = None, grid: str = 'auto') -> list[Panel]:
    """Return view panels left to right. `names` overrides the FRONT,RIGHT,BACK,LEFT,TOP order."""
    if grid == '2x2':
        g = _split_grid_2x2(img, names)
        if g:
            return g
    h, w = img.shape[:2]
    cuts = divider_columns(img)
    edges = [0] + [v for c in cuts for v in c] + [w]
    spans = [(edges[i], edges[i + 1]) for i in range(0, len(edges), 2)]
    spans = [(a, b) for a, b in spans if b - a > max(32, 0.06 * w)]
    if len(spans) < 2 and grid == 'auto':
        g = _split_grid_2x2(img, names)
        if g:
            return g
    if len(spans) < 2 and w / max(h, 1) > 1.45:
        blobs = _blob_columns(img)
        if len(blobs) >= 3 or (len(blobs) == 2 and names and len(names) == 2):
            mids = [(blobs[i][1] + blobs[i + 1][0]) // 2 for i in range(len(blobs) - 1)]
            edges = [0] + mids + [w]
            spans = [(edges[i], edges[i + 1]) for i in range(len(edges) - 1)]
    if not spans:
        spans = [(0, w)]
    if names:
        names = [n.strip().upper() for n in names]
        bad = [n for n in names if n not in VIEW_ORDER]
        if bad:
            raise ValueError(f'unknown view name(s) {bad}; use {",".join(VIEW_ORDER)}')
        if len(names) != len(spans):
            raise ValueError(f'--views lists {len(names)} names but the sheet has {len(spans)} panels')
    else:
        if len(spans) not in DEFAULT_NAMES:
            raise ValueError(f'found {len(spans)} panels; name them with --views (from {",".join(VIEW_ORDER)})')
        names = list(DEFAULT_NAMES[len(spans)])
    pad = 1 if len(spans) > 1 else 0
    return [Panel(n, img[:, a + pad:b - pad].copy(), a + pad, 0) for n, (a, b) in zip(names, spans)]

def strip_labels(img: np.ndarray) -> np.ndarray:
    """Paint over caption text that floats above or below the drawing."""
    from . import segment
    seg = segment.foreground(img)
    h, w = seg.fg.shape
    glued = cv2.dilate(seg.fg.astype(np.uint8), np.ones((3, max(3, w // 30)), np.uint8))
    num, labels, stats, _ = cv2.connectedComponentsWithStats(glued, connectivity=8)
    if num <= 2:
        return img
    main = 1 + int(np.argmax(stats[1:num, cv2.CC_STAT_AREA]))
    top = stats[main, cv2.CC_STAT_TOP]
    bottom = top + stats[main, cv2.CC_STAT_HEIGHT]
    out = img.copy()
    for cid in range(1, num):
        y, ch = stats[cid, cv2.CC_STAT_TOP], stats[cid, cv2.CC_STAT_HEIGHT]
        detached = y + ch < top - 0.03 * h or y > bottom + 0.03 * h
        if cid != main and detached and ch < 0.09 * h:
            m = (labels == cid)
            out[m] = seg.background[m]
    return out

def manhattan_score(img: np.ndarray) -> tuple[float, int]:
    """Share of long straight segment length that is horizontal or vertical (1.0 = true elevation)."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    scale = 900.0 / max(gray.shape)
    if scale > 1.0:
        gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    lines = cv2.createLineSegmentDetector().detect(gray)[0]
    if lines is None:
        return 1.0, 0
    seg = lines.reshape(-1, 4)
    d = seg[:, 2:] - seg[:, :2]
    length = np.hypot(d[:, 0], d[:, 1])
    keep = length > 0.03 * max(gray.shape)
    if keep.sum() < 8:
        return 1.0, int(keep.sum())
    ang = np.degrees(np.arctan2(np.abs(d[keep, 1]), np.abs(d[keep, 0])))
    axis = (ang < 2.5) | (ang > 87.5)
    return float(length[keep][axis].sum() / length[keep].sum()), int(keep.sum())
