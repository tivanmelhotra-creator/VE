"""Elevation analysis (FRONT / RIGHT / BACK / LEFT): plinth, towers, floor grid, setbacks, roof,
spans and their supports. Every number is in the view's work pixels, y growing downwards."""
from __future__ import annotations

from dataclasses import dataclass, field

import cv2
import numpy as np

from . import segment as S
from .signal1d import autocorr_pitch, merge_runs, runs
from .view import View


@dataclass
class Tower:
    x0: int
    x1: int
    base: int                                   # ground line
    roof: int                                   # top of the roof slab
    pitch: float
    slabs: list = field(default_factory=list)   # (y0, y1) bands, top to bottom
    edges: list = field(default_factory=list)   # (x0, x1) of each floor, top to bottom

    def floors(self) -> list[tuple[int, int, int, int]]:
        """(y_top, y_bottom, x0, x1) of each storey, ground floor first."""
        lines = [*self.slabs, (self.base, self.base)]
        out = [(a[1], b[0], *self.edges[i]) for i, (a, b) in enumerate(zip(lines, lines[1:]))]
        return out[::-1]


@dataclass
class Elevation:
    view: View
    cx: float                                   # horizontal centre of the model
    ground: int
    top: int                                    # highest opaque row
    plinth: tuple | None                        # (x0, y0, x1, y1)
    towers: list = field(default_factory=list)
    penthouses: list = field(default_factory=list)   # dicts {box, tower}
    railings: list = field(default_factory=list)     # dicts {box, posts, tower}
    spans: list = field(default_factory=list)        # dicts {box, kind}
    cradles: list = field(default_factory=list)      # dicts {box, side, tower, poly}
    bearings: list = field(default_factory=list)     # dicts {box, side, tower}
    links: list = field(default_factory=list)        # low connectors between towers {box}
    setbacks: list = field(default_factory=list)     # stepped-back shoulders {box, side, tower}


def _extent(row: np.ndarray) -> tuple[int, int]:
    idx = np.flatnonzero(row)
    return (int(idx[0]), int(idx[-1]) + 1) if len(idx) else (0, 0)


def find_plinth(v: View) -> tuple[int, tuple | None]:
    """Ground line and the base slab: a solid band at the bottom that is wider than the building."""
    fg = v.fg
    rows = np.flatnonzero(fg.sum(axis=1) > 0.03 * fg.shape[1])
    top, bottom = int(rows[0]), int(rows[-1])
    h = bottom - top
    ext = np.array([_extent(fg[y]) for y in range(fg.shape[0])])
    width = ext[:, 1] - ext[:, 0]
    wp = float(np.percentile(width[bottom - int(0.06 * h):bottom + 1], 80))
    fill = fg.sum(axis=1) / np.maximum(width, 1)
    y = bottom
    while y > bottom - 0.3 * h and not (width[y] >= 0.95 * wp and fill[y] > 0.9):
        y -= 1                                   # skip the ragged contact line
    start = y
    misses = 0
    while y > bottom - 0.3 * h and misses <= 3:
        misses = 0 if (width[y] >= 0.95 * wp and fill[y] > 0.9) else misses + 1
        y -= 1
    ground = y + misses
    above = width[max(top, ground - int(0.2 * h)):max(top + 1, ground - int(0.02 * h))]
    if start - ground < 0.012 * h or ground <= bottom - 0.28 * h or (len(above) and np.median(above) > 0.93 * wp):
        return bottom, None
    x0 = int(np.median(ext[ground + 4:start + 1, 0]))
    x1 = int(np.median(ext[ground + 4:start + 1, 1]))
    x0, x1 = sharp_ends(v, ground, start + 1, x0, x1)
    return ground, (x0, ground, x1, start + 1)


