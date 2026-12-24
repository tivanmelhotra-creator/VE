"""Shared-axis registration of the view analyses into one metric, Z-up 3D element list.

World frame (metres): X = right in FRONT, Y = away from the FRONT camera, Z = up, Z = 0 on the
ground line. Each elevation measures two of the axes, TOP measures X and Y:
  FRONT (+X, Z)   BACK (-X, Z)   RIGHT (+Y, Z)   LEFT (-Y, Z)   TOP (+X, +Y)
Views are tied together through things they share: storey lines (Z), tower edges (X), footprints (Y).
Every element records where its depth came from (`y_source`): 'top', 'side', 'face' or 'assumed'.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from . import plan as P
from .elevation import Elevation
from .signal1d import runs

STOREY_M = 3.2


@dataclass
class Axis:
    """Affine map between one view's work pixels and two world axes."""
    s: float            # px per metre, horizontal
    u0: float           # column of world 0 on the horizontal axis
    sign: int           # +1 when the world coordinate grows to the right
    sv: float           # px per metre, vertical
    v0: float           # row of world 0 on the vertical axis (world grows upwards on screen)
    h_axis: int         # 0 = X, 1 = Y

    def h(self, u):
        return self.sign * (u - self.u0) / self.s

    def w(self, v):
        return (self.v0 - v) / self.sv

    def u(self, h):
        return self.u0 + self.sign * h * self.s

    def v(self, w):
        return self.v0 - w * self.sv

    def hspan(self, u0, u1) -> tuple[float, float]:
        a, b = self.h(u0), self.h(u1)
        return (min(a, b), max(a, b))


def _el(cls: str, ident: str, box: tuple, views: tuple, y_source: str, **extra) -> dict:
    return {'id': ident, 'class': cls, 'aabb_m': [round(float(q), 3) for q in box],
            'views': list(views), 'y_source': y_source, **extra}


def _outer_center(el: Elevation) -> float:
    if el.towers:
        return (min(t.x0 for t in el.towers) + max(t.x1 for t in el.towers)) / 2
    return el.cx


def front_axis(el: Elevation, height_m: float = 0.0) -> Axis:
    pitch = float(np.median([t.pitch for t in el.towers])) if el.towers else (el.ground - el.top) / 8.0
    s = (el.ground - el.top) / height_m if height_m > 0.1 else pitch / STOREY_M
    return Axis(s, _outer_center(el), 1, s, el.ground, 0)


def elevation_axis(name: str, el: Elevation, front: Elevation, ax: Axis) -> Axis:
    """Tie BACK / RIGHT / LEFT to FRONT through the storey lattice (the plinth top is not reliable:
    a slightly tilted camera shows more or less of its top surface in each view)."""
    pf = float(np.median([t.pitch for t in front.towers]))
    pv = float(np.median([t.pitch for t in el.towers]))
    s = ax.s * pv / pf
    roof_z = float(np.median([ax.w(t.roof) for t in front.towers]))
    v0 = float(np.median([t.roof for t in el.towers])) + roof_z * s
    if name == 'BACK':
        u0, sx = _outer_center(el), s
        src = sorted((u for t in el.towers for u in (t.x0, t.x1)), reverse=True)
        dst = sorted(ax.h(u) for t in front.towers for u in (t.x0, t.x1))
        if len(src) == len(dst) >= 4:            # least squares on the mirrored tower edges
            slope, inter = np.polyfit(src, dst, 1)
            if slope < 0 and 0.95 < (-1 / slope) / s < 1.05:
                sx, u0 = -1 / slope, -inter / slope
        return Axis(float(sx), float(u0), -1, s, v0, 0)
    return Axis(s, _outer_center(el), 1 if name == 'RIGHT' else -1, s, v0, 1)


def top_axis(pl: P.Plan, front: Elevation, ax: Axis) -> tuple[Axis, list]:
    """Scale and X come from the shared building width; Y = 0 is the middle of the tower footprints."""
    ex0, ey0, ex1, ey1 = pl.extent
    lo = ax.h(min(t.x0 for t in front.towers))
    hi = ax.h(max(t.x1 for t in front.towers))
    s = (ex1 - ex0) / (hi - lo)
    u0 = ex0 - lo * s
    rows = []
    for t in front.towers:
        x0, x1 = ax.h(t.x0), ax.h(t.x1)
        inset = 0.12 * (x1 - x0)
        rows.append(P.footprint_rows(pl, int(u0 + (x0 + inset) * s), int(u0 + (x1 - inset) * s)))
    found = [r for r in rows if r]
    mid = float(np.mean([(r[0] + r[1]) / 2 for r in found])) if found else (ey0 + ey1) / 2
    return Axis(float(s), float(u0), 1, float(s), mid, 0), rows


