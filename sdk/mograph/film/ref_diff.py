"""Closed-loop reference-vs-render matching (mograph.film match-refs).

One run = one iteration of the loop:
  1. render the matching frame of every shot that has a reference image;
  2. optionally search for the viewpoint and composition (crop / zoom / off-centre) the reference was
     drawn with (--fit-camera); results are cached, so a long search continues on the next run;
  3. measure where the render differs (silhouette, structure, detail, colour, framing);
  4. check the per-feature visual audit in <refs>/checklist.json and the ARCH doctor checks;
  5. answer PASS (exit 0), REVISE (exit 2) or STALLED (exit 3) with a worklist.

Pixel metrics locate differences; they cannot tell whether a door exists. The pass decision therefore
rests on the feature audit, which an agent with vision fills in while looking at pair_<shot>.jpg.
Each verdict is bound to the render it was made on, so it expires when the render changes.
Features where the reference itself is illogical are marked ref_error with a reason: they are built
correctly instead of copied, and may cover at most --max-excluded of the total weight.
"""

from __future__ import annotations

import copy
import hashlib
import io
import json
import math
import re
import time
from pathlib import Path

from . import camera, compiler, doctor, three_film, ref_pose

IMG_EXTS = {'.png', '.jpg', '.jpeg', '.webp'}
CHECKLIST = 'checklist.json'
STATUS_VALUE = {'match': 1.0, 'partial': 0.5, 'missing': 0.0, 'unverified': 0.0}
MIN_FEATURES = 8
GRID = (6, 8)                                   # columns, rows of the hotspot map
WEIGHTS = {'shape': .30, 'structure': .25, 'detail': .20, 'color': .15, 'framing': .10}
STALL_RUNS = 3
MIN_ELEVATION = -45.0                           # references may look up at the subject
ACCENTS = ('red', 'warm', 'green', 'cool', 'violet')
MIN_REGION = 45.0                               # a 'match' verdict needs at least this much in its feature box
MAX_REGION = 65.0                               # ...rising up to this when the shot's other boxes agree well
REGION_SPREAD = 25.0                            # a box this far under the best box of its shot is suspect
FIT_VERSION = 3                                 # bump to drop cached camera fits
FIT_SIZE = (135, 240)
FIT_BUDGET = 240.0                              # seconds of camera search per run; the rest resumes next run
FRONT_PRIOR = 0.04                              # fitness a back view must win by to beat its front twin
MIN_ACCENT_RECALL = 0.5


# ------------------------------------------------------------------ pairing
def _discover_refs(refs_dir: Path) -> list[Path]:
    if refs_dir.is_file():
        return [refs_dir]
    return sorted((p for p in refs_dir.iterdir()
                   if p.is_file() and p.suffix.lower() in IMG_EXTS and not p.stem.lower().endswith('.mask')),
                  key=lambda p: [int(t) if t.isdigit() else t for t in re.split(r'(\d+)', p.name.lower())])


def _guessed_pairs(pairs) -> list[str]:
    """Pairs that rest on file order alone: the name holds neither the shot id nor a running number."""
    by_order = [(s['id'], r) for s, r in pairs if not _names_shot(r.stem, s['id'])]
    if len(by_order) < 2 or all(re.fullmatch(r'\D{0,12}\d{1,3}', r.stem) for _, r in by_order):
        return []
    return [f'{sid}={r.name}' for sid, r in by_order]


def _names_shot(stem: str, shot_id: str) -> bool:
    """True when the file name holds the shot id as a whole token (S1 must not match s10)."""
    return re.search(rf'(?<![a-z0-9]){re.escape(shot_id.lower())}(?![a-z0-9])', stem.lower()) is not None


def _resolve_pairs(shots, refs_dir, explicit_map):
    """(pairs, unused reference files). Names win; the rest are matched in order."""
    if explicit_map:
        by_id = {s['id']: s for s in shots}
        for sid, path in explicit_map.items():
            if sid not in by_id:
                raise ValueError(f'--map: unknown shot id {sid!r} (shots: {", ".join(by_id)})')
            if not Path(path).is_file():
                raise ValueError(f'--map: reference image not found: {path}')
        return [(by_id[sid], Path(path)) for sid, path in explicit_map.items()], []
    if not refs_dir or not Path(refs_dir).exists():
        return [], []
    refs = _discover_refs(Path(refs_dir))
    found, used = {}, set()
    for shot in shots:
        hit = next((r for r in refs if r not in used and _names_shot(r.stem, shot['id'])), None)
        if hit:
            found[shot['id']] = hit
            used.add(hit)
    rest = iter(r for r in refs if r not in used)
    for shot in shots:
        if shot['id'] not in found:
            hit = next(rest, None)
            if hit:
                found[shot['id']] = hit
                used.add(hit)
    return [(s, found[s['id']]) for s in shots if s['id'] in found], [r for r in refs if r not in used]


# ------------------------------------------------------------------ image analysis
def _background(rgb):
    import numpy as np
    a = np.asarray(rgb, dtype=np.float32)
    border = np.concatenate([a[:4].reshape(-1, 3), a[-4:].reshape(-1, 3),
                             a[:, :4].reshape(-1, 3), a[:, -4:].reshape(-1, 3)])
    return np.median(border, axis=0)