def sharp_ends(v: View, y0: int, y1: int, x0: int, x1: int) -> tuple[int, int]:
    """Snap the ends of a base slab to its outermost crisp vertical edges.

    A cast shadow widens the silhouette but fades out softly; the slab itself ends in a step.
    """
    m = max(2, (y1 - y0) // 6)
    lum = cv2.GaussianBlur(v.lab[y0 + m:y1 - m, :, 0], (3, 3), 0)
    if lum.shape[0] < 4:
        return x0, x1
    strength = np.median(np.abs(cv2.Sobel(lum, cv2.CV_32F, 1, 0)) / 8.0, axis=0)
    reach = max(8, int(0.09 * (x1 - x0)))

    def snap(lo: int, hi: int, outer_first: int, fallback: int) -> int:
        lo, hi = max(lo, 1), min(hi, len(strength) - 1)
        if hi - lo < 3:
            return fallback
        window = strength[lo:hi]
        if window.max() < 1.5:
            return fallback
        strong = np.flatnonzero(window >= max(1.5, 0.55 * window.max())) + lo
        edge = int(strong[0] if outer_first > 0 else strong[-1])
        span = strength[edge:edge + 6] if outer_first > 0 else strength[max(edge - 5, 0):edge + 1]
        offset = int(np.argmax(span))
        return edge + offset if outer_first > 0 else max(edge - 5, 0) + offset + 1

    return snap(x0 - 6, x0 + reach, 1, x0), snap(x1 - reach, x1 + 6, -1, x1)


def find_tower_columns(v: View, ground: int, top: int) -> list[tuple[int, int]]:
    body = (v.opaque & (v.mat != S.WATER))[top:ground]
    fill = body.mean(axis=0)
    spans = merge_runs(runs(fill > 0.5), 0.012 * v.fg.shape[1])
    widest = max((b - a for a, b in spans), default=0)
    return [(a, b) for a, b in spans if b - a > max(0.25 * widest, 0.04 * (ground - top))]


def _fit_lattice(centres: np.ndarray, weights: np.ndarray, pitch: float) -> tuple[float, float]:
    """Best (phase, pitch) such that slab centres sit at phase - k*pitch."""
    best = (-1.0, float(centres.max()), pitch)
    for p in np.linspace(0.93 * pitch, 1.07 * pitch, 29):
        for c in centres:
            r = (c - centres) / p
            err = np.abs(r - np.round(r)) * p
            score = float(np.sum(weights * np.clip(1.0 - err / (0.12 * p), 0, None)))
            if score > best[0]:
                best = (score, float(c), float(p))
    _, phase, p = best
    k = np.round((phase - centres) / p)
    inl = np.abs(phase - k * p - centres) < 0.12 * p
    if inl.sum() >= 3 and np.ptp(k[inl]) >= 2:
        slope, inter = np.polyfit(k[inl], centres[inl], 1, w=weights[inl])
        phase, p = float(inter), float(-slope)
    return phase, p


def _slab_bands(v: View, x0: int, x1: int, top: int, ground: int,
                pitch_hint: float = 0.0) -> tuple[list[tuple[int, int]], float]:
    """Floor slabs: horizontal concrete bands that sit on one periodic storey lattice.

    Fitting the lattice rejects off-grid bands (railing top rails, parapet caps, window heads) and
    restores slabs hidden behind louvers or balconies.
    """
    inset = int(0.06 * (x1 - x0))
    frac = ((v.mat == S.CONCRETE) & v.fg)[:, x0 + inset:x1 - inset].mean(axis=1)
    solid = v.opaque[:, x0 + inset:x1 - inset].mean(axis=1)
    h = ground - top
    upper = ground - int(0.22 * h)              # the ground floor breaks the rhythm
    pitch = pitch_hint or autocorr_pitch(frac[top:upper], int(0.05 * h), int(0.3 * h)) or h / 8.0
    high = float(np.percentile(frac[top + int(0.15 * h):ground], 95))
    level = max(0.5, 0.72 * high)
    cand = []
    for a, b in merge_runs(runs(frac[top:ground] > level), 3):
        if b - a >= max(2, 0.04 * pitch) and b - a <= 0.5 * pitch:
            cand.append((a + top, b + top))
    if len(cand) < 3:
        return cand, float(pitch)
    centres = np.array([(a + b) / 2 for a, b in cand])
    weights = np.array([float(frac[a:b].mean()) for a, b in cand])
    phase, pitch = _fit_lattice(centres, weights, float(pitch))
    thick = float(np.median([b - a for a, b in cand]))

    def slab_at(y: float) -> tuple[int, int] | None:
        win = 0.14 * pitch
        near = [(a, b) for a, b in cand if abs((a + b) / 2 - y) <= win]
        if near:
            return min(near, key=lambda c: abs((c[0] + c[1]) / 2 - y))
        lo, hi = max(int(y - win), 0), min(int(y + win) + 1, ground)
        if hi <= lo:
            return None
        peak = lo + int(np.argmax(frac[lo:hi]))
        if frac[peak] < 0.45:
            return None
        return int(peak - thick / 2), int(peak + thick / 2) + 1

    k_lo = int(np.ceil((phase - (ground - 0.6 * pitch)) / pitch))
    k_hi = int(np.floor((phase - (top - 0.1 * pitch)) / pitch))
    bands: list[tuple[int, int]] = []
    misses = 0
    for k in range(k_lo, k_hi + 1):             # bottom to top
        y = phase - k * pitch
        band = slab_at(y)
        # a storey (not sky, not a see-through railing) must stand under every slab
        below = solid[int(y + 0.2 * pitch):min(int(y + 0.8 * pitch), ground)]
        if band is None or (len(below) and below.mean() < 0.6):
            misses += 1
            if misses >= 2 and bands:
                break
            continue
        misses = 0
        bands.append(band)
    return bands[::-1], float(pitch)


def _run_from(row: np.ndarray, start: int, step: int, gap: int) -> int:
    """Walk from `start` while `row` stays set (tolerating short gaps); return the last set index."""
    i = last = start
    miss = 0
    while 0 <= i < len(row) and miss <= gap:
        if row[i]:
            last, miss = i, 0
        else:
            miss += 1
        i += step
    return last


def analyse_tower(v: View, x0: int, x1: int, top: int, ground: int, pitch_hint: float = 0.0) -> Tower | None:
    bands, pitch = _slab_bands(v, x0, x1, top, ground, pitch_hint)
    if not bands:
        return None
    width = x1 - x0
    # slabs are concrete (louvers may cross them); a dark slot marks a real step or gap
    body = np.isin(v.mat, (S.CONCRETE, S.WOOD)) & v.fg
    centre = (x0 + x1) // 2
    pad = int(0.1 * width)
    edges = []
    for a, b in bands:
        row = body[a:b].mean(axis=0) > 0.5
        row = cv2.morphologyEx(row.astype(np.uint8)[None, :], cv2.MORPH_CLOSE, np.ones((1, 5), np.uint8))[0] > 0
        gap = max(3, int(0.06 * pitch))
        left = _run_from(row, centre, -1, gap)
        right = _run_from(row, centre, 1, gap) + 1
        edges.append((max(left, x0 - pad), min(right, x1 + pad)))
    typical0 = int(np.median([e[0] for e in edges]))
    typical1 = int(np.median([e[1] for e in edges]))
    tol = 0.18 * pitch
    edges = [(typical0 if abs(a - typical0) < tol else a, typical1 if abs(b - typical1) < tol else b)
             for a, b in edges]
    return Tower(typical0, typical1, ground, bands[0][0], pitch, bands, edges)


def _roof_heights(v: View, xa: int, xb: int, roof: int, p: float) -> np.ndarray:
    """Per column: top of whatever is connected to the roof line (translucent matter included).

    The topmost pixel of the connected silhouette is used, so faint patches inside a pale wall or a
    door cannot cut a volume in two.
    """
    y0 = max(0, roof - int(2.5 * p))
    above = (v.fg & (v.mat != S.WATER))[y0:roof, xa:xb].astype(np.uint8)
    above = cv2.morphologyEx(above, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8), borderType=cv2.BORDER_REPLICATE)
    _, labels = cv2.connectedComponents(above, connectivity=8)
    seeds = np.unique(labels[-(int(0.14 * p) + 1):])
    solid = np.isin(labels, seeds[seeds > 0])
    return np.where(solid.any(axis=0), solid.shape[0] - np.argmax(solid, axis=0), 0).astype(np.float64)