def _plan_rows_y(top: Axis, rows: tuple | None) -> tuple[float, float] | None:
    return (top.w(rows[1]), top.w(rows[0])) if rows else None


def _match(x0: float, x1: float, spans: list[tuple[float, float]]) -> int:
    """Index of the span whose centre is nearest."""
    return int(np.argmin([abs((a + b) - (x0 + x1)) for a, b in spans])) if spans else 0


class Model:
    """Elements plus the registration that produced them."""

    def __init__(self):
        self.elements: list[dict] = []
        self.axes: dict[str, Axis] = {}
        self.checks: dict = {}
        self.warnings: list[str] = []

    def add(self, *args, **kw) -> dict:
        item = _el(*args, **kw)
        taken = {e['id'] for e in self.elements}
        base, n = item['id'], 1
        while item['id'] in taken:
            n += 1
            item['id'] = f'{base}_{n}'
        self.elements.append(item)
        return item

    def compare(self, name: str, a: float, a_name: str, b: float, b_name: str, tolerance: float = 0.08) -> None:
        """Record two independent measurements of one length; warn when the reference views disagree."""
        pct = 100 * abs(a - b) / max(abs(a), abs(b), 1e-6)
        self.checks[name] = {a_name: round(float(a), 2), b_name: round(float(b), 2), 'difference_pct': round(pct, 1)}
        if pct > 100 * tolerance:
            self.warnings.append(f'{name}: {a_name} view says {a:.2f}, {b_name} view says {b:.2f} '
                                 f'({pct:.0f}% apart); {a_name} was used')

    def of(self, cls: str) -> list[dict]:
        return [e for e in self.elements if e['class'] == cls]


def _tower_depths(m: Model, front, els, plan, ax) -> list[tuple[float, float, str]]:
    side_d = [(max(t.x1 for t in els[n].towers) - min(t.x0 for t in els[n].towers)) / m.axes[n].s
              for n in ('RIGHT', 'LEFT') if n in els and els[n].towers]
    top_rows: list = []
    if plan is not None:
        m.axes['TOP'], top_rows = top_axis(plan, front, ax)
    out = []
    for i, tw in enumerate(front.towers):
        span = _plan_rows_y(m.axes['TOP'], top_rows[i]) if top_rows else None
        if span:
            out.append((span[0], span[1], 'top'))
        elif side_d:
            d = float(np.mean(side_d))
            out.append((-d / 2, d / 2, 'side'))
        else:
            d = 0.9 * (tw.x1 - tw.x0) / ax.s
            out.append((-d / 2, d / 2, 'assumed'))
    if side_d and top_rows:
        d_top = float(np.median([b - a for a, b, src in out if src == 'top'] or [0]))
        d_side = float(np.mean(side_d))
        m.checks['tower_depth_m'] = {'top': round(d_top, 2), 'side': round(d_side, 2),
                                     'difference_pct': round(100 * abs(d_top - d_side) / max(d_side, 1e-6), 1)}
    if not side_d and not top_rows:
        m.warnings.append('no side or TOP view: every depth (Y) value is assumed')
    return out


def _orient_sides(m: Model, els: dict, front: Elevation, ax: Axis, plan, depths) -> None:
    """RIGHT/LEFT normally follow the drafting convention; flip them if TOP shows the mirror image."""
    if plan is None or not front.penthouses:
        return
    top = m.axes['TOP']
    ys = []
    for ph in front.penthouses:
        x0, x1 = ax.hspan(ph['box'][0], ph['box'][2])
        y0, y1, _ = depths[ph['tower']]
        rows = P.box_rows(plan, int(top.u(x0)), int(top.u(x1)), (int(top.v(y1)), int(top.v(y0))))
        if rows:
            ys.append((top.w(rows[0]) + top.w(rows[1])) / 2)
    if not ys:
        return
    y_top = float(np.mean(ys))
    for n in ('RIGHT', 'LEFT'):
        if n in els and els[n].penthouses and abs(y_top) > 0.3:
            box = els[n].penthouses[0]['box']
            y_side = m.axes[n].h((box[0] + box[2]) / 2)
            if y_side * y_top < 0 and abs(y_side) > 0.3:
                m.axes[n].sign *= -1
                m.warnings.append(f'{n} view is mirrored relative to TOP; depth axis flipped')