def _fit(rgb, size):
    """Scale into size keeping the aspect ratio; pad with the image's own background."""
    from PIL import Image
    if rgb.size == size:
        return rgb
    k = min(size[0] / rgb.width, size[1] / rgb.height)
    inner = rgb.resize((max(1, round(rgb.width * k)), max(1, round(rgb.height * k))), Image.LANCZOS)
    canvas = Image.new('RGB', size, tuple(int(v) for v in _background(rgb)))
    canvas.paste(inner, ((size[0] - inner.width) // 2, (size[1] - inner.height) // 2))
    return canvas


def _backdrop(rgb):
    """Boolean map of the studio backdrop: smooth pixels that follow one soft gradient.

    A single background colour fails on graded skies, so a low-order colour surface is grown from the
    top edge (and the other smooth, light border pixels) and refitted a few times.
    """
    import numpy as np
    from PIL import Image, ImageFilter
    small = rgb.resize((270, max(1, round(270 * rgb.height / rgb.width))), Image.BILINEAR)
    a = np.asarray(small.filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float64)
    h, w = a.shape[:2]
    pad = np.pad(a, ((1, 1), (1, 1), (0, 0)), mode='edge')
    step = np.maximum.reduce([np.abs(a - n).max(axis=2) for n in
                              (pad[:-2, 1:-1], pad[2:, 1:-1], pad[1:-1, :-2], pad[1:-1, 2:])])
    smooth = step <= 5.0
    yy, xx = np.mgrid[0:h, 0:w]
    x, y = xx / w - .5, yy / h - .5
    basis = np.stack([np.ones_like(x), x, y, x * x, y * y, x * y], axis=2)
    border = np.zeros((h, w), bool)
    border[:4] = border[-4:] = border[:, :4] = border[:, -4:] = True
    top = a[:4][smooth[:4]]
    ref = np.median(top if len(top) > 20 else a[border], axis=0)
    bg = border & smooth & (np.abs(a - ref).max(axis=2) <= 28)
    for terms in (3, 6, 6, 6, 6):
        if bg.sum() < 50:
            return np.abs(np.asarray(rgb, dtype=np.float64) - ref).max(axis=2) <= 30
        coef = np.linalg.lstsq(basis[bg][:, :terms], a[bg], rcond=None)[0]
        bg = smooth & (np.abs(a - basis[..., :terms] @ coef).max(axis=2) <= 14)
    big = Image.fromarray((bg * 255).astype('uint8')).resize(rgb.size, Image.NEAREST)
    return np.asarray(big) > 127


def _mask(rgb, mask_path=None):
    """Subject mask. A hand-made <ref>.mask.png (white = subject) wins over background keying."""
    import numpy as np
    from PIL import Image, ImageFilter
    if mask_path and Path(mask_path).is_file():
        m = _fit(Image.open(mask_path).convert('RGB'), rgb.size).convert('L')
        return np.asarray(m) > 127
    m = Image.fromarray((~_backdrop(rgb) * 255).astype('uint8'))
    m = m.filter(ImageFilter.MedianFilter(7))                             # drops thin floor-grid lines
    # light concrete is close to a light backdrop: close the pinholes it leaves inside the subject
    return np.asarray(m.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.MinFilter(9))) > 127


def _bbox(mask):
    import numpy as np
    ys, xs = np.nonzero(mask)
    if len(xs) < 16:
        return (0, 0, mask.shape[1], mask.shape[0])
    return (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)


def _aligned(rgb, mask, size=(192, 256)):
    """Subject cropped to its box and letterboxed, so framing is ignored but proportions are not."""
    import numpy as np
    from PIL import Image
    box = _bbox(mask)
    crop = rgb.crop(box)
    m = Image.fromarray((mask * 255).astype('uint8')).crop(box)
    _, inner, at = _letterbox(box, size)
    canvas = Image.new('RGB', size, tuple(int(v) for v in _background(rgb)))
    canvas.paste(crop.resize(inner, Image.BILINEAR), at)
    mc = Image.new('L', size, 0)
    mc.paste(m.resize(inner, Image.NEAREST), at)
    return np.asarray(canvas, dtype=np.float32), np.asarray(mc) > 127


def _letterbox(box, size=(192, 256)):
    """(scale, inner size, offset) of a subject box placed on the comparison canvas."""
    w, h = box[2] - box[0], box[3] - box[1]
    k = min(size[0] / w, size[1] / h)
    inner = (max(1, round(w * k)), max(1, round(h * k)))
    return k, inner, ((size[0] - inner[0]) // 2, (size[1] - inner[1]) // 2)


def _cell_in_image(col, row, box, image_size, size=(192, 256)):
    """A hotspot cell lives on the letterboxed canvas; return its rectangle in image pixels."""
    k, _, at = _letterbox(box, size)
    cw, ch = size[0] / GRID[0], size[1] / GRID[1]
    x0, x1 = (box[0] + (v * cw - at[0]) / k for v in (col, col + 1))
    y0, y1 = (box[1] + (v * ch - at[1]) / k for v in (row, row + 1))
    w, h = image_size
    return [max(0, min(w - 1, x0)), max(0, min(h - 1, y0)), max(0, min(w, x1)), max(0, min(h, y1))]


def _accent_hint(name: str, sid: str) -> str:
    if name == 'wood':
        return ' - a timber roof: rc_building "roof_deck": "wood"'
    return (f' - if they are arrows, bars or cracks drawn on the picture: ref-points <project> --locate {sid} '
            '--on <block>.<face> --at u,v u,v; otherwise compare the material colours in the pair image')

def _accent_maps(a, mask):
    """Saturated pixels of the subject by colour family (cracks/arrows, wood, water/steel accents)."""
    import numpy as np
    from PIL import Image
    hsv = np.asarray(Image.fromarray(a.astype('uint8')).convert('HSV'), dtype=np.float32)
    hue, sat = hsv[..., 0] * 360 / 256, hsv[..., 1] / 255
    strong = mask & (sat > .25) & (a.max(axis=2) - a.min(axis=2) > 40)
    return {'red': strong & ((hue < 14) | (hue > 340)) & (sat > .55),
            'warm': strong & (hue >= 14) & (hue < 65),
            'green': strong & (hue >= 65) & (hue < 140),
            'cool': strong & (hue >= 140) & (hue < 260),
            'violet': strong & (hue >= 260) & (hue <= 340)}


def _accent_recall(a, am, b, bm, cell=16):
    """Per colour family in the reference: share of its grid cells the render also colours nearby."""
    import numpy as np

    def grid(m):
        h, w = m.shape
        return m[:h // cell * cell, :w // cell * cell].reshape(h // cell, cell, w // cell, cell).mean((1, 3)) > .12

    ref, ren = _accent_maps(a, am), _accent_maps(b, bm)
    out = {}
    for name in ACCENTS:
        want, have = grid(ref[name]), grid(ren[name])
        if want.sum() < 2:
            continue
        p = np.pad(have, 1)
        near = np.logical_or.reduce([p[1 + dy:p.shape[0] - 1 + dy, 1 + dx:p.shape[1] - 1 + dx]
                                     for dy in (-1, 0, 1) for dx in (-1, 0, 1)])
        out[name] = round(float((want & near).sum() / want.sum()), 3)
    return out


def _lab(a):
    import numpy as np
    from PIL import Image
    lab = np.asarray(Image.fromarray(a.astype('uint8')).convert('LAB'), dtype=np.float32).copy()
    lab[..., 1:] -= 256 * (lab[..., 1:] > 127)          # PIL stores a/b as signed bytes
    lab[..., 0] *= 100 / 255
    return lab


def _cells(shape):
    cols, rows = GRID
    h, w = shape[:2]
    for r in range(rows):
        for c in range(cols):
            yield c, r, (slice(r * h // rows, (r + 1) * h // rows), slice(c * w // cols, (c + 1) * w // cols))


def compare(ref_rgb, ren_rgb, ref_mask_path=None) -> dict:
    """Similarity of two equally sized RGB images: sub-scores 0..1, a 0..100 score and hotspots."""
    import numpy as np
    mr, mn = _mask(ref_rgb, ref_mask_path), _mask(ren_rgb)
    br, bn = _bbox(mr), _bbox(mn)
    ix = max(0, min(br[2], bn[2]) - max(br[0], bn[0])) * max(0, min(br[3], bn[3]) - max(br[1], bn[1]))
    area = lambda b: (b[2] - b[0]) * (b[3] - b[1])
    framing = ix / max(1, area(br) + area(bn) - ix)

    a, am = _aligned(ref_rgb, mr)
    b, bm = _aligned(ren_rgb, mn)
    shape = float((am & bm).sum()) / max(1, int((am | bm).sum()))

    def grads(x):
        gy, gx = np.gradient(x.mean(axis=2))
        mag = np.hypot(gx, gy)
        ang = (np.arctan2(gy, gx) % math.pi) / math.pi * 8
        return mag, np.minimum(ang.astype(int), 7)

    ga, oa = grads(a)
    gb, ob = grads(b)
    la, lb = _lab(a), _lab(b)
    cells, s_sum, d_sum, c_sum, w_sum = [], 0.0, 0.0, 0.0, 0.0
    for col, row, sl in _cells(a.shape):
        ea, eb = float((ga[sl] > 8).mean()), float((gb[sl] > 8).mean())
        if ea < .01 and eb < .01 and not am[sl].any() and not bm[sl].any():
            continue
        ha = np.bincount(oa[sl].ravel(), weights=ga[sl].ravel(), minlength=8)
        hb = np.bincount(ob[sl].ravel(), weights=gb[sl].ravel(), minlength=8)
        na, nb = float(np.linalg.norm(ha)), float(np.linalg.norm(hb))
        flat_a, flat_b = ea < .01, eb < .01
        struct = 1.0 if flat_a and flat_b else 0.0 if flat_a or flat_b else float(ha @ hb) / (na * nb)
        detail = 1.0 if flat_a and flat_b else (min(ea, eb) + .005) / (max(ea, eb) + .005)
        delta = float(np.linalg.norm(la[sl].reshape(-1, 3).mean(0) - lb[sl].reshape(-1, 3).mean(0)))
        color = max(0.0, 1.0 - delta / 40.0)
        weight = .15 + max(ea, eb)
        s_sum, d_sum, c_sum, w_sum = s_sum + struct * weight, d_sum + detail * weight, c_sum + color * weight, w_sum + weight
        issue = ('render_lacks_detail' if ea > eb * 1.5 + .02 else 'render_has_extra' if eb > ea * 1.5 + .02
                 else 'color_differs' if color < .6 else 'structure_differs' if struct < .7 else None)
        if issue:
            cells.append({'col': col, 'row': row, 'issue': issue,
                          'severity': round((1 - (struct + detail + color) / 3) * weight, 4)})
    norm = max(w_sum, 1e-9)
    parts = {'shape': shape, 'structure': s_sum / norm, 'detail': d_sum / norm, 'color': c_sum / norm,
             'framing': framing}
    return {'score': round(100 * sum(WEIGHTS[k] * v for k, v in parts.items()), 1),
            **{k: round(v, 3) for k, v in parts.items()},
            'hotspots': sorted(cells, key=lambda c: -c['severity'])[:6],
            'accents': _accent_recall(a, am, b, bm), 'ref_box': br, 'render_box': bn}


# ------------------------------------------------------------------ composition (2D) registration
def _edges(rgb, size):
    """Blurred gradient magnitude, the structure signal used to line two pictures up."""
    import numpy as np
    from PIL import Image, ImageFilter
    g = rgb.convert('L').resize(size, Image.BOX).filter(ImageFilter.GaussianBlur(0.7))
    gy, gx = np.gradient(np.asarray(g, dtype=np.float32))
    mag = np.minimum(np.hypot(gx, gy), 40.0)
    soft = Image.fromarray((mag * 6).astype('uint8')).filter(ImageFilter.GaussianBlur(1.0))
    return np.asarray(soft, dtype=np.float32) / 240.0


def _fast_len(n):
    while True:
        m = n
        for f in (2, 3, 5):
            while m % f == 0:
                m //= f
        if m == 1:
            return n
        n += 1


def register(ref_mask, ref_edges, ren_mask, ren_edges, zooms, max_shift=2.0):
    """Best (score, zoom, x, y) that turns the render into the reference composition (shot.frame).

    Screen point p moves to c + zoom*(p - c) + (x, y), c being the centre of the safe area.  For each
    zoom the reference is shrunk by it and slid over the render (FFT correlation), so no re-render is
    needed: silhouette overlap (IoU) plus normalised edge correlation.
    """
    import numpy as np
    from PIL import Image
    h, w = ref_mask.shape
    cx, cy = 0.5, (camera.SAFE['top'] + camera.SAFE['bottom']) / 2
    ref_m = Image.fromarray((ref_mask * 255).astype('uint8'))
    ref_e = Image.fromarray(ref_edges.astype('float32'))
    best = (-1.0, 1.0, 0.0, 0.0)
    for z in zooms:
        th, tw = max(8, round(h / z)), max(6, round(w / z))
        t_mask = (np.asarray(ref_m.resize((tw, th), Image.BOX), dtype=np.float32) > 127).astype(np.float64)
        t_edge = np.asarray(ref_e.resize((tw, th), Image.BILINEAR), dtype=np.float64)
        t_edge = t_edge - t_edge.mean()
        shape = (_fast_len(h + th - 1), _fast_len(w + tw - 1))
        fft = lambda a: np.fft.rfft2(a, shape)
        corr = lambda f_image, f_template: np.fft.irfft2(f_image * np.conj(f_template), shape)
        ones = fft(np.ones((th, tw)))
        inter = corr(fft(ren_mask.astype(np.float64)), fft(t_mask))
        covered = corr(fft(ren_mask.astype(np.float64)), ones)
        iou = inter / np.maximum(t_mask.sum() + covered - inter, 1.0)
        f_edges = fft(ren_edges.astype(np.float64))
        total = corr(f_edges, ones)
        var = corr(fft(ren_edges.astype(np.float64) ** 2), ones) - total ** 2 / (th * tw)
        norm = np.sqrt(np.maximum(var, 1e-3) * max(float((t_edge ** 2).sum()), 1e-3))
        ncc = np.clip(corr(f_edges, fft(t_edge)) / norm, -1.0, 1.0)
        score = .55 * iou + .45 * ncc
        # index -> window position in render pixels (negative positions wrap to the end)
        v = np.arange(shape[0])
        v = np.where(v < h, v, v - shape[0]).astype(np.float64)
        u = np.arange(shape[1])
        u = np.where(u < w, u, u - shape[1]).astype(np.float64)
        fy = z * (cy - v / h) - cy
        fx = z * (cx - u / w) - cx
        ok = ((v > -th) & (np.abs(fy) <= max_shift))[:, None] & ((u > -tw) & (np.abs(fx) <= max_shift))[None, :]
        score = np.where(ok, score, -2.0)
        row, col = np.unravel_index(int(np.argmax(score)), score.shape)
        if score[row, col] > best[0]:
            best = (float(score[row, col]), float(z), float(fx[col]), float(fy[row]))
    return best


def warp(image, frame, fill):
    """Preview of `image` recomposed with a shot.frame (the same mapping camera.reframe renders)."""
    from PIL import Image
    z, x, y = frame
    w, h = image.size
    cx, cy = 0.5, (camera.SAFE['top'] + camera.SAFE['bottom']) / 2
    matrix = (1 / z, 0, w * (cx - (cx + x) / z), 0, 1 / z, h * (cy - (cy + y) / z))
    return image.transform((w, h), Image.AFFINE, matrix, Image.BILINEAR, fillcolor=fill)


class _Target:
    """A reference prepared once for many camera tries."""

    REG = (90, 160)

    def __init__(self, ref_path, mask_path, size=FIT_SIZE):
        from PIL import Image
        if size[0] > size[1]:
            size = (size[1], size[0])
        self.size = size
        self.reg = self.REG if size[1] >= size[0] else self.REG[::-1]
        self.rgb = _fit(Image.open(ref_path).convert('RGB'), size)
        self.mask = _mask(self.rgb, mask_path)
        self.reg_mask = self._small(self.mask)
        self.reg_edges = _edges(self.rgb, self.reg)
        self.edges = _edges(self.rgb, size)
        self.colour = self._colour(self.rgb)

    def _small(self, mask):
        import numpy as np
        from PIL import Image
        return np.asarray(Image.fromarray((mask * 255).astype('uint8')).resize(self.reg, Image.BOX)) > 127

    @staticmethod
    def _colour(rgb):
        import numpy as np
        from PIL import Image
        return _lab(np.asarray(rgb.resize((9, 16), Image.BOX), dtype=np.float32))

    def similarity(self, rgb, mask) -> float:
        import numpy as np
        iou = float((mask & self.mask).sum()) / max(1, int((mask | self.mask).sum()))
        e = _edges(rgb, self.size)
        a, b = self.edges - self.edges.mean(), e - e.mean()
        ncc = float((a * b).sum() / max(1e-6, math.sqrt(float((a * a).sum()) * float((b * b).sum()))))
        colour = max(0.0, 1.0 - float(np.linalg.norm(self.colour - self._colour(rgb), axis=2).mean()) / 30.0)
        return .45 * iou + .35 * max(0.0, ncc) + .20 * colour

    def compose(self, render, zooms, base=(1.0, 0.0, 0.0)):
        """(similarity, frame) for a render made with `base`: register, then judge the recomposed picture."""
        import numpy as np
        from PIL import Image
        mask = _mask(render)
        _, z, x, y = register(self.reg_mask, self.reg_edges, self._small(mask), _edges(render, self.reg), zooms,
                              max_shift=2.0 if base == (1.0, 0.0, 0.0) else 0.25)
        fill = tuple(int(v) for v in _background(render))
        moved_mask = np.asarray(warp(Image.fromarray((mask * 255).astype('uint8')), (z, x, y), 0)) > 127
        score = self.similarity(warp(render, (z, x, y), fill), moved_mask)
        lo, hi = camera.FRAME_LIMITS[0]
        frame = (max(lo, min(hi, z * base[0])), max(-2.0, min(2.0, z * base[1] + x)),
                 max(-2.0, min(2.0, z * base[2] + y)))
        return score, frame


ZOOMS = (0.5, 0.64, 0.8, 1.0, 1.25, 1.55, 1.95, 2.45, 3.1, 4.0, 5.2)


# ------------------------------------------------------------------ camera fit
def _front_penalty(az) -> float:
    """Near-symmetric buildings look alike from front and back, and references are drawn from the front
    (az 0). A small penalty that grows towards the back breaks that tie without hiding a real back view."""
    return FRONT_PRIOR * (1 - math.cos(math.radians(az))) / 2


def fit_camera(render_row, shot, compare_row, az_span=180, progress=None):
    """Coarse-to-fine search over (az, el, lens). compare_row(row) -> fitness, larger is better.

    Several coarse winners are refined: symmetric buildings give look-alike views far apart.
    """
    seen = {}

    def score(az, el, lens):
        el = max(MIN_ELEVATION, min(camera.MAX_ELEVATION, el))
        key = (round(az, 1), round(el, 1), round(lens, 1))
        if key not in seen:
            seen[key] = compare_row(render_row(shot, *key)) - _front_penalty(key[0])
        return seen[key]

    def climb(start, steps):
        value, az, el, lens = start
        for step in steps:
            _, a0, e0, _ = value, az, el, lens
            for daz in (-step, 0, step):
                for de in (-step, 0, step):
                    s = score(a0 + daz, e0 + de, lens)
                    if s > value + 1e-9:
                        value, az, el = s, a0 + daz, max(MIN_ELEVATION, min(camera.MAX_ELEVATION, e0 + de))
        return value, az, el, lens

    base_az, base_el, base_lens = sum(shot['az']) / 2, sum(shot['el']) / 2, float(shot['lens'])
    coarse = [(score(base_az, base_el, base_lens), base_az, base_el, base_lens)]
    for az in range(-az_span, az_span, 30):
        for el in (-28, -8, 8, 22, 40, 64):
            for lens in (base_lens, 30.0):          # worm's-eye and dramatic views need a wide lens
                coarse.append((score(az, el, lens), float(az), float(el), lens))
    coarse.sort(key=lambda c: -c[0])
    starts = []
    for c in coarse:
        if all(abs((c[1] - d[1] + 180) % 360 - 180) >= 25 or abs(c[2] - d[2]) >= 20 for d in starts):
            starts.append(c)
        if len(starts) == 3:
            break
    best = max((climb(c, (12, 6)) for c in starts), key=lambda c: c[0])
    best = climb(best, (3, 1.5))
    for lens in (20, 28, 35, 50, 70, 85, 100, 135):
        s = score(best[1], best[2], lens)
        if s > best[0] + 1e-9:
            best = (s, best[1], best[2], float(lens))
    best = climb(best, (2,))
    # the coarse grid can miss a look-alike view: try the front/back and left/right twins of the winner
    for twin in (180 - best[1], -best[1]):
        twin = (twin + 180) % 360 - 180
        other = climb((score(twin, best[2], best[3]), twin, best[2], best[3]), (6, 3))
        if other[0] > best[0] + 1e-9:
            best = other
    return {'az': round(best[1], 1), 'el': round(best[2], 1), 'lens': round(best[3], 1),
            'fitness': round(best[0], 4), 'tried': len(seen)}


def _camera_row(compiled, shot, az, el, lens, frame=None):
    """A camera_yup row that frames the shot's subject from the given viewpoint (None if underground)."""
    points = [tuple(p) for p in shot['points']]
    pose = camera.solve(points, az, el, lens)
    if frame:
        pose = camera.reframe(pose, points, frame)
    if el < 0 and pose.loc[2] < doctor.FLOOR_Z + 0.2:
        return None
    centre, radius = camera.sphere(points)
    near, far = camera.clip(pose, max(radius, 8.0), centre)
    loc, quat = camera.pose_yup(pose)
    return [round(v, 6) for v in (*loc, *quat, pose.lens, near, far)]


def _ref_frame(shot) -> tuple[int, float]:
    """(frame index the reference is compared with, eased progress of the camera there)."""
    span = max(1, shot['f1'] - 1 - shot['f0'])
    frame = shot['f0'] + round(shot.get('ref_at', 0.5) * span)
    return frame, camera.smoothstep((frame - shot['f0']) / span)


def fit_shot(worker, compiled, shot, ref_path, mask_path) -> dict:
    """Viewpoint and composition of one reference. `worker` renders at FIT_SIZE (or its rotation)."""
    from PIL import Image
    target = _Target(ref_path, mask_path)
    frame_no, _ = _ref_frame(shot)
    frames = {}

    def render(row):
        return Image.open(io.BytesIO(worker.render_frame_png(frame_no, row))).convert('RGB')

    def fitness(row):
        if row is None:
            return -1.0
        score, frames[tuple(row)] = target.compose(render(row), ZOOMS)
        return score

    best = fit_camera(lambda s, az, el, lens: _camera_row(compiled, s, az, el, lens), shot, fitness)
    az, el, lens = best['az'], best['el'], best['lens']
    frame = frames.get(tuple(_camera_row(compiled, shot, az, el, lens) or ()), (1.0, 0.0, 0.0))

    # Trucking the camera changes perspective a little, and lens trades off against angle once the picture
    # is cropped: polish on real renders, correcting the composition after every move.
    def real(az_, el_, lens_, frame_):
        row = _camera_row(compiled, shot, az_, el_, lens_, frame_)
        if row is None:
            return -1.0, None
        image = render(row)
        return target.similarity(image, _mask(image)), image

    def corrected(az_, el_, lens_, frame_, zooms):
        value_, image_ = real(az_, el_, lens_, frame_)
        if image_ is None:
            return value_, frame_
        _, candidate = target.compose(image_, zooms, base=frame_)
        other, _ = real(az_, el_, lens_, candidate)
        return (other, candidate) if other > value_ else (value_, frame_)

    value, frame = corrected(az, el, lens, frame, (0.88, 0.94, 1.0, 1.06, 1.13))
    for step, ratio in ((8, 1.6), (4, 1.25), (2, 1.1)):
        for daz, de, k in ((-step, 0, 1), (step, 0, 1), (0, -step, 1), (0, step, 1), (0, 0, ratio), (0, 0, 1 / ratio)):
            el_ = max(MIN_ELEVATION, min(camera.MAX_ELEVATION, el + de))
            lens_ = max(18.0, min(135.0, lens * k))
            s, candidate = corrected(az + daz, el_, lens_, frame, (0.94, 1.0, 1.06))
            if s > value + 1e-4:
                value, az, el, lens, frame = s, az + daz, el_, lens_, candidate
    return {'az': round(az, 1), 'el': round(el, 1), 'lens': round(lens, 1), 'frame': [round(v, 3) for v in frame],
            'fitness': round(value, 4), 'tried': best['tried']}


def _fit_key(compiled, shot, ref_path, mask_path) -> str:
    """Everything a camera fit depends on; the film's own camera rows are left out on purpose."""
    scene = {k: v for k, v in compiled['render'].items() if k not in ('camera', 'camera_yup', 'shots')}
    data = [FIT_VERSION, scene, [list(p) for p in shot['points']], shot.get('hide'), _ref_frame(shot)[0]]
    digest = hashlib.sha256(json.dumps(data, sort_keys=True, default=str).encode())
    for path in (ref_path, mask_path):
        if Path(path).is_file():
            digest.update(Path(path).read_bytes())
    return digest.hexdigest()[:16]


def _fit_all(compiled, project, pairs, resolved, mask_of, cache_path, budget, progress=None):
    """(fits, pending shot ids). Finished fits are cached so a long search resumes on the next run."""
    try:
        cache = json.loads(cache_path.read_text(encoding='utf-8'))
    except (OSError, json.JSONDecodeError):
        cache = {}
    fits, todo, pending = {}, [], []
    for shot, ref_path in pairs:
        sid = shot['id']
        if resolved[sid].get('slide'):
            continue
        key = _fit_key(compiled, resolved[sid], ref_path, mask_of(ref_path))
        if cache.get(sid, {}).get('key') == key:
            fits[sid] = cache[sid]['fit']
        else:
            todo.append((sid, ref_path, key))
    if not todo:
        return fits, pending
    started, longest = time.monotonic(), 0.0
    w, h = compiled['meta']['size']
    size = FIT_SIZE if h >= w else FIT_SIZE[::-1]
    with three_film.ThreeFilmWorker(compiled, size=size, options={'fastPreview': True},
                                    assets_root=project) as worker:
        for i, (sid, ref_path, key) in enumerate(todo):
            if i and time.monotonic() - started + longest > budget:
                pending += [t[0] for t in todo[i:]]
                break
            t0 = time.monotonic()
            fits[sid] = fit_shot(worker, compiled, resolved[sid], ref_path, mask_of(ref_path))
            longest = max(longest, time.monotonic() - t0)
            cache[sid] = {'key': key, 'fit': fits[sid]}
            cache_path.write_text(json.dumps(cache, indent=1) + '\n', encoding='utf-8')
            if progress:
                progress(f'camera fit {sid}: {fits[sid]} ({time.monotonic() - t0:.0f} s)')
    return fits, pending


def _apply_cameras(project: Path, fits: dict, resolved: dict) -> None:
    """Write fitted viewpoints into film.json, keeping each shot's original camera sweep."""
    path = project / 'film.json'
    film = json.loads(path.read_text(encoding='utf-8'))
    for raw in film['shots']:
        fit = fits.get(raw['id'])
        if not fit or raw.get('slide'):
            continue
        _, az, el, _ = camera.GRAMMAR[raw['grammar']]
        _, e = _ref_frame(resolved[raw['id']])
        digits = 2 if fit.get('exact') else 1
        for key, default in (('az', az), ('el', el)):
            a, b = raw.get(key, default)
            raw[key] = [round(fit[key] - (b - a) * e, digits), round(fit[key] + (b - a) * (1 - e), digits)]
        raw['el'] = [max(MIN_ELEVATION, min(camera.MAX_ELEVATION, v)) for v in raw['el']]
        raw['lens'] = fit['lens']
        z, x, y = fit.get('frame') or (1.0, 0.0, 0.0)
        if fit.get('exact') or abs(z - 1) > .02 or abs(x) > .01 or abs(y) > .01:
            raw['frame'] = [z, x, y]
        else:
            raw.pop('frame', None)
    path.write_text(json.dumps(film, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')


# ------------------------------------------------------------------ feature regions
def _box(feature, size):
    """Pixel box of a feature's `box` [x0, y0, x1, y1] (fractions of the reference panel), else None."""
    raw = feature.get('box')
    if not (isinstance(raw, list) and len(raw) == 4
            and all(isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v <= 1 for v in raw)):
        return None
    w, h = size
    box = (round(raw[0] * w), round(raw[1] * h), round(raw[2] * w), round(raw[3] * h))
    return box if box[2] - box[0] >= 12 and box[3] - box[1] >= 12 else None


def region_score(ref_rgb, ren_rgb, box) -> float:
    """0..100: edge layout, edge amount and colour of one box, tolerant to a few pixels of misalignment."""
    import numpy as np
    from PIL import Image

    def describe(img):
        a = np.asarray(img.resize((96, 96), Image.BILINEAR), dtype=np.float32)
        gy, gx = np.gradient(a.mean(axis=2))
        mag = np.hypot(gx, gy)
        ang = np.minimum(((np.arctan2(gy, gx) % math.pi) / math.pi * 6).astype(int), 5)
        cells = []
        for r in range(3):
            for c in range(3):
                sl = (slice(r * 32, (r + 1) * 32), slice(c * 32, (c + 1) * 32))
                hist = np.bincount(ang[sl].ravel(), weights=np.where(mag[sl] > 6, mag[sl], 0).ravel(), minlength=6)
                cells.append((float((mag[sl] > 6).mean()), hist, _lab(a[sl]).reshape(-1, 3).mean(0)))
        return cells

    want = describe(ref_rgb.crop(box))
    step = max(3, round(.02 * ref_rgb.width))
    best = 0.0
    for dy in (-step, 0, step):
        for dx in (-step, 0, step):
            have = describe(ren_rgb.crop((box[0] + dx, box[1] + dy, box[2] + dx, box[3] + dy)))
            total = weight = 0.0
            for (ea, ha, ca), (eb, hb, cb) in zip(want, have):
                flat_a, flat_b = ea < .02, eb < .02
                struct = 1.0 if flat_a and flat_b else 0.0 if flat_a or flat_b else float(
                    ha @ hb / max(1e-6, np.linalg.norm(ha) * np.linalg.norm(hb)))
                detail = 1.0 if flat_a and flat_b else (min(ea, eb) + .01) / (max(ea, eb) + .01)
                colour = max(0.0, 1.0 - float(np.linalg.norm(ca - cb)) / 40.0)
                w = .1 + ea
                total += w * (.4 * struct + .3 * detail + .3 * colour)
                weight += w
            best = max(best, total / weight)
    return round(100 * best, 1)


def _crop_sheet(ref, ren, rows):
    """Side-by-side close-ups of every boxed feature: what a verdict should be based on."""
    from PIL import Image, ImageDraw
    cell = 360
    tiles = []
    for name, box, score in rows:
        pair = [img.crop(box) for img in (ref, ren)]
        k = min(cell / pair[0].width, cell / pair[0].height)
        size = (max(1, round(pair[0].width * k)), max(1, round(pair[0].height * k)))
        tile = Image.new('RGB', (cell * 2 + 8, size[1] + 24), (24, 24, 28))
        for i, img in enumerate(pair):
            tile.paste(img.resize(size, Image.LANCZOS), (i * (cell + 8), 24))
        ImageDraw.Draw(tile).text((8, 6), f'{name}   region={score}   (reference | render)', fill=(245, 240, 225))
        tiles.append(tile)
    sheet = Image.new('RGB', (cell * 2 + 8, sum(t.height + 8 for t in tiles) - 8), (60, 60, 66))
    y = 0
    for tile in tiles:
        sheet.paste(tile, (0, y))
        y += tile.height + 8
    return sheet


# ------------------------------------------------------------------ audit and gate
def region_bar(regions: dict) -> float:
    """Lowest box score a 'match' verdict may have in this shot.

    Box scores have no fixed scale: a graded photo scores lower everywhere than a studio render. So the bar
    stays at MIN_REGION until other boxes of the same shot show that a correct part can score much higher.
    """
    best = max(regions.values(), default=0.0)
    return max(MIN_REGION, min(MAX_REGION, best - REGION_SPREAD))


def audit(entry: dict | None, render_sha: str, max_excluded: float, regions: dict | None = None,
          min_region: float | None = None) -> dict:
    """Weighted feature fidelity of one shot. Stale or unknown verdicts count as unverified."""
    if min_region is None:
        min_region = region_bar(regions or {})
    features = (entry or {}).get('features') or []
    open_items, problems, total, excluded, gained = [], [], 0.0, 0.0, 0.0
    ref_errors, unjudged = [], 0
    for feat in features:
        name = str(feat.get('name') or feat.get('id') or '?')
        weight = feat.get('weight', 1)
        if not isinstance(weight, (int, float)) or not math.isfinite(weight) or weight <= 0:
            problems.append(f'{name}: weight must be a positive number')
            continue
        status, note = feat.get('status', 'unverified'), str(feat.get('note') or '').strip()
        total += weight
        if status == 'ref_error':
            if len(note) >= 10:
                excluded += weight
                ref_errors.append({'name': name, 'note': note})
                continue
            problems.append(f'{name}: ref_error needs a note saying why the reference is illogical')
            status = 'unverified'
        if status not in STATUS_VALUE:
            problems.append(f'{name}: unknown status {status!r}')
            status = 'unverified'
        if status != 'unverified' and feat.get('render_sha') != render_sha:
            status = 'unverified'                                       # judged on an older render
        unjudged += status == 'unverified'
        if regions is not None:
            score = regions.get(name)
            if score is None and feat.get('critical'):
                problems.append(f'{name}: critical feature needs "box": [x0, y0, x1, y1] on the reference panel')
            elif score is not None and status == 'match' and score < min_region:
                status = 'partial'
                problems.append(f'{name}: judged "match" but its box scores {score} < {min_region:g}; '
                                'compare the close-up in the crops sheet and fix the model or the framing')
        gained += weight * STATUS_VALUE[status]
        if status != 'match':
            open_items.append({'name': name, 'status': status, 'weight': weight,
                               'critical': bool(feat.get('critical')), 'note': note})
    if len(features) < MIN_FEATURES:
        problems.append(f'inventory has {len(features)} feature(s); list at least {MIN_FEATURES} visible in the reference')
    share = excluded / total if total else 0.0
    if share > max_excluded + 1e-9:
        problems.append(f'ref_error covers {share:.0%} of the weight (limit {max_excluded:.0%})')
    fidelity = 100.0 * gained / (total - excluded) if total > excluded else 0.0
    open_items.sort(key=lambda f: (not f['critical'], -f['weight']))
    return {'fidelity': round(fidelity, 1), 'excluded_pct': round(100 * share, 1),
            'open': open_items, 'problems': problems, 'ref_errors': ref_errors, 'unjudged': unjudged}


def _load_checklist(path: Path, shot_ids) -> dict:
    if path.is_file():
        try:
            data = json.loads(path.read_text(encoding='utf-8'))
        except json.JSONDecodeError as exc:
            raise ValueError(f'{path} is not valid JSON: {exc}') from None
    else:
        data = {'shots': {}}
    added = [sid for sid in shot_ids if sid not in data.setdefault('shots', {})]
    for sid in added:
        data['shots'][sid] = {'features': []}
    if added:
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    return data


def lock_inventory(path: Path, checklist: dict) -> dict[str, list[str]]:
    """Once a shot has a full feature list it may grow, but not be trimmed or downgraded to pass."""
    try:
        lock = json.loads(path.read_text(encoding='utf-8'))
    except FileNotFoundError:
        lock = {}
    except json.JSONDecodeError as exc:
        raise ValueError(f'{path} is not valid JSON: {exc}') from None
    before = json.dumps(lock, sort_keys=True)
    problems = {}
    for sid, entry in checklist['shots'].items():
        now = {str(f.get('name') or f.get('id') or '?'): f for f in entry.get('features') or []}
        kept = lock.get(sid)
        if kept is None and len(now) < MIN_FEATURES:
            continue
        kept = lock.setdefault(sid, {})
        for name, old in kept.items():
            f = now.get(name)
            weight = f.get('weight', 1) if f else 0
            if f is None:
                problems.setdefault(sid, []).append(f'{name}: removed from the locked inventory')
            elif (old['critical'] and not f.get('critical')) or (
                    isinstance(weight, (int, float)) and weight < old['weight']):
                problems.setdefault(sid, []).append(f'{name}: weight or critical flag lowered after locking')
        for name, f in now.items():
            weight = f.get('weight', 1)
            if name not in kept and isinstance(weight, (int, float)):
                kept[name] = {'weight': weight, 'critical': bool(f.get('critical'))}
    if json.dumps(lock, sort_keys=True) != before:
        path.write_text(json.dumps(lock, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
    return problems


def _verdict(history: list[dict]) -> bool:
    """True when the last STALL_RUNS judged renders failed to beat the best result before them.

    A render nobody has judged yet has no fidelity (verdicts expire with the render): it is not an attempt.
    """
    history = [h for h in history if h.get('judged', True)]
    if len(history) <= STALL_RUNS:
        return False
    old, new = history[:-STALL_RUNS], history[-STALL_RUNS:]
    return all(max(h[k] for h in new) <= max(h[k] for h in old) + .5 for k in ('fidelity', 'score'))


# ------------------------------------------------------------------ sheet
def next_step(project: Path) -> str | None:
    """The single next action of the reference workflow, or None (no references, or a current PASS)."""
    project = Path(project)
    refs_dir = project / 'assets' / 'refs'
    refs = _discover_refs(refs_dir) if refs_dir.is_dir() else []
    if not refs:
        return None
    cmd, at = 'python3 -m mograph.film', str(project)
    changed = lambda *paths: max((p.stat().st_mtime for p in paths if p.is_file()), default=0.0)
    points_path = refs_dir / ref_pose.POINTS_FILE
    solved = project / 'build' / 'ref_points' / 'ref_points_report.json'
    points = ref_pose.load_points(points_path)
    report_path = project / 'build' / 'ref_diff' / 'ref_vs_render_report.json'
    if not any(points.values()) and not report_path.is_file():
        if not points_path.is_file():
            return ('put one block per visible object in world.blocks (rough sizes are fine, they get solved), '
                    f'then run: {cmd} ref-points {at}')
        return (f'open build/ref_points/grid_<shot>.jpg and mark 8+ corners per shot in {points_path}, '
                f'then run: {cmd} ref-points {at}')
    if any(points.values()):
        if not solved.is_file() or changed(points_path) > changed(solved):
            return f'solve the marked points — run: {cmd} ref-points {at} --apply'
        # a camera that was written but misses is judged by match-refs; only a missing camera stops here
        if json.loads(solved.read_text(encoding='utf-8')).get('unwritten'):
            return (f'fix the points listed in {solved} (look at overlay_<shot>.jpg), then run: '
                    f'{cmd} ref-points {at} --apply')
    if not report_path.is_file():
        return f'compare the render with the references — run: {cmd} match-refs {at} --fit-camera --apply'
    inputs = [project / 'film.json', refs_dir / CHECKLIST, *refs]
    if changed(*inputs) > changed(report_path):
        return f'something changed since the last comparison — run: {cmd} match-refs {at}'
    report = json.loads(report_path.read_text(encoding='utf-8'))
    if report.get('status') == 'PASS':
        return None
    blockers = report.get('blockers') or []
    first = f' First blocker: {blockers[0]}' if blockers else ''
    return f'{report.get("next", "")} Report: {report_path}.{first}'


def _pair_sheet(ref, ren, metrics, title):
    from PIL import Image, ImageDraw
    w, h = ref.size
    diff = Image.blend(ref, ren, .5)
    draw = ImageDraw.Draw(diff)
    for i, cell in enumerate(metrics['hotspots'], 1):
        box = _cell_in_image(cell['col'], cell['row'], metrics['render_box'], ren.size)
        box[2], box[3] = max(box[2], box[0] + 1), max(box[3], box[1] + 1)
        draw.rectangle(box, outline=(230, 40, 40), width=3)
        draw.text((box[0] + 5, box[1] + 4), str(i), fill=(230, 40, 40))
    canvas = Image.new('RGB', (w * 3 + 16, h + 44), (24, 24, 28))
    text = ImageDraw.Draw(canvas)
    for i, (label, img) in enumerate((('REFERENCE', ref), ('RENDER', ren), ('OVERLAY + HOTSPOTS', diff))):
        canvas.paste(img, (i * (w + 8), 44))
        text.text((i * (w + 8) + 12, 14), label, fill=(245, 240, 225))
    text.text((12, 30), title, fill=(180, 235, 210))
    return canvas


# ------------------------------------------------------------------ one loop iteration
def build_match_refs(project: Path, refs_dir: Path | None = None, explicit_map: dict | None = None,
                     out_dir: Path | None = None, fit: bool = False, apply: bool = False,
                     min_fidelity: float = 90.0, min_score: float = 65.0, max_excluded: float = 0.10,
                     min_region: float | None = None, fit_budget: float = FIT_BUDGET, progress=None) -> dict:
    from PIL import Image

    project = Path(project).resolve()
    refs_dir = Path(refs_dir) if refs_dir else project / 'assets' / 'refs'
    out = Path(out_dir).resolve() if out_dir else project / 'build' / 'ref_diff'
    out.mkdir(parents=True, exist_ok=True)

    compiled = compiler.compile_project(project)
    pairs, unused = _resolve_pairs(compiled['render']['shots'], refs_dir, explicit_map or {})
    if not pairs:
        raise ValueError('No reference images matched to shots. Pass --refs <dir> or --map shot_id=path.')
    # Film, not the raw JSON: shots may target blocks, whose targets only exist after expansion
    resolved = {s['id']: s for s in compiler.Film(compiler.read(project), compiler.timing.load_words(project)).shots}
    w, h = compiled['meta']['size']
    size = (540, 960) if h >= w else (960, 540)
    at = {shot['id']: _ref_frame(resolved[shot['id']])[0] for shot, _ in pairs}

    def mask_of(path):
        return path.with_name(path.stem + '.mask.png')

    def open_ref(path):
        return _fit(Image.open(path).convert('RGB'), size)

    # marked points (refs/points.json) give the camera directly and say where the model is off
    marked = ref_pose.load_points((refs_dir.parent if refs_dir.is_file() else refs_dir) / ref_pose.POINTS_FILE)
    by_points = {shot['id']: ref_pose.shot_fit(compiled, shot['id'], ref_path, marked[shot['id']])
                 for shot, ref_path in pairs
                 if marked.get(shot['id']) and not resolved[shot['id']].get('slide')}

    fits, pending = {}, []
    if fit:
        # a point camera that cannot be trusted falls back to the silhouette search
        trusted = {sid for sid, f in by_points.items() if f['usable']}
        fits, pending = _fit_all(compiled, project, [p for p in pairs if p[0]['id'] not in trusted], resolved,
                                 mask_of, out / 'fit_cache.json', fit_budget, progress)
        fits.update({sid: by_points[sid] for sid in trusted})
        if apply and fits:
            ref_pose.retarget(project, {sid: f['boxes'] for sid, f in fits.items() if f.get('boxes')})
            _apply_cameras(project, fits, resolved)
            compiled = compiler.compile_project(project)

    checklist_path = (refs_dir.parent if refs_dir.is_file() else refs_dir) / CHECKLIST
    checklist_path.parent.mkdir(parents=True, exist_ok=True)
    checklist = _load_checklist(checklist_path, [s['id'] for s, _ in pairs])

    trimmed = lock_inventory(checklist_path.with_name('inventory.lock.json'), checklist)

    report_pairs, sheets = [], []
    # supersampled like the final render, so the agent judges the look it will deliver
    with three_film.ThreeFilmWorker(compiled, size=size, assets_root=project, options={'samples': 8}) as worker:
        for shot, ref_path in pairs:
            sid = shot['id']
            subject = resolved[sid]
            if fits.get(sid, {}).get('boxes'):                   # close-up fitted around its own box
                lo, hi = fits[sid]['boxes'][0]
                subject = dict(subject, points=[(x, y, z) for x in (lo[0], hi[0]) for y in (lo[1], hi[1])
                                                for z in (lo[2], hi[2])])
            row = _camera_row(compiled, subject, **{k: fits[sid][k] for k in ('az', 'el', 'lens', 'frame')}) \
                if sid in fits and not apply else None
            png = worker.render_frame_png(at[sid], row)
            sha = hashlib.sha256(png).hexdigest()[:12]
            ren = Image.open(io.BytesIO(png)).convert('RGB')
            ren.save(out / f'render_{sid}.png')
            ref = open_ref(ref_path)
            metrics = compare(ref, ren, mask_of(ref_path))
            boxed = []
            for feat in checklist['shots'][sid].get('features') or []:
                box = _box(feat, size)
                if box:
                    name = str(feat.get('name') or feat.get('id') or '?')
                    boxed.append((name, box, region_score(ref, ren, box)))
            regions = {name: score for name, _, score in boxed}
            bar = region_bar(regions) if min_region is None else min_region
            result = audit(checklist['shots'][sid], sha, max_excluded, regions=regions, min_region=bar)
            result['problems'] += trimmed.get(sid, [])
            crops = None
            if boxed:
                crops = out / f'crops_{sid}.jpg'
                _crop_sheet(ref, ren, boxed).save(crops, quality=92)
            sheet = _pair_sheet(ref, ren, metrics,
                                f'{sid} f{at[sid]} score={metrics["score"]} fidelity={result["fidelity"]} sha={sha}')
            sheet.save(out / f'pair_{sid}.jpg', quality=92)
            sheets.append(sheet)
            report_pairs.append({'shot_id': sid, 'frame': at[sid], 'ref_file': str(ref_path), 'render_sha': sha,
                                 'pair_image': str(out / f'pair_{sid}.jpg'), 'metrics': metrics, 'audit': result,
                                 'regions': regions, 'region_bar': round(bar, 1),
                                 **({'crops_image': str(crops)} if crops else {}),
                                 **({'camera_fit': fits[sid]} if sid in fits else {})})

    gap = 12
    master = Image.new('RGB', (sheets[0].width, sum(s.height + gap for s in sheets) - gap), (16, 16, 20))
    for i, sheet in enumerate(sheets):
        master.paste(sheet, (0, i * (sheets[0].height + gap)))
    master.save(out / 'ref_vs_render_sheet.jpg', quality=90)

    arch = doctor.Report()
    doctor.check_architecture(arch, compiler.read(project))
    arch_errors = [f'{f["id"]} {f["where"]}: {f["message"]}' for f in arch.findings if f['level'] == 'error']

    blockers = []
    for p in report_pairs:
        sid, a, m = p['shot_id'], p['audit'], p['metrics']
        blockers += [f'{sid}: {x}' for x in a['problems']]
        if a['fidelity'] < min_fidelity:
            blockers.append(f'{sid}: feature fidelity {a["fidelity"]} < {min_fidelity:g}')
        blockers += [f'{sid}: critical feature not matched: {f["name"]} ({f["status"]})' for f in a['open'] if f['critical']]
        blockers += [f'{sid}: {name} coloured parts of the reference are missing from the render '
                     f'(found {v:.0%}){_accent_hint(name, sid)}'
                     for name, v in m['accents'].items() if v < MIN_ACCENT_RECALL]
        if m['score'] < min_score:
            blockers.append(f'{sid}: pixel score {m["score"]} < {min_score:g}')
    blockers += [f'{sid}: model is {f["rms_px"]} px off the marked points - ' + '; '.join(f['misses'])
                 for sid, f in by_points.items() if f['misses']]
    blockers += [f'reference not used by any shot: {p.name}' for p in unused]
    blockers += arch_errors
    guessed = [] if explicit_map else _guessed_pairs(pairs)
    if guessed:
        blockers.append('references were paired by file order only (' + ', '.join(guessed) + '): look at each '
                        'image, then rename it to its shot id (e.g. S01.png) or pass --map S01=path,...')
    if pending:
        blockers.append(f'camera fit not finished for {", ".join(pending)}: run the same command again')
    if fits and not apply:
        blockers.append('pairs show the fitted camera, film.json does not use it yet: rerun with --apply')

    history_path = out / 'history.json'
    try:
        history = json.loads(history_path.read_text(encoding='utf-8'))
    except (OSError, json.JSONDecodeError):
        history = []
    state = hashlib.sha256(json.dumps([[p['render_sha'] for p in report_pairs], checklist],
                                      sort_keys=True).encode()).hexdigest()[:12]
    render_state = hashlib.sha256(' '.join(p['render_sha'] for p in report_pairs).encode()).hexdigest()[:12]
    entry = {'state': state, 'render': render_state,
             'judged': all(p['audit']['unjudged'] == 0 and checklist['shots'][p['shot_id']].get('features')
                           for p in report_pairs),
             'fidelity': min(p['audit']['fidelity'] for p in report_pairs),
             'score': min(p['metrics']['score'] for p in report_pairs)}
    entry['judged'] = bool(entry['judged'])
    if not history or history[-1]['state'] != state:      # re-running unchanged work is not an iteration
        if history and history[-1].get('render') == render_state:
            history[-1] = entry                           # same model, new verdicts: still one attempt
        else:
            history.append(entry)
        history_path.write_text(json.dumps(history, indent=1) + '\n', encoding='utf-8')
    status = 'PASS' if not blockers else 'STALLED' if _verdict(history) else 'REVISE'

    report = {
        'project': project.name, 'status': status, 'iteration': len(history),
        'sheet': str(out / 'ref_vs_render_sheet.jpg'), 'checklist': str(checklist_path),
        'pairs': report_pairs, 'blockers': blockers, 'pending_fit': pending,
        'ref_errors': [{'shot_id': p['shot_id'], **e} for p in report_pairs for e in p['audit']['ref_errors']],
        'next': {'PASS': 'Show the sheet to the user, and list every ref_error: those parts differ on purpose.',
                 'STALLED': f'No progress in {STALL_RUNS} iterations: stop and show the user the sheet and blockers.',
                 'REVISE': 'Open each pair image (and crops image). In the checklist, list the reference features '
                           'with a box [x0,y0,x1,y1] (fractions of the REFERENCE panel) and set status '
                           '(match / partial / missing / ref_error) with render_sha from this report. '
                           'Fix film.json world.blocks for everything not matched, then run match-refs again.'}[status],
    }
    (out / 'ref_vs_render_report.json').write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
    return report
