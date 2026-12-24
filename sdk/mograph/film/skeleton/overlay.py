"""skeleton_overlay.png: the fused 3D elements re-projected onto every view, plus an isometric wireframe.

Because the drawing uses the 3D boxes (not the 2D detections), a registration error is visible at once.
The same re-projection gives an objective score: the share of outline samples lying on an image edge.
"""
from __future__ import annotations

import math

import cv2
import numpy as np

from .export import CLASS_COLORS, FACADE, geometry
from .fuse import FACE_OF_VIEW

ROW_H = 1100
TOP_CLASSES = ('plinth', 'tower', 'penthouse', 'railing', 'span', 'cradle')


def _bgr(cls: str) -> tuple:
    return CLASS_COLORS[cls][::-1]


def project(el: dict, view: str, axis) -> list[np.ndarray]:
    """Closed polylines (work pixels) of one element as seen in one view; [] when not visible there."""
    cls = el['class']
    x0, x1, y0, y1, z0, z1 = el['aabb_m']

    def rect(a, b, c, d):
        return np.array([(axis.u(a), axis.v(c)), (axis.u(b), axis.v(c)), (axis.u(b), axis.v(d)),
                         (axis.u(a), axis.v(d))], np.float64)

    def seg(a, c, b, d):
        return np.array([(axis.u(a), axis.v(c)), (axis.u(b), axis.v(d))], np.float64)

    if view == 'TOP':
        return [rect(x0, x1, y0, y1)] if cls in TOP_CLASSES else []
    if el.get('face', FACE_OF_VIEW[view]) != FACE_OF_VIEW[view]:
        return []
    along_x = axis.h_axis == 0
    if not along_x and cls in ('span', 'cradle', 'bearing', 'link', 'setback', 'slab'):
        return []                                   # hidden behind the nearer tower
    h0, h1 = (x0, x1) if along_x else (y0, y1)
    if cls == 'cradle' and len(el.get('poly_xz_m', [])) >= 3:
        return [np.array([(axis.u(x), axis.v(z)) for x, z in el['poly_xz_m']], np.float64)]
    out = [rect(h0, h1, z0, z1)]
    if cls == 'railing':
        out += [seg(h, z0, h, z1) for h in el.get('posts_x_m' if along_x else 'posts_y_m', [])]
    out += [seg(h, z0, h, z1) for h in el.get('mullions_m', [])]
    if 'rail_z_m' in el:
        out.append(seg(h0, el['rail_z_m'], h1, el['rail_z_m']))
    n = el.get('fins', 0)
    out += [seg(h, z0, h, z1) for h in (h0 + (i + 0.5) * (h1 - h0) / n for i in range(n))]
    return out


def _samples(poly: np.ndarray) -> np.ndarray:
    pts = []
    closed = np.vstack([poly, poly[:1]]) if len(poly) > 2 else poly
    for a, b in zip(closed, closed[1:]):
        n = max(2, int(np.hypot(*(b - a)) / 4))
        pts.append(a + (b - a) * np.linspace(0, 1, n)[:, None])
    return np.vstack(pts)


def _edge_mask(img: np.ndarray, k: int) -> np.ndarray:
    gray = cv2.GaussianBlur(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (0, 0), max(1.0, 0.35 * k))
    edges = cv2.Canny(gray, 6, 18)
    r = max(2, k)
    return cv2.dilate(edges, np.ones((2 * r + 1, 2 * r + 1), np.uint8)) > 0


def _label(img, text, org, scale=1.0, color=(30, 30, 30)):
    cv2.putText(img, text, org, cv2.FONT_HERSHEY_SIMPLEX, scale, (255, 255, 255), int(5 * scale) + 1, cv2.LINE_AA)
    cv2.putText(img, text, org, cv2.FONT_HERSHEY_SIMPLEX, scale, color, max(1, int(2 * scale)), cv2.LINE_AA)


def view_panel(name: str, view, model) -> tuple[np.ndarray, dict]:
    """Annotated image of one view and its per-class [hits, samples] edge support."""
    axis = model.axes[name]
    canvas = cv2.addWeighted(view.img, 0.72, np.full_like(view.img, 255), 0.28, 0)
    edges = _edge_mask(view.img, view.k)
    support: dict = {}
    order = list(CLASS_COLORS)
    for el in sorted(model.elements, key=lambda e: order.index(e['class'])):
        cls = el['class']
        for i, poly in enumerate(project(el, name, axis)):
            thick = 4 if cls not in FACADE and cls != 'slab' else (3 if i == 0 else 2)
            cv2.polylines(canvas, [np.int32(np.round(poly))], len(poly) > 2, _bgr(cls), thick, cv2.LINE_AA)
            if i:
                continue
            p = np.int32(np.round(_samples(poly)))
            keep = (p[:, 0] >= 0) & (p[:, 1] >= 0) & (p[:, 0] < edges.shape[1]) & (p[:, 1] < edges.shape[0])
            hit = support.setdefault(cls, [0, 0])
            hit[0] += int(edges[p[keep, 1], p[keep, 0]].sum())
            hit[1] += int(keep.sum())
    ys, xs = np.nonzero(view.fg)
    m = 40
    canvas = canvas[max(0, ys.min() - m):ys.max() + m, max(0, xs.min() - m):xs.max() + m]
    canvas = cv2.resize(canvas, None, fx=ROW_H / canvas.shape[0], fy=ROW_H / canvas.shape[0],
                        interpolation=cv2.INTER_AREA)
    _label(canvas, name, (14, 40))
    return canvas, support