def _masses(m: Model, front: Elevation, ax: Axis, depths) -> None:
    for i, tw in enumerate(front.towers):
        y0, y1, src = depths[i]
        base_x = ax.hspan(tw.x0, tw.x1)
        backs = [s for s in front.setbacks if s['tower'] == i]
        cuts = [(0.0, ax.w(tw.roof), base_x)]
        if backs:
            ledge = min(ax.w(s['box'][3]) for s in backs)
            narrow = list(base_x)
            for s in backs:
                lo, hi = ax.hspan(s['box'][0], s['box'][2])
                if s['side'] == 'left':          # notch on the inner (+X) face of the left tower
                    narrow[1] = min(narrow[1], lo)
                else:
                    narrow[0] = max(narrow[0], hi)
            cuts = [(0.0, ledge, base_x), (ledge, ax.w(tw.roof), tuple(narrow))]
        for j, (z0, z1, (x0, x1)) in enumerate(cuts):
            m.add('tower', f'tower_{i}' + (f'_part{j}' if len(cuts) > 1 else ''),
                  (x0, x1, y0, y1, z0, z1), ('FRONT', 'BACK', 'RIGHT', 'LEFT', 'TOP'), src, tower=i)
        for k, ((a, b), (e0, e1)) in enumerate(zip(tw.slabs[::-1], tw.edges[::-1])):
            x0, x1 = ax.hspan(e0, e1)
            m.add('slab', f'slab_t{i}_{k + 1:02d}', (x0, x1, y0, y1, ax.w(b), ax.w(a)),
                  ('FRONT', 'BACK'), src, tower=i, floor=k + 1)
    for s in front.setbacks:
        x0, x1 = ax.hspan(s['box'][0], s['box'][2])
        y0, y1, src = depths[s['tower']]
        m.add('setback', f"setback_t{s['tower']}_{s['side']}",
              (x0, x1, y0, y1, ax.w(s['box'][3]), ax.w(s['box'][1])), ('FRONT',), src,
              tower=s['tower'], side=s['side'])


def _roof(m: Model, front: Elevation, els, plan, ax: Axis, depths) -> None:
    top = m.axes.get('TOP')
    for n, ph in enumerate(front.penthouses):
        x0, x1 = ax.hspan(ph['box'][0], ph['box'][2])
        ty0, ty1, _ = depths[ph['tower']]
        z0, z1 = ax.w(ph['box'][3]), ax.w(ph['box'][1])
        ys, src = None, 'assumed'
        if plan is not None:
            rows = P.box_rows(plan, int(top.u(x0)), int(top.u(x1)), (int(top.v(ty1)), int(top.v(ty0))))
            if rows:
                ys, src = (top.w(rows[1]), top.w(rows[0])), 'top'
        if ys is None:
            for name in ('RIGHT', 'LEFT'):
                if name in els and els[name].penthouses:
                    b = els[name].penthouses[0]['box']
                    ys, src = m.axes[name].hspan(b[0], b[2]), 'side'
                    break
        if ys is None:
            d = 0.33 * (ty1 - ty0)
            ys = ((ty0 + ty1 - d) / 2, (ty0 + ty1 + d) / 2)
        side = [(b[2] - b[0]) / m.axes[v].s for v in ('RIGHT', 'LEFT') if v in els
                for b in (p['box'] for p in els[v].penthouses[:1])]
        if src == 'top' and side:
            m.compare(f'penthouse_{n}_depth_m', ys[1] - ys[0], 'top', float(np.mean(side)), 'side')
        m.add('penthouse', f'penthouse_{n}', (x0, x1, ys[0], ys[1], z0, z1),
              ('FRONT', 'BACK', 'RIGHT', 'LEFT', 'TOP'), src, tower=ph['tower'])
    for n, rail in enumerate(front.railings):
        i = rail['tower']
        tw = front.towers[i]
        x0, x1 = ax.hspan(*tw.edges[0])
        y0, y1, src = depths[i]
        z0 = ax.w(tw.roof)
        posts_y: list = []
        for name in ('RIGHT', 'LEFT'):
            if name in els and els[name].railings and not posts_y:
                posts_y = [round(float(m.axes[name].h(u)), 3) for u in els[name].railings[0]['posts']]
        m.add('railing', f'railing_t{i}', (x0, x1, y0, y1, z0, z0 + (rail['box'][3] - rail['box'][1]) / ax.sv),
              ('FRONT', 'BACK', 'RIGHT', 'LEFT', 'TOP'), src, tower=i,
              posts_x_m=[h for h in (round(float(ax.h(u)), 3) for u in rail['posts']) if x0 < h < x1],
              posts_y_m=[h for h in posts_y if y0 < h < y1])