def find_roof(v: View, tower: Tower, index: int) -> tuple[list[dict], dict | None]:
    """Rooftop volumes and, separately, the thin/translucent railing around the roof.

    A railing has one low, constant height. Anything that rises clearly above that datum is a
    volume, and its width is measured there, so glass standing in front of or beside it can
    never widen it. Opacity is not used: pale concrete can be as faint as tinted glass.
    """
    p = tower.pitch
    x0, x1 = tower.edges[0]
    xa, xb = max(0, x0 - int(0.15 * p)), min(v.fg.shape[1], x1 + int(0.15 * p))
    y1 = tower.roof
    heights = _roof_heights(v, xa, xb, y1, p)
    low = heights[(heights > 0.12 * p) & (heights < 0.9 * p)]
    datum = float(np.percentile(low, 70)) if len(low) > 0.08 * (xb - xa) else 0.0
    threshold = max(0.45 * p, 1.2 * datum + 0.04 * p)
    volumes: list[dict] = []
    taken = np.zeros(xb - xa, bool)
    for a, b in merge_runs(runs(heights > threshold), 0.06 * p):
        if b - a < 0.35 * p:
            continue
        part = heights[a:b]
        flat = float(np.percentile(part[part > threshold], 60))
        core = runs(part > 0.88 * flat)
        ca, cb = max(core, key=lambda r: r[1] - r[0])
        if cb - ca < 0.35 * p:
            continue
        rows = int(y1 - flat)
        fill = v.fg[rows + 2:y1, xa + a + ca:xa + a + cb].mean()
        if fill < 0.8:                           # a frame or antenna, not a volume
            continue
        volumes.append({'box': (xa + a + ca, rows, xa + a + cb, y1), 'tower': index})
        taken[max(0, a + ca - 3):a + cb + 3] = True

    rail = None
    free = ~taken
    is_rail = free & (heights > 0.12 * p) & (heights <= threshold)
    if datum and is_rail.sum() > 0.3 * max(free.sum(), 1):
        cols = np.flatnonzero(is_rail) + xa
        a, b = max(int(cols.min()), x0), min(int(cols.max()) + 1, x1)
        ry = int(y1 - datum)
        band = v.delta[ry + int(0.2 * datum):y1 - int(0.2 * datum), a:b]
        profile = np.median(band, axis=0) if band.size else np.zeros(1)
        base = cv2.medianBlur(np.float32(profile)[None, :], 5)[0]
        posts = [a + int((s + e) / 2) for s, e in runs(profile - base > 4.0)]
        rail = {'box': (a, ry, b, y1), 'posts': posts, 'tower': index}
    return volumes, rail