def isometric(model, width: int, height: int) -> np.ndarray:
    """Front-right axonometric wireframe (back and left facades omitted for legibility)."""
    az, el_ = math.radians(32.0), math.radians(24.0)
    meshes = []
    for item in model.elements:
        if item.get('face') in ('back', 'left'):
            continue
        m = geometry(item)
        v = np.array(m.verts)
        xr = v[:, 0] * math.cos(az) + v[:, 1] * math.sin(az)
        depth = -v[:, 0] * math.sin(az) + v[:, 1] * math.cos(az)
        meshes.append((item['class'], np.stack([xr, -(v[:, 2] * math.cos(el_) + depth * math.sin(el_))], 1),
                       m.edges))
    pts = np.vstack([m[1] for m in meshes])
    lo, hi = pts.min(axis=0), pts.max(axis=0)
    scale = 0.92 * min(width / (hi[0] - lo[0]), height / (hi[1] - lo[1]))
    off = np.array([width, height]) / 2 - (lo + hi) / 2 * scale
    canvas = np.full((height, width, 3), (244, 243, 241), np.uint8)
    order = list(CLASS_COLORS)
    for cls, p, edges in sorted(meshes, key=lambda m: order.index(m[0])):
        q = np.int32(np.round(p * scale + off))
        for a, b in edges:
            cv2.line(canvas, tuple(map(int, q[a])), tuple(map(int, q[b])), _bgr(cls),
                     1 if cls in FACADE or cls == 'slab' else 2, cv2.LINE_AA)
    _label(canvas, '3D WIREFRAME (OBJ)', (14, 40))
    return canvas


def _legend(model, width: int) -> np.ndarray:
    counts: dict = {}
    for e in model.elements:
        counts[e['class']] = counts.get(e['class'], 0) + 1
    bar = np.full((110, width, 3), 255, np.uint8)
    x, y = 16, 40
    for cls in CLASS_COLORS:
        if cls not in counts:
            continue
        text = f'{cls} {counts[cls]}'
        w = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.8, 2)[0][0] + 70
        if x + w > width:
            x, y = 16, y + 44
        cv2.rectangle(bar, (x, y - 20), (x + 26, y + 4), _bgr(cls), -1)
        cv2.putText(bar, text, (x + 36, y), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (30, 30, 30), 2, cv2.LINE_AA)
        x += w
    return bar


def render(views: dict, model) -> tuple[np.ndarray, dict]:
    """Full overlay sheet and {class: edge support 0..1} over all views."""
    panels, total = {}, {}
    for name, view in views.items():
        if name not in model.axes:
            continue
        panels[name], support = view_panel(name, view, model)
        for cls, (hit, n) in support.items():
            acc = total.setdefault(cls, [0, 0])
            acc[0] += hit
            acc[1] += n
    top = [panels[n] for n in ('FRONT', 'RIGHT', 'BACK', 'LEFT') if n in panels]
    row1 = np.hstack([cv2.copyMakeBorder(p, 0, 0, 0, 8, cv2.BORDER_CONSTANT, value=(40, 40, 40)) for p in top])
    width = max(row1.shape[1], 2000)
    row2 = []
    if 'TOP' in panels:
        p = panels['TOP']
        f = min(1.0, 0.6 * width / p.shape[1])
        row2.append(cv2.resize(p, (int(p.shape[1] * f), ROW_H), interpolation=cv2.INTER_AREA))
    used = sum(p.shape[1] for p in row2)
    row2.append(isometric(model, max(width - used, 900), ROW_H))
    rows = [row1, np.hstack(row2)]
    width = max(r.shape[1] for r in rows)
    rows = [cv2.copyMakeBorder(r, 0, 8, 0, width - r.shape[1], cv2.BORDER_CONSTANT, value=(255, 255, 255))
            for r in rows]
    scores = {c: round(h / n, 3) for c, (h, n) in total.items() if n}
    return np.vstack([*rows, _legend(model, width)]), scores