def _built_rows(plan, u0: int, u1: int) -> tuple[int, int] | None:
    u0, u1 = max(0, u0), min(plan.built.shape[1], u1)
    if u1 - u0 < 4:
        return None
    frac = plan.built[:, u0:u1].mean(axis=1)
    spans = [r for r in runs(frac > 0.3) if r[1] - r[0] > 8]
    return (spans[0][0], spans[-1][1]) if spans else None


def _cradle_profiles(m: Model, front: Elevation, els: dict, ax: Axis) -> list[dict]:
    """Section profile of every support, in metres, from whichever face-on view shows it whole.

    FRONT and BACK see the same cradle from opposite sides; sunlit concrete can fade into the
    backdrop in one of them, so the taller (more complete) outline wins, seated on FRONT's soffit.
    """
    def world(c, axis):
        poly = [[round(float(axis.h(u)), 3), round(float(axis.w(v)), 3)] for u, v in c['poly']]
        x0, x1 = axis.hspan(c['box'][0], c['box'][2])
        return (x0, x1, axis.w(c['box'][3]), axis.w(c['box'][1])), poly

    back = [world(c, m.axes['BACK']) for c in els['BACK'].cradles] if 'BACK' in els else []
    out = []
    for c in front.cradles:
        box, poly = world(c, ax)
        source = 'FRONT'
        for other, shape in back:
            same = abs((other[0] + other[1]) - (box[0] + box[1])) / 2 < 0.6 * (box[1] - box[0])
            if same and other[3] - other[2] > 1.15 * (box[3] - box[2]):
                lift = box[2] - other[2]
                box = (other[0], other[1], box[2], other[3] + lift)
                poly = [[x, round(z + lift, 3)] for x, z in shape]
                source = 'BACK'
        mirrored = bool(c.get('mirrored')) and source == 'FRONT'
        if mirrored:
            m.warnings.append(f"cradle_t{c['tower']}_{c['side']}: too faint to outline; mirrored from the other support")
        out.append({'box': box, 'poly': poly, 'tower': c['tower'], 'side': c['side'], 'profile_from': source,
                    'inferred': mirrored})
    return out


