"""TOP view: plinth footprint, water, roof footprints and rooftop boxes. All values in work pixels.

The plan alone cannot say which tower is which, so every query takes X ranges that were measured on
the FRONT view and transferred through the shared X axis (see fuse.register_plan).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import cv2
import numpy as np

from . import segment as S
from .signal1d import merge_runs, runs, smooth
from .view import View


@dataclass
class Plan:
    view: View
    plinth: tuple | None                  # (x0, y0, x1, y1)
    region: tuple                         # search window: the plinth, or everything drawn
    built: np.ndarray                     # bool: concrete structure inside the region
    water: list = field(default_factory=list)
    extent: tuple = (0, 0, 0, 0)          # bounding box of the structure and water


def _spread(profile: np.ndarray, level: float) -> tuple[int, int]:
    idx = np.flatnonzero(profile > level)
    return (int(idx[0]), int(idx[-1]) + 1) if len(idx) else (0, 0)


def analyse(v: View) -> Plan:
    fg = v.fg
    wood = ((v.mat == S.WOOD) & fg).astype(np.uint8)
    plinth = None
    if wood.sum() > 0.1 * max(fg.sum(), 1):
        wood = cv2.morphologyEx(wood, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
        _, labels, stats, _ = cv2.connectedComponentsWithStats(wood, connectivity=8)
        i = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
        comp = labels == i
        # use dense rows/columns only, so a tail of shadow cannot stretch the slab
        x0, x1 = _spread(comp.sum(axis=0), 0.12 * comp.sum(axis=0).max())
        y0, y1 = _spread(comp.sum(axis=1), 0.3 * comp.sum(axis=1).max())
        plinth = (x0, y0, x1, y1)
    ys, xs = np.nonzero(fg)
    region = plinth or (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)
    built = np.zeros(fg.shape, bool)
    x0, y0, x1, y1 = region
    built[y0:y1, x0:x1] = ((v.mat == S.CONCRETE) & fg)[y0:y1, x0:x1]
    built = cv2.morphologyEx(built.astype(np.uint8), cv2.MORPH_OPEN, np.ones((5, 5), np.uint8)) > 0

    water = []
    wet = cv2.morphologyEx(((v.mat == S.WATER) & fg).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    num, _, stats, _ = cv2.connectedComponentsWithStats(wet, connectivity=8)
    for i in range(1, num):
        bx, by, bw, bh, area = stats[i]
        if area > 0.005 * (x1 - x0) * (y1 - y0):
            water.append((int(bx), int(by), int(bx + bw), int(by + bh)))
    water.sort()

    solid = built.copy()
    for bx0, by0, bx1, by1 in water:
        solid[by0:by1, bx0:bx1] = True
    cols = solid.sum(axis=0).astype(np.float64)
    rows = solid.sum(axis=1).astype(np.float64)
    ex = _spread(cols, 0.2 * cols.max()) if cols.max() else (x0, x1)
    ey = _spread(rows, 0.2 * rows.max()) if rows.max() else (y0, y1)
    return Plan(v, plinth, region, built, water, (ex[0], ey[0], ex[1], ey[1]))


def footprint_rows(plan: Plan, x0: int, x1: int) -> tuple[int, int] | None:
    """Longest run of rows that are built-up across the column range [x0, x1)."""
    x0, x1 = max(0, x0), min(plan.built.shape[1], x1)
    if x1 - x0 < 4:
        return None
    frac = plan.built[:, x0:x1].mean(axis=1)
    spans = merge_runs(runs(frac > 0.6), 0.03 * (plan.region[3] - plan.region[1]))
    if not spans:
        return None
    return max(spans, key=lambda r: r[1] - r[0])


def box_rows(plan: Plan, x0: int, x1: int, within: tuple[int, int]) -> tuple[int, int] | None:
    """Y extent of a rooftop box of known X extent: two edges that stop where the box stops.

    Roof paving joints run across the whole roof, so an edge only counts to the degree that it is
    stronger inside [x0, x1] than just outside of it.
    """
    lum = cv2.GaussianBlur(plan.view.lab[:, :, 0], (3, 3), 0)
    gy = np.abs(cv2.Sobel(lum, cv2.CV_32F, 0, 1)) / 8.0
    gx = np.abs(cv2.Sobel(lum, cv2.CV_32F, 1, 0)) / 8.0
    ya, yb = within
    w = x1 - x0
    if w < 8 or yb - ya < 12:
        return None
    m = max(2, int(0.08 * w))
    inside = gy[ya:yb, x0 + m:x1 - m].mean(axis=1)
    flanks = [gy[ya:yb, max(0, x0 - w // 2):max(0, x0 - m)], gy[ya:yb, x1 + m:x1 + w // 2]]
    outside = np.mean([f.mean(axis=1) for f in flanks if f.shape[1]], axis=0)
    score = np.clip(inside - 0.6 * outside, 0, None)
    cand = [i for i in range(2, len(score) - 2)
            if score[i] == score[i - 2:i + 3].max() and score[i] > 1.5]
    cand = sorted(cand, key=lambda i: -score[i])[:14]

    def side(col: int, a: int, b: int) -> float:
        strip = gx[ya + a:ya + b, max(0, col - 3):col + 4]
        return float(np.percentile(strip.max(axis=1), 35)) if strip.size else 0.0

    best = None
    for i in cand:
        for j in cand:
            if not 0.45 * w <= j - i <= 1.8 * w:
                continue
            val = score[i] + score[j] + side(x0, i, j) + side(x1, i, j)
            if best is None or val > best[0]:
                best = (val, ya + i, ya + j)
    return (best[1], best[2]) if best else None


def vertical_edge_positions(v: View, box: tuple, width: int = 5) -> np.ndarray:
    """Columns holding strong vertical edges inside a box (used to cross-check registration)."""
    x0, y0, x1, y1 = box
    lum = v.lab[y0:y1, x0:x1, 0]
    prof = smooth(np.abs(cv2.Sobel(lum, cv2.CV_32F, 1, 0)).mean(axis=0), width)
    level = np.percentile(prof, 90)
    return np.array([x0 + (a + b) / 2 for a, b in runs(prof > level)])
