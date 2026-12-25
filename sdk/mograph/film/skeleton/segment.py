"""Background model, opacity, foreground and material classes for one view panel."""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

BG, CONCRETE, DARK, WOOD, WATER, ACCENT, OTHER = range(7)
MATERIAL_NAMES = ('background', 'concrete', 'dark', 'wood', 'water', 'accent', 'other')
CHROMA_WEIGHT = 1.6

@dataclass
class Segmentation:
    fg: np.ndarray            # bool: differs from the backdrop
    delta: np.ndarray         # float32: weighted LAB distance from the backdrop
    background: np.ndarray    # BGR reconstruction of the backdrop
    lab: np.ndarray           # float32 LAB of the image
    tau: float                # foreground threshold

def _fit_background(lab: np.ndarray) -> tuple[np.ndarray, float]:
    """Robust quadratic surface through the border ring (handles studio gradients and cropped models)."""
    h, w = lab.shape[:2]
    ring = max(3, int(min(h, w) * 0.045))
    border = np.zeros((h, w), bool)
    border[:ring] = border[-ring:] = True
    border[:, :ring] = border[:, -ring:] = True
    ys, xs = np.nonzero(border)
    step = max(1, len(ys) // 6000)
    ys, xs = ys[::step], xs[::step]

    def basis(x, y):
        u, v = x / w - 0.5, y / h - 0.5
        return np.stack([np.ones_like(u), u, v, u * u, v * v, u * v], axis=-1)

    a = basis(xs.astype(np.float64), ys.astype(np.float64))
    yy, xx = np.mgrid[0:h, 0:w]
    full = basis(xx.astype(np.float64), yy.astype(np.float64))
    model = np.zeros_like(lab)
    spread = 0.0
    for c in range(3):
        v = lab[ys, xs, c].astype(np.float64)
        # start from the dominant value so a model touching the frame does not drag the surface
        hist = np.bincount(np.clip(v.astype(int), 0, 255), minlength=256)
        mode = float(np.argmax(np.convolve(hist, np.ones(5), 'same')))
        wts = np.where(np.abs(v - mode) < 12, 1.0, 0.02)
        for _ in range(10):
            coef = np.linalg.lstsq(a * wts[:, None], v * wts, rcond=None)[0]
            r = np.abs(v - a @ coef)
            s = max(float(np.median(r[wts > 0.5])) * 1.4826 if (wts > 0.5).any() else 1.0, 0.7)
            wts = np.where(r < 2.5 * s, 1.0, (2.5 * s / np.maximum(r, 1e-6)) ** 3)
        model[:, :, c] = full @ coef
        spread = max(spread, s)
    return model, spread

def foreground(img: np.ndarray) -> Segmentation:
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB).astype(np.float32)
    model, noise = _fit_background(lab)
    diff = lab - model
    delta = np.sqrt(diff[:, :, 0] ** 2 + (CHROMA_WEIGHT * diff[:, :, 1]) ** 2 + (CHROMA_WEIGHT * diff[:, :, 2]) ** 2)
    tau = float(np.clip(5.0 * noise, 6.0, 12.0))
    fg = delta > tau
    # soft cast shadows: a little darker, same hue, no texture
    chroma = np.hypot(diff[:, :, 1], diff[:, :, 2])
    gray = lab[:, :, 0]
    mean = cv2.blur(gray, (5, 5))
    rough = np.sqrt(np.maximum(cv2.blur(gray * gray, (5, 5)) - mean * mean, 0))
    fg &= ~((diff[:, :, 0] < 0) & (diff[:, :, 0] > -18) & (chroma < 3.5) & (rough < 2.2))
    fg = _drop_ground_shadows(fg, diff, gray)
    bg_bgr = cv2.cvtColor(np.clip(model, 0, 255).astype(np.uint8), cv2.COLOR_LAB2BGR)
    return Segmentation(fg, delta, bg_bgr, lab, tau)

def _drop_ground_shadows(fg: np.ndarray, diff: np.ndarray, gray: np.ndarray) -> np.ndarray:
    """Remove strong contact shadows and specks around the base.

    A shadow is darker than the backdrop, has its hue, is smooth, and is reachable from the backdrop
    without crossing a sharp edge. Only the lower part of the drawing is considered.
    """
    if not fg.any():
        return fg
    g = cv2.GaussianBlur(gray, (3, 3), 0)
    grad = cv2.magnitude(cv2.Sobel(g, cv2.CV_32F, 1, 0), cv2.Sobel(g, cv2.CV_32F, 0, 1)) / 8.0
    chroma = np.hypot(diff[:, :, 1], diff[:, :, 2])
    soft = fg & (diff[:, :, 0] < 0) & (chroma < 4.5) & (grad < 3.2)
    lo, hi = np.percentile(np.nonzero(fg)[0], (1, 99))
    soft[:int(lo + 0.7 * (hi - lo))] = False
    _, labels = cv2.connectedComponents((~fg | soft).astype(np.uint8), connectivity=4)
    fg = fg & ~(soft & np.isin(labels, np.unique(labels[~fg])))
    # drop specks, and fragments floating below the main drawing
    num, labels, stats, _ = cv2.connectedComponentsWithStats(fg.astype(np.uint8), connectivity=8)
    if num > 2:
        main = 1 + int(np.argmax(stats[1:num, cv2.CC_STAT_AREA]))
        bottom = stats[main, cv2.CC_STAT_TOP] + stats[main, cv2.CC_STAT_HEIGHT]
        area = stats[:, cv2.CC_STAT_AREA]
        drop = [i for i in range(1, num) if i != main and (
            area[i] < 0.0008 * area[main] or stats[i, cv2.CC_STAT_TOP] >= bottom - 2)]
        fg = fg & ~np.isin(labels, drop)
    return fg

def materials(img: np.ndarray, seg: Segmentation) -> np.ndarray:
    """Per-pixel material class from colour, relative to the backdrop."""
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    h, s, v = (hsv[:, :, i].astype(np.int16) for i in range(3))
    l, a, b = seg.lab[:, :, 0], seg.lab[:, :, 1] - 128, seg.lab[:, :, 2] - 128
    chroma = np.hypot(a, b)
    out = np.full(img.shape[:2], OTHER, np.uint8)
    out[(chroma < 9.5) & (l >= 100)] = CONCRETE
    out[(h >= 4) & (h <= 28) & (chroma >= 9.5) & (b >= 6) & (l >= 82)] = WOOD
    out[l < 100] = DARK
    out[(h >= 78) & (h <= 112) & (s >= 45) & (v >= 70) & (a < -6)] = WATER
    out[(s >= 165) & (v >= 140) & ((h < 75) | (h > 165))] = ACCENT
    out[~seg.fg] = BG
    return out

def style_of(seg: Segmentation) -> str:
    """'drawing' for line art (ink on paper), else 'render' (shaded model or photo)."""
    if not seg.fg.any():
        return 'render'
    ys, xs = np.nonzero(seg.fg)
    box = seg.fg[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    thick = cv2.erode(box.astype(np.uint8), np.ones((5, 5), np.uint8))
    chroma = np.hypot(seg.lab[:, :, 1] - 128, seg.lab[:, :, 2] - 128)[seg.fg]
    return 'drawing' if (thick.sum() / max(box.sum(), 1) < 0.22 and np.median(chroma) < 6) else 'render'