def _spans(m: Model, front: Elevation, els, plan, ax: Axis, depths) -> None:
    top = m.axes.get('TOP')
    mean_d = float(np.mean([b - a for a, b, _ in depths])) if depths else 8.0
    for n, sp in enumerate(front.spans):
        x0, x1 = ax.hspan(sp['box'][0], sp['box'][2])
        z0, z1 = ax.w(sp['box'][3]), ax.w(sp['box'][1])
        ys, src = None, 'assumed'
        if plan is not None and plan.water and sp['kind'] == 'pool':
            waters = [top.hspan(w[0], w[2]) for w in plan.water]
            w = plan.water[_match(x0, x1, waters)]
            ys, src = (top.w(w[3]), top.w(w[1])), 'top'
        if ys is None:
            ys = (-0.38 * mean_d, 0.38 * mean_d)
        extra = {'kind': 'acrylic_pool' if sp['kind'] == 'pool' else 'bridge'}
        if sp.get('level') is not None:
            extra['water_z_m'] = round(float(ax.w(sp['level'])), 3)
        m.add('span', f'span_{n}', (x0, x1, ys[0], ys[1], z0, z1), ('FRONT', 'BACK', 'TOP'), src, **extra)
    for c in _cradle_profiles(m, front, els, ax):
        x0, x1, z0, z1 = c['box']
        ys, src = None, 'assumed'
        if plan is not None:
            rows = _built_rows(plan, int(top.u(x0)), int(top.u(x1)))
            if rows:
                ys, src = (top.w(rows[1]), top.w(rows[0])), 'top'
        if ys is None:
            ys = (-0.4 * mean_d, 0.4 * mean_d)
        m.add('cradle', f"cradle_t{c['tower']}_{c['side']}", (x0, x1, ys[0], ys[1], z0, z1),
              (c['profile_from'], 'TOP'), src, tower=c['tower'], side=c['side'], profile_from=c['profile_from'],
              poly_xz_m=c['poly'], **({'inferred': 'mirrored from the opposite support'} if c['inferred'] else {}))
    for b in front.bearings:
        x0, x1 = ax.hspan(b['box'][0], b['box'][2])
        z0, z1 = ax.w(b['box'][3]), ax.w(b['box'][1])
        host = next((e for e in m.of('cradle') if e['tower'] == b['tower'] and e['side'] == b['side']), None)
        yc = (host['aabb_m'][2] + host['aabb_m'][3]) / 2 if host else 0.0
        r = (x1 - x0) / 2
        # hidden in every view except as a front silhouette: a round puck under the cradle centre
        m.add('bearing', f"bearing_t{b['tower']}_{b['side']}", (x0, x1, yc - r, yc + r, z0, z1),
              ('FRONT', 'BACK'), 'assumed', tower=b['tower'], side=b['side'])
    for n, link in enumerate(front.links):
        x0, x1 = ax.hspan(link['box'][0], link['box'][2])
        m.add('link', f'link_{n}', (x0, x1, -0.25 * mean_d, 0.25 * mean_d, 0.0, ax.w(link['box'][1])),
              ('FRONT', 'BACK'), 'assumed')


def _plinth(m: Model, front: Elevation, els, plan, ax: Axis, depths) -> None:
    if not front.plinth:
        return
    x0, x1 = ax.hspan(front.plinth[0], front.plinth[2])
    z0 = ax.w(front.plinth[3])
    d, src = None, 'assumed'
    if plan is not None and plan.plinth:
        px0, py0, px1, py1 = plan.plinth
        top = m.axes['TOP']
        d, src = (py1 - py0) / top.sv, 'top'
        yc = top.w((py0 + py1) / 2)
        m.compare('plinth_width_m', x1 - x0, 'front', (px1 - px0) / top.s, 'top')
    else:
        yc = 0.0
        for n in ('RIGHT', 'LEFT'):
            if n in els and els[n].plinth:
                d, src = (els[n].plinth[2] - els[n].plinth[0]) / m.axes[n].s, 'side'
                break
    if d is None:
        d = 1.4 * float(np.mean([b - a for a, b, _ in depths]))
    m.add('plinth', 'plinth', (x0, x1, yc - d / 2, yc + d / 2, z0, 0.0),
          ('FRONT', 'BACK', 'RIGHT', 'LEFT', 'TOP'), src)


FACE_OF_VIEW = {'FRONT': 'front', 'BACK': 'back', 'RIGHT': 'right', 'LEFT': 'left'}


def _modules(m: Model, mods: dict, front: Elevation, ax: Axis) -> None:
    """Put each view's facade modules on the matching face plane of its tower / volume."""
    tower_x = [ax.hspan(t.x0, t.x1) for t in front.towers]
    for view, items in mods.items():
        axis, face = m.axes[view], FACE_OF_VIEW[view]
        for it in items:
            bx0, by0, bx1, by1 = it['box']
            a, b = axis.hspan(bx0, bx1)
            z0, z1 = axis.w(by1), axis.w(by0)
            if it.get('host') == 'link':
                ti = it['tower']                                # the gap the connector closes
            elif view in ('FRONT', 'BACK'):
                ti = _match(a, b, tower_x)
            else:
                ti = len(front.towers) - 1 if view == 'RIGHT' else 0
            cls = it['kind']
            host = it.get('host')
            if host in ('penthouse', 'link'):
                pool = [e for e in m.of(host) if host == 'link' or e['tower'] == ti]
                if not pool:
                    continue
                if view in ('FRONT', 'BACK'):
                    pool = [pool[_match(a, b, [tuple(e['aabb_m'][:2]) for e in pool])]]
                body = pool[0]['aabb_m']
            else:
                parts = [e['aabb_m'] for e in m.of('tower') if e['tower'] == ti]
                body = next((p for p in parts if p[4] - 0.2 <= (z0 + z1) / 2 <= p[5]), parts[0])
            if view in ('FRONT', 'BACK'):
                y = body[2] if view == 'FRONT' else body[3]
                box = (a, b, y, y, z0, z1)
            else:
                x = body[1] if view == 'RIGHT' else body[0]
                box = (x, x, a, b, z0, z1)
            extra: dict = {'tower': ti, 'floor': it['floor'], 'bay': it['bay'], 'face': face}
            if it.get('mullions'):
                extra['mullions_m'] = [round(float(axis.h(u)), 3) for u in it['mullions']]
            if it.get('rail') is not None:
                extra['rail_z_m'] = round(float(axis.w(it['rail'])), 3)
            if it.get('fins'):
                extra['fins'] = it['fins']
            if it.get('style'):
                extra['style'] = it['style']
            if host:
                extra['host'] = host
            level = 'roof' if it['floor'] < 0 else 'f%02d' % it['floor']
            owner = f'link{ti}' if host == 'link' else f't{ti}'
            where = f"{owner}_{level}_{face}_b{it['bay']:02d}"
            m.add(cls, f'{cls}_{where}', box, (view,), 'face', **extra)


