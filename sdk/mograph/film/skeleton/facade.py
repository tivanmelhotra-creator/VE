"""Per-floor, per-bay facade modules: windows, balconies, doors, louver screens, piers and wall panels.

Each storey cell is split by a column profile (how much of each column is glass, timber or concrete).
Storeys that repeat are voted column by column (a split grammar), which removes local noise without
inventing anything a minority of floors does not show.
"""
from __future__ import annotations

import cv2
import numpy as np

from . import segment as S
from .elevation import Elevation
from .signal1d import merge_runs, runs, smooth
from .view import View

SOLID, OPEN, WOOD = 0, 1, 2


def column_labels(v: View, y0: int, y1: int, x0: int, x1: int, pitch: float) -> np.ndarray:
    m = max(2, int(0.05 * pitch))
    cell = v.mat[y0 + m:y1 - m, x0:x1]
    if cell.shape[0] < 4 or cell.shape[1] < 4:
        return np.zeros(max(x1 - x0, 0), np.uint8)
    upper = cell[:max(2, int(0.55 * cell.shape[0]))]
    wood = (cell == S.WOOD).mean(axis=0)
    dark_up = (upper == S.DARK).mean(axis=0)
    dark = (cell == S.DARK).mean(axis=0)
    conc = (cell == S.CONCRETE).mean(axis=0)
    out = np.full(cell.shape[1], SOLID, np.uint8)
    out[(dark_up > 0.5) | ((dark > 0.4) & (conc < 0.6))] = OPEN
    out[wood > 0.55] = WOOD
    return out