def find_spans(el: Elevation) -> None:
    """Bridges / pools between neighbouring towers, and low connectors at their feet."""
    v = el.view
    for i, (left, right) in enumerate(zip(el.towers, el.towers[1:])):
        gx0 = max(e[1] for e in left.edges[-max(1, len(left.edges) // 2):])
        gx1 = min(e[0] for e in right.edges[-max(1, len(right.edges) // 2):])
        if gx1 - gx0 < 0.3 * left.pitch:
            continue
        inner = slice(gx0 + int(0.2 * (gx1 - gx0)), gx1 - int(0.2 * (gx1 - gx0)))
        cover = v.fg[el.top - 2:el.ground, inner].mean(axis=1) > 0.65
        bands = [(a + el.top - 2, b + el.top - 2) for a, b in merge_runs(runs(cover), 0.1 * left.pitch)]
        height = el.ground - min(left.roof, right.roof)
        for a, b in bands:
            if b - a < 0.15 * left.pitch:
                continue
            if b >= el.ground - 0.3 * left.pitch and b - a < 0.35 * height:
                cols = np.flatnonzero(v.fg[a:b, gx0:gx1].mean(axis=0) > 0.6) + gx0
                if len(cols):
                    el.links.append({'box': (int(cols[0]), a, int(cols[-1]) + 1, el.ground), 'gap': i})
                continue
            water = v.mat[a:b] == S.WATER
            if water[:, gx0:gx1].mean() > 0.2:
                # the tank runs on behind its end supports, so measure water from tower to tower
                cl, cr = (left.x0 + left.x1) // 2, (right.x0 + right.x1) // 2
                cols = np.flatnonzero(water[:, cl:cr].mean(axis=0) > 0.12) + cl
                box, kind = (int(cols[0]), a, int(cols[-1]) + 1, b), 'pool'
                wet = np.flatnonzero(water[:, box[0]:box[2]].mean(axis=1) > 0.5)
                level = a + int(wet[0]) if len(wet) else None
            else:
                box, kind, level = (gx0, a, gx1, b), 'bridge', None
            el.spans.append({'box': box, 'kind': kind, 'gap': i, 'clear': (gx0, gx1), 'level': level})


def find_supports(el: Elevation) -> None:
    """Concrete cradle at each end of a span and the mechanical bearing under it."""
    v = el.view
    for span in el.spans:
        _, sy0, _, sy1 = span['box']
        sx0, sx1 = span['clear']
        ends = []
        for side, ti, xin, sign in (('left', span['gap'], sx0, -1), ('right', span['gap'] + 1, sx1, 1)):
            found = _setback(el, side, ti, sign, sy0)
            if found:
                ledge, wall = found
                ends.append({'side': side, 'tower': ti, 'xin': xin, 'sign': sign, 'ledge': ledge, 'wall': wall})
        hits = [_support(el, sy0, end, v.solid) for end in ends]
        # sunlit concrete can fade into the backdrop on one side: with its twin as evidence, look again
        # with a lower opacity floor and accept only an outline of matching height
        twins = [h for h in hits if h]
        if len(ends) == 2 and len(twins) == 1:
            pale = (v.mat == S.CONCRETE) & v.fg & (v.delta >= max(2.0 * v.tau, 0.6 * v.opaque_delta))
            missing = ends[hits.index(None)]
            if not _support(el, sy0, missing, pale, twin=twins[0]):
                _mirrored_support(el, missing, ends[1 - hits.index(None)], pale, twins[0])


def _setback(el: Elevation, side: str, ti: int, sign: int, sy0: int) -> tuple[int, int] | None:
    """Ledge row and wall line of the stepped-back shoulder next to a span end."""
    tw = el.towers[ti]
    p = tw.pitch
    face = 1 if sign < 0 else 0
    # ledge: the first slab below the span that reaches the full tower width again
    typical = tw.x1 if sign < 0 else tw.x0
    below = [(s, e) for s, e in zip(tw.slabs, tw.edges) if s[0] > sy0 + 0.5 * p]
    if not below:
        return None
    ledge = next((s[0] for s, e in below if (typical - e[face]) * -sign < 0.25 * p), below[-1][0])
    step = [e[face] for s, e in below if s[0] < ledge]
    wall = int(np.median(step)) if step else typical
    setback = (typical - wall) * -sign
    if setback > 0.25 * p:
        # the roof slab is as narrow as the storeys under it (the cradle stands beside it)
        for i, (slab, e) in enumerate(zip(tw.slabs, tw.edges)):
            if slab[0] < ledge:
                e = list(e)
                e[face] = wall
                tw.edges[i] = tuple(e)
        el.setbacks.append({'box': (min(wall, typical), tw.roof, max(wall, typical), int(ledge)),
                            'side': side, 'tower': ti})
    return int(ledge), int(wall)


def _support(el: Elevation, sy0: int, end: dict, mask: np.ndarray, twin: dict | None = None) -> dict | None:
    """Cradle (and its bearing) at one span end, segmented from `mask`."""
    side, ti, xin, sign, ledge, wall = (end[k] for k in ('side', 'tower', 'xin', 'sign', 'ledge', 'wall'))
    p = el.towers[ti].pitch
    xa, xb = sorted((int(wall - sign * 2), int(xin + sign * 3)))
    ya, yb = max(0, int(sy0 - 0.25 * p)), int(ledge)
    if xb - xa < 0.15 * p or yb - ya < 0.4 * p:
        return None
    solid = mask[ya:yb, xa:xb].astype(np.uint8)
    k = max(3, int(0.07 * p)) | 1
    solid = cv2.morphologyEx(solid, cv2.MORPH_OPEN, np.ones((k, k), np.uint8))
    num, labels, stats, _ = cv2.connectedComponentsWithStats(solid, connectivity=4)
    if num < 2:
        return None
    # the cradle is the big concrete piece that touches the span end
    def score(i):
        bx, _, bw, _, area = stats[i]
        dist = abs((xa + bx if sign > 0 else xa + bx + bw) - xin)
        return area / (1.0 + dist / (0.2 * p))
    best = max(range(1, num), key=score)
    comp = labels == best
    widths = comp.sum(axis=1)
    rows = np.flatnonzero(widths)
    wide = float(np.percentile(widths[rows], 80))
    start = int(rows[np.argmax(widths[rows] >= 0.7 * wide)])
    bottom = start
    while bottom + 1 < len(widths) and widths[bottom + 1] >= 0.45 * wide:
        bottom += 1
    comp[bottom + 1:] = False
    # close pin holes and ragged steps so the outline is a clean section profile
    round_k = np.ones((max(3, int(0.1 * p)) | 1,) * 2, np.uint8)
    framed = np.pad(comp.astype(np.uint8), k + len(round_k))
    framed = cv2.morphologyEx(framed, cv2.MORPH_CLOSE, round_k)
    comp = framed[k + len(round_k):-(k + len(round_k)), k + len(round_k):-(k + len(round_k))] > 0
    cols = np.flatnonzero(comp.any(axis=0))
    rows = np.flatnonzero(comp.any(axis=1))
    if not len(rows) or len(rows) < 0.3 * p:
        return None
    box = (xa + int(cols[0]), ya + int(rows[0]), xa + int(cols[-1]) + 1, ya + int(rows[-1]) + 1)
    # both supports carry one span: same height class and same soffit level
    if twin and (not 0.6 <= (box[3] - box[1]) / max(twin['box'][3] - twin['box'][1], 1) <= 1.5
                 or abs(box[3] - twin['box'][3]) > 0.25 * p):
        return None
    cnts = cv2.findContours(comp.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]
    poly = cv2.approxPolyDP(max(cnts, key=cv2.contourArea), 0.06 * p, True)[:, 0, :] + (xa, ya)
    cradle = {'box': box, 'side': side, 'tower': ti, 'poly': poly.tolist(), 'ledge': int(ledge)}
    el.cradles.append(cradle)
    _bearing(el, end, box)
    return cradle


def _mirrored_support(el: Elevation, end: dict, other: dict, mask: np.ndarray, twin: dict) -> None:
    """A support too faint to outline: test its twin's profile, mirrored wall to wall, against the pixels."""
    poly = np.array([(end['wall'] - end['sign'] * abs(x - other['wall']), y) for x, y in twin['poly']], np.int32)
    inside = np.zeros(mask.shape, np.uint8)
    cv2.fillPoly(inside, [poly], 1)
    if not inside.any() or mask[inside > 0].mean() < 0.5:
        return                                      # the drawing does not back the symmetry assumption
    x0, y0 = poly.min(axis=0)
    x1, y1 = poly.max(axis=0)
    box = (int(x0), int(y0), int(x1) + 1, int(y1))
    el.cradles.append({'box': box, 'side': end['side'], 'tower': end['tower'], 'poly': poly.tolist(),
                       'ledge': end['ledge'], 'mirrored': True})
    _bearing(el, end, box)


def _bearing(el: Elevation, end: dict, box: tuple) -> None:
    """The narrower hardware between a cradle soffit and the corbel under it."""
    v = el.view
    p = el.towers[end['tower']].pitch
    top_y, ledge = box[3], end['ledge']
    seat = _seat_row(v, box[0], box[2], top_y + int(0.12 * p), ledge, p)
    if seat - top_y < 0.08 * p:
        return
    zone = v.opaque[top_y:seat, box[0]:box[2]]
    zone = cv2.morphologyEx(zone.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    count, _, stats, _ = cv2.connectedComponentsWithStats(zone, connectivity=8)
    if count <= 1:
        return
    j = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    bx, _, bw, _, area = (int(q) for q in stats[j])
    if area > 0.01 * p * p and bw > 0.12 * p:
        el.bearings.append({'box': (box[0] + bx, top_y, box[0] + bx + bw, seat),
                            'side': end['side'], 'tower': end['tower'], 'seat': seat})


def _seat_row(v: View, x0: int, x1: int, y0: int, y1: int, pitch: float) -> int:
    """Top of the concrete corbel that carries a bearing: the first wide masonry row below it."""
    if y1 <= y0 or x1 <= x0:
        return y1
    full = ((v.mat == S.CONCRETE) & v.fg)[y0:y1, x0:x1].mean(axis=1) > 0.82
    for a, b in runs(full):
        if b - a >= max(3, 0.08 * pitch):
            return y0 + a
    return y1


def analyse(v: View, pitch_hint: float = 0.0) -> Elevation:
    ground, plinth = find_plinth(v)
    opaque_rows = np.flatnonzero((v.opaque[:ground]).sum(axis=1) > 0.015 * v.fg.shape[1])
    top = int(opaque_rows[0]) if len(opaque_rows) else 0
    cols = np.flatnonzero(v.fg[:ground].any(axis=0))
    cx = (plinth[0] + plinth[2]) / 2 if plinth else (cols[0] + cols[-1] + 1) / 2
    el = Elevation(v, float(cx), int(ground), top, plinth)
    for x0, x1 in find_tower_columns(v, ground, top):
        tw = analyse_tower(v, x0, x1, top, ground, pitch_hint)
        if tw:
            el.towers.append(tw)
    for i, tw in enumerate(el.towers):
        boxes, rail = find_roof(v, tw, i)
        el.penthouses += boxes
        if rail:
            el.railings.append(rail)
    find_spans(el)
    find_supports(el)
    return el