def fuse(els: dict, plan, mods: dict, height_m: float = 0.0) -> Model:
    """els: {view name: Elevation}; plan: Plan or None; mods: {view name: facade modules}."""
    front = els['FRONT']
    if not front.towers:
        raise ValueError('no building mass with repeating floor slabs was found in the FRONT view')
    m = Model()
    ax = front_axis(front, height_m)
    m.axes['FRONT'] = ax
    for name in ('BACK', 'RIGHT', 'LEFT'):
        if name in els and els[name].towers:
            m.axes[name] = elevation_axis(name, els[name], front, ax)
        else:
            els = {k: v for k, v in els.items() if k != name}
            mods = {k: v for k, v in mods.items() if k != name}
    if plan is not None and (plan.extent[2] - plan.extent[0]) < 8:
        plan = None
    depths = _tower_depths(m, front, els, plan, ax)
    _orient_sides(m, els, front, ax, plan, depths)
    _masses(m, front, ax, depths)
    _roof(m, front, els, plan, ax, depths)
    _spans(m, front, els, plan, ax, depths)
    _plinth(m, front, els, plan, ax, depths)
    _modules(m, mods, front, ax)
    _cross_checks(m, els, front, ax)
    _cut_by_frame(m, els)
    return m


def _cut_by_frame(m: Model, els: dict) -> None:
    """A tower that reaches the edge of its panel is cropped there, so its size is only a lower bound."""
    for name, el in els.items():
        v = el.view
        left, right = v.pad * v.k, v.img.shape[1] - v.pad * v.k
        for i, t in enumerate(el.towers):
            for side, cut in (('left', t.edges[0][0] <= left + 2 * v.k), ('right', t.edges[0][1] >= right - 2 * v.k)):
                if cut:
                    m.warnings.append(f'{name} view: tower {i} is cut by the {side} image edge; '
                                      'its width there is a lower bound')


def _cross_checks(m: Model, els: dict, front: Elevation, ax: Axis) -> None:
    """How well independent views agree with each other (smaller is better)."""
    ref = sorted(ax.w((a + b) / 2) for a, b in front.towers[0].slabs)
    z = {}
    for n in ('BACK', 'RIGHT', 'LEFT'):
        if n not in els:
            continue
        a = m.axes[n]
        got = sorted(a.w((p + q) / 2) for p, q in els[n].towers[0].slabs)
        err = [min(abs(g - r) for r in ref) for g in got]
        z[n] = {'slabs': len(got), 'rms_m': round(float(np.sqrt(np.mean(np.square(err)))), 3)}
    if z:
        m.checks['slab_height_vs_front'] = z
    if 'BACK' in els and len(els['BACK'].towers) == len(front.towers):
        a = m.axes['BACK']
        got = sorted(a.h(u) for t in els['BACK'].towers for u in (t.x0, t.x1))
        want = sorted(ax.h(u) for t in front.towers for u in (t.x0, t.x1))
        m.checks['tower_edges_back_vs_front_rms_m'] = round(float(np.sqrt(np.mean(np.square(
            np.subtract(got, want))))), 3)
