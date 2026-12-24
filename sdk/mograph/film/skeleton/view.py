"""One prepared view panel: padded, upscaled, with opacity and material maps.

All measurements made on a View are in its own "work pixels"; `to_sheet` maps them back.
"""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from . import segment as S
from .panels import Panel, manhattan_score, strip_labels

WORK_HEIGHT = 1150          # target height of the drawing in work pixels

@dataclass
class View:
    name: str
    img: np.ndarray         # BGR work image
    lab: np.ndarray
    delta: np.ndarray       # distance from backdrop (opacity proxy)
    fg: np.ndarray          # anything that is not backdrop
    opaque: np.ndarray      # solid matter (translucent glass, water and soft edges excluded)
    mat: np.ndarray         # material class per pixel
    k: int                  # upscale factor
    pad: int                # padding in source pixels
    sheet_x0: int
    sheet_y0: int
    tau: float
    opaque_delta: float
    style: str
    clipped: list[str]
    manhattan: float

    @property
    def solid(self) -> np.ndarray:
        """Opaque masonry/concrete."""
        return self.opaque & (self.mat == S.CONCRETE)

    def to_sheet(self, x: float, y: float) -> tuple[float, float]:
        return (x / self.k - self.pad + self.sheet_x0, y / self.k - self.pad + self.sheet_y0)

    def from_panel(self, x: float, y: float) -> tuple[float, float]:
        return ((x + self.pad) * self.k, (y + self.pad) * self.k)

def prepare(panel: Panel, work_height: int = WORK_HEIGHT) -> View:
    img = strip_labels(panel.image)
    h0, w0 = img.shape[:2]
    seg0 = S.foreground(img)
    # pad with extrapolated backdrop so volumes touching the frame stay measurable
    pad = max(4, int(0.05 * max(h0, w0)))
    bg_pad = cv2.copyMakeBorder(seg0.background, pad, pad, pad, pad, cv2.BORDER_REPLICATE)
    canvas = bg_pad.copy()
    canvas[pad:pad + h0, pad:pad + w0] = img
    fg0 = np.zeros(canvas.shape[:2], bool)
    fg0[pad:pad + h0, pad:pad + w0] = seg0.fg

    clipped = [side for side, strip in (('top', seg0.fg[:2]), ('left', seg0.fg[:, :2]),
                                        ('right', seg0.fg[:, -2:]), ('bottom', seg0.fg[-2:]))
               if strip.mean() > 0.04]

    ys = np.nonzero(seg0.fg)[0]
    drawing_h = float(np.percentile(ys, 99.5) - np.percentile(ys, 0.5)) if len(ys) else h0
    k = int(np.clip(round(work_height / max(drawing_h, 1.0)), 1, 6))
    size = (canvas.shape[1] * k, canvas.shape[0] * k)
    up = cv2.resize(canvas, size, interpolation=cv2.INTER_CUBIC) if k > 1 else canvas
    bg_up = cv2.resize(bg_pad, size, interpolation=cv2.INTER_LINEAR) if k > 1 else bg_pad
    lab = cv2.cvtColor(up, cv2.COLOR_BGR2LAB).astype(np.float32)
    diff = lab - cv2.cvtColor(bg_up, cv2.COLOR_BGR2LAB).astype(np.float32)
    delta = np.sqrt(diff[:, :, 0] ** 2 + (S.CHROMA_WEIGHT * diff[:, :, 1]) ** 2
                    + (S.CHROMA_WEIGHT * diff[:, :, 2]) ** 2)
    support = cv2.resize(fg0.astype(np.uint8), size, interpolation=cv2.INTER_NEAREST) > 0
    support = cv2.dilate(support.astype(np.uint8), np.ones((k + 1, k + 1), np.uint8)) > 0
    fg = support & (delta > seg0.tau)

    mat = S.materials(up, S.Segmentation(fg, delta, bg_up, lab, seg0.tau))
    ref = delta[fg & (mat == S.CONCRETE)]
    ref_delta = float(np.median(ref)) if len(ref) > 50 else 30.0
    t_op = float(np.clip(0.62 * ref_delta, 1.7 * seg0.tau, 24.0))
    opaque = fg & ((delta >= t_op) | np.isin(mat, (S.DARK, S.WOOD, S.ACCENT)))
    opaque &= mat != S.WATER
    return View(panel.name, up, lab, delta, fg, opaque, mat, k, pad, panel.x0, panel.y0,
                seg0.tau, t_op, S.style_of(seg0), clipped, manhattan_score(img)[0])