def segments(labels: np.ndarray, pitch: float) -> list[list]:
    """[start, end, kind, mullion_positions]: thin solid or timber lines inside glass become mullions."""
    segs = []
    for kind in (SOLID, OPEN, WOOD):
        segs += [[a, b, kind, []] for a, b in runs(labels == kind)]
    segs.sort()
    thin = 0.11 * pitch
    # timber strips separated by hairline gaps are one louver screen
    i = 0
    while i + 2 < len(segs):
        a, gap, b = segs[i], segs[i + 1], segs[i + 2]
        if a[2] == WOOD and b[2] == WOOD and gap[1] - gap[0] < thin:
            segs[i:i + 3] = [[a[0], b[1], WOOD, []]]
        else:
            i += 1
    # a thin line with glass on both sides is a mullion of one opening
    i = 1
    while i + 1 < len(segs):
        left, mid, right = segs[i - 1], segs[i], segs[i + 1]
        if left[2] == OPEN and right[2] == OPEN and mid[2] != OPEN and mid[1] - mid[0] < thin:
            segs[i - 1:i + 2] = [[left[0], right[1], OPEN, left[3] + [(mid[0] + mid[1]) // 2] + right[3]]]
        else:
            i += 1
    # absorb leftover slivers into the wider neighbour
    i = 0
    while i < len(segs):
        a, b, kind, _ = segs[i]
        if b - a < 0.08 * pitch and len(segs) > 1:
            j = i - 1 if i and (i + 1 == len(segs) or segs[i - 1][1] - segs[i - 1][0] >= segs[i + 1][1] - segs[i + 1][0]) else i + 1
            segs[j][0], segs[j][1] = min(segs[j][0], a), max(segs[j][1], b)
            del segs[i]
        else:
            i += 1
    # touching openings (split only by a sliver) are one opening with a mullion
    i = 1
    while i < len(segs):
        left, right = segs[i - 1], segs[i]
        narrow = min(left[1] - left[0], right[1] - right[0]) < 0.2 * pitch
        if left[2] == right[2] and right[0] - left[1] <= 2 and (left[2] != OPEN or narrow):
            joint = [(left[1] + right[0]) // 2] if left[2] == OPEN else []
            segs[i - 1:i + 1] = [[left[0], right[1], left[2], left[3] + joint + right[3]]]
        else:
            i += 1
    return segs


def _opening(v: View, y0: int, y1: int, x0: int, x1: int, pitch: float, mullions: list[int]) -> dict:
    """Vertical extent, transom / rail line and mullions of one glazed run."""
    lum = v.lab[y0:y1, x0:x1, 0]
    mat = v.mat[y0:y1, x0:x1]
    h, w = lum.shape
    solid_row = (mat == S.CONCRETE).mean(axis=1)
    dark = lum[mat == S.DARK]
    base = float(np.median(dark)) if dark.size > 20 else float(np.percentile(lum, 20))
    light_row = (lum > base + 28).mean(axis=1)
    # trim slab edges / spandrel at the head
    top = 0
    while top < 0.4 * h and solid_row[top] > 0.8:
        top += 1
    bottom = h
    while bottom > 0.6 * h and solid_row[bottom - 1] > 0.9 and light_row[bottom - 1] > 0.9:
        bottom -= 1
    rail = None
    lo, hi = int(0.3 * h), int(0.82 * h)
    cand = [(a + lo, b + lo) for a, b in runs(light_row[lo:hi] > 0.6) if b - a <= 0.2 * pitch]
    if cand:
        a, b = max(cand, key=lambda c: light_row[c[0]:c[1]].mean())
        rail = y0 + (a + b) // 2
    inset = max(1, int(0.04 * pitch))
    upper = lum[top + inset:max(top + inset + 2, int(0.45 * h)), inset:max(inset + 2, w - inset)]
    mull = list(mullions)
    if upper.size:
        prof = np.median(upper, axis=0)
        flat = smooth(prof, int(0.16 * pitch))
        for a, b in runs((prof - flat > 7) & (prof > base + 14)):
            if b - a <= 0.1 * pitch:
                mull.append(x0 + inset + (a + b) // 2)
    mull = sorted(mull)
    mull = [m for i, m in enumerate(mull) if not i or m - mull[i - 1] > 0.07 * pitch]
    lift = 0.0
    if rail is not None:
        above, below = lum[top:rail - y0 - 2], lum[rail - y0 + 3:bottom]
        if above.size and below.size:
            lift = float(np.median(below) - np.median(above))
    return {'box': (x0, y0 + top, x1, y0 + bottom), 'mullions': mull, 'rail': rail, 'rail_lift': lift}


def _consensus(cells: list[tuple[int, int, np.ndarray]]) -> dict[int, np.ndarray]:
    """Per-column majority label over repeating storeys; a storey that disagrees keeps its own."""
    if len(cells) < 3:
        return {i: c[2] for i, c in enumerate(cells)}
    lo = min(c[0] for c in cells)
    hi = max(c[1] for c in cells)
    votes = np.zeros((3, hi - lo), np.int32)
    for x0, _, lab in cells:
        for k in (SOLID, OPEN, WOOD):
            votes[k, x0 - lo:x0 - lo + len(lab)] += lab == k
    major = votes.argmax(axis=0).astype(np.uint8)
    out = {}
    for i, (x0, _, lab) in enumerate(cells):
        ref = major[x0 - lo:x0 - lo + len(lab)]
        out[i] = ref if len(lab) and (ref == lab).mean() >= 0.72 else lab
    return out


def tower_modules(v: View, el: Elevation, ti: int) -> list[dict]:
    tw = el.towers[ti]
    p = tw.pitch
    floors = tw.floors()
    cells = [(x0, x1, column_labels(v, y0, y1, x0, x1, p)) for y0, y1, x0, x1 in floors]
    labels = {0: cells[0][2]}                       # the ground floor has its own rhythm
    for i, lab in _consensus(cells[1:]).items():
        labels[i + 1] = lab
    # the ground floor is a storefront: timber there is glazing frames, not a sun screen
    labels[0] = np.where(labels[0] == WOOD, OPEN, labels[0]).astype(np.uint8)
    out: list[dict] = []
    for fi, (y0, y1, x0, x1) in enumerate(floors):
        bay = 0
        for a, b, kind, mull in segments(labels[fi], p):
            sa, sb = x0 + a, x0 + b
            base = {'tower': ti, 'floor': fi, 'bay': bay}
            if kind == OPEN:
                if sb - sa < 0.12 * p:
                    continue
                item = _opening(v, y0, y1, sa, sb, p, [x0 + m for m in mull])
                balcony = fi > 0 and item['rail'] is not None and sb - sa >= 0.62 * p
                item.update(base, kind='balcony' if balcony else 'window')
                if fi == 0:
                    item['style'] = 'storefront'
            elif kind == WOOD and sb - sa >= 0.15 * p:
                lum = np.median(v.lab[y0:y1, sa:sb, 0], axis=0)
                fins = len(runs(lum > smooth(lum, int(0.18 * p)) + 3))
                item = {**base, 'kind': 'louver', 'box': (sa, y0, sb, y1), 'fins': max(fins, 2)}
            elif kind == SOLID:
                wide = sb - sa >= 0.55 * p
                item = {**base, 'kind': 'panel' if wide else 'pier', 'box': (sa, y0, sb, y1)}
            else:
                continue
            out.append(item)
            bay += 1
    _regularise(out, p)
    return out


def _regularise(mods: list[dict], pitch: float) -> None:
    """Openings stacked in one bay share their type: majority vote over the typical floors."""
    stacks: list[list[dict]] = []
    for m in sorted((m for m in mods if m['kind'] in ('window', 'balcony') and m['floor'] > 0),
                    key=lambda m: m['box'][0]):
        cx = (m['box'][0] + m['box'][2]) / 2
        for st in stacks:
            if abs(cx - st[0]['_cx']) < 0.18 * pitch:
                st.append({**m, '_cx': cx, '_ref': m})
                break
        else:
            stacks.append([{**m, '_cx': cx, '_ref': m}])
    for st in stacks:
        if len(st) < 3:
            continue
        kind = 'balcony' if sum(s['kind'] == 'balcony' for s in st) * 2 > len(st) else 'window'
        for s in st:
            s['_ref']['kind'] = kind


def rooftop_doors(v: View, el: Elevation) -> list[dict]:
    """A door is a darker rectangle standing on the floor of a rooftop volume."""
    out = []
    for i, ph in enumerate(el.penthouses):
        x0, y0, x1, y1 = ph['box']
        lum = v.lab[y0:y1, x0:x1, 0]
        h, w = lum.shape
        if h < 12 or w < 12:
            continue
        wall = float(np.median(lum))
        dark = lum < wall - 16
        cols = dark[int(0.45 * h):int(0.9 * h)].mean(axis=0) > 0.6
        cand = [(a, b) for a, b in merge_runs(runs(cols), 3) if 0.1 * w <= b - a <= 0.6 * w and a > 2 and b < w - 2]
        for a, b in cand:
            # a thin light band (rail, transom under the lintel) does not cut a door in two
            rows = merge_runs(runs(dark[:, a:b].mean(axis=1) > 0.6), 2 * v.k)
            if not rows:
                continue
            top, bot = max(rows, key=lambda r: r[1] - r[0])
            if bot - top >= 0.3 * h and bot >= 0.75 * h:
                out.append({'kind': 'door', 'box': (x0 + a, y0 + top, x0 + b, y0 + bot), 'tower': ph['tower'],
                            'floor': -1, 'bay': i, 'host': 'penthouse'})
    return out


def framed_panes(v: View, x0: int, y0: int, x1: int, y1: int, pitch: float) -> list[tuple]:
    """Bright panes fully enclosed by darker frames.

    Glazing that reflects the backdrop reads as light as a wall, so the material map cannot tell them
    apart; the closed dark frame around each pane can.
    """
    lum = v.lab[y0:y1, x0:x1, 0].astype(np.uint8)
    h, w = lum.shape
    if h < 12 or w < 12:
        return []
    level, _ = cv2.threshold(lum, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    count, _, stats, _ = cv2.connectedComponentsWithStats((lum > level).astype(np.uint8), connectivity=4)
    panes = []
    for px, py, pw, ph, area in stats[1:count]:
        inside = px > 0 and py > 0 and px + pw < w and py + ph < h          # open to the wall around = not a pane
        if inside and pw >= 0.1 * pitch and ph >= 0.35 * pitch and area >= 0.8 * pw * ph:
            sill = _sill(lum, level, int(px), int(px + pw), int(py + ph), max(2, int(0.06 * pitch)))
            panes.append((int(x0 + px), int(y0 + py), int(x0 + px + pw), int(y0 + sill)))
    return _join_slivers(sorted(panes), pitch)


def _join_slivers(panes: list[tuple], pitch: float) -> list[tuple]:
    """A very narrow pane hugging its neighbour is the far side of that window's mullion."""
    out: list[tuple] = []
    for p in panes:
        if out:
            q = out[-1]
            narrow = min(p[2] - p[0], q[2] - q[0]) < 0.2 * pitch <= max(p[2] - p[0], q[2] - q[0])
            if narrow and p[0] - q[2] <= 0.09 * pitch and abs(p[1] - q[1]) < 0.12 * pitch:
                out[-1] = (q[0], min(q[1], p[1]), p[2], max(q[3], p[3]))
                continue
        out.append(p)
    return out


def _sill(lum: np.ndarray, level: float, left: int, right: int, bottom: int, reach: int) -> int:
    """Follow both jambs down: the lower glass often mirrors the floor and drops below the threshold."""
    jambs = lum[:, max(left - reach, 0):left], lum[:, right:right + reach]
    y = bottom
    while y < len(lum) and all(j.shape[1] and j[y].min() <= level for j in jambs):
        y += 1
    return y


def _double_door(panes: list[tuple], pitch: float) -> tuple[int, int] | None:
    """Indices of two equal, narrow leaves standing side by side."""
    best = None
    for i, (a, b) in enumerate(zip(panes, panes[1:])):
        wa, wb = a[2] - a[0], b[2] - b[0]
        level = abs(a[1] - b[1]) < 0.08 * pitch and abs(a[3] - b[3]) < 0.08 * pitch
        leaves = max(wa, wb) <= 0.45 * pitch and max(wa, wb) <= 1.3 * min(wa, wb)
        if level and leaves and 0 <= b[0] - a[2] <= 0.14 * pitch:
            if best is None or b[0] - a[2] < best[0]:
                best = (b[0] - a[2], i)
    return (best[1], best[1] + 1) if best else None


def link_openings(v: View, el: Elevation) -> list[dict]:
    """Glazed doors and windows in the low connector between towers."""
    out = []
    for li, link in enumerate(el.links):
        x0, y0, x1, y1 = link['box']
        p = el.towers[link['gap']].pitch
        panes = framed_panes(v, x0, y0, x1, y1, p)
        base = {'tower': link['gap'], 'floor': 0, 'host': 'link'}
        door = _double_door(panes, p)
        if door:
            a, b = panes[door[0]], panes[door[1]]
            out.append({**base, 'kind': 'door', 'bay': li, 'box': (a[0], min(a[1], b[1]), b[2], max(a[3], b[3])),
                        'mullions': [(a[2] + b[0]) // 2], 'style': 'double'})
        for i, box in enumerate(panes):
            if not door or i not in door:
                out.append({**base, 'kind': 'window', 'bay': i, 'box': box, 'style': 'storefront'})
    return out


def analyse(v: View, el: Elevation) -> list[dict]:
    mods = []
    for ti in range(len(el.towers)):
        mods += tower_modules(v, el, ti)
    return mods + rooftop_doors(v, el) + link_openings(v, el)
