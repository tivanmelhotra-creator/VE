"""Blender geometry builders for the 14 version-1 VE blocks (sdk/mograph/film/blocks.py).

Every builder takes (ctx, bid, at, params, mats) and registers every created object via
ctx.add(obj, bid, f'{bid}.{tag}', ...), so cues in film.json animate blocks without scene.py.
"""
import math
from pathlib import Path

from . import lib as L

ROLE_HEX = {
    'tension': '#168ad5',
    'compression': '#e6513b',
    'uplift': '#ed613b',
    'restraint': '#008974',
    'load': '#f59e0b',
}


def _vadd(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _palette():
    return {
        'concrete': L.material('blk_concrete', '#d8d2c6', rough=0.78, noise=0.05),
        'slab': L.material('blk_slab', '#cbc4b6', rough=0.80, noise=0.04),
        'plinth': L.material('blk_plinth', '#c4bdb0', rough=0.84, noise=0.03),
        'steel': L.material('blk_steel', '#2f4858', rough=0.35, metal=0.82),
        'rebar': L.material('blk_rebar', '#4b5563', rough=0.38, metal=0.85),
        'frame': L.material('blk_frame', '#262b31', rough=0.40, metal=0.65),
        'glass': L.material('blk_glass', '#9bc4d8', rough=0.08, alpha=0.32),
        'wood': L.material('blk_wood', '#c29263', rough=0.62, grain=(1, 1, 8)),
        'accent': L.material('blk_accent', '#e6513b', rough=0.45),
        'strip': L.material('blk_strip', '#008974', rough=0.55),
        'crack': L.material('blk_crack', '#1a1d21', rough=0.7),
        'roles': {k: L.material(f'blk_role_{k}', hx, rough=0.42) for k, hx in ROLE_HEX.items()},
    }



def _add_indexed(ctx, counts, obj, bid, tag, *extra, **kw):
    key = f'{bid}.{tag}'
    idx = counts.get(key, 0)
    counts[key] = idx + 1
    return ctx.add(obj, bid, key, f'{key}.{idx}', *extra, **kw)

def _corner_signs(code):
    return (1 if '+x' in code else -1), (1 if '+y' in code else -1)


def _build_plinth(ctx, bid, at, p, mats):
    w, d = p['size']
    h = p['height']
    obj = L.box(f'{bid}_base', _vadd(at, (0.0, 0.0, -h / 2)), (w, d, h), mats['plinth'], bevel=0.02)
    ctx.add(obj, bid, f'{bid}.base')


def _build_ground(ctx, bid, at, p, mats):
    # Studio already provides the seamless cyclorama floor at z=-0.46; register a subtle plinth-free anchor if custom z
    if abs(p['z'] - (-0.46)) > 0.05:
        s = p['size']
        obj = L.box(f'{bid}_ground', _vadd(at, (0.0, 0.0, p['z'] - 0.025)), (s, s, 0.05), mats['plinth'], bevel=0.0)
        ctx.add(obj, bid, f'{bid}.base')


def _build_rc_building(ctx, bid, at, p, mats):
    gx, gy = p['grid_x'], p['grid_y']
    storeys, sh = int(p['storeys']), float(p['storey_h'])
    sx, sy = _corner_signs(p['free_corner'])
    fc_x = max(gx) if sx > 0 else min(gx)
    fc_y = max(gy) if sy > 0 else min(gy)
    slab_t = 0.22
    col_w = 0.34
    beam_w, beam_h = 0.26, 0.30
    x0, x1 = min(gx) - 0.25, max(gx) + 0.25
    y0, y1 = min(gy) - 0.25, max(gy) + 0.25
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    sw, sd = x1 - x0, y1 - y0
    col_h = sh - slab_t - 0.006  # 3mm clearance top & bottom avoids G02 coplanar contact

    for s in range(storeys):
        z_bot = s * sh
        z_slab = (s + 1) * sh - slab_t / 2
        # Columns
        for ix, x in enumerate(gx):
            for iy, y in enumerate(gy):
                is_free = (abs(x - fc_x) < 1e-4 and abs(y - fc_y) < 1e-4)
                is_edge = (not is_free) and (abs(x - fc_x) < 1e-4 or abs(y - fc_y) < 1e-4) and (
                    (abs(x - fc_x) < 1e-4 and abs(y - fc_y) <= abs(gy[1] - gy[0]) + 1e-3) or
                    (abs(y - fc_y) < 1e-4 and abs(x - fc_x) <= abs(gx[1] - gx[0]) + 1e-3)
                )
                tag = 'corner_col' if is_free else ('edge_col' if is_edge else 'inner_col')
                c_obj = L.box(
                    f'{bid}_col_s{s}_{ix}_{iy}',
                    _vadd(at, (x, y, z_bot + col_h / 2 + 0.003)),
                    (col_w, col_w, col_h),
                    mats['concrete'],
                    bevel=0.012,
                )
                ctx.add(c_obj, bid, f'{bid}.col', f'{bid}.{tag}', f'{bid}.s{s}', f'{bid}.{s}', column=is_free)
        # Deflection field peaking at free corner (for deflect/sag cues)
        wx_span = max(0.5, abs(fc_x - cx))
        wy_span = max(0.5, abs(fc_y - cy))
        def _corner_sag(wx, wy, _wz, _ax=at[0], _ay=at[1]):
            ux = max(0.0, 1.0 - abs((wx - _ax) - fc_x) / wx_span)
            uy = max(0.0, 1.0 - abs((wy - _ay) - fc_y) / wy_span)
            return 0.16 * (ux * uy) ** 1.5
        # Slab (with sag shape key for deflect cue)
        sl = L.sag_box(f'{bid}_slab_s{s}', _vadd(at, (cx, cy, z_slab)), (sw, sd, slab_t), mats['slab'], _corner_sag, cuts=8)
        ctx.add(sl, bid, f'{bid}.slab', f'{bid}.corner_slab', f'{bid}.s{s}', f'{bid}.{s}')
        # Perimeter beams along X and Y (inset to avoid column/slab intersection)
        bz = z_slab - slab_t / 2 - beam_h / 2 - 0.003
        for y in (min(gy), max(gy)):
            for i in range(len(gx) - 1):
                lx = (gx[i + 1] - gx[i]) - col_w - 0.01
                if lx > 0.1:
                    mx = (gx[i] + gx[i + 1]) / 2
                    is_cb = (abs(y - fc_y) < 1e-4) and (abs(gx[i] - fc_x) < 1e-4 or abs(gx[i + 1] - fc_x) < 1e-4)
                    if is_cb:
                        bm = L.sag_box(f'{bid}_bx_s{s}_{i}_{y:.1f}', _vadd(at, (mx, y, bz)), (lx, beam_w, beam_h),
                                       mats['concrete'], _corner_sag, cuts=8)
                    else:
                        bm = L.box(f'{bid}_bx_s{s}_{i}_{y:.1f}', _vadd(at, (mx, y, bz)), (lx, beam_w, beam_h),
                                   mats['concrete'], bevel=0.008)
                    ctx.add(bm, bid, f'{bid}.beam', *([f'{bid}.corner_beam'] if is_cb else []), f'{bid}.s{s}', f'{bid}.{s}')
        for x in (min(gx), max(gx)):
            for j in range(len(gy) - 1):
                ly = (gy[j + 1] - gy[j]) - col_w - 0.01
                if ly > 0.1:
                    my = (gy[j] + gy[j + 1]) / 2
                    is_cb = (abs(x - fc_x) < 1e-4) and (abs(gy[j] - fc_y) < 1e-4 or abs(gy[j + 1] - fc_y) < 1e-4)
                    if is_cb:
                        bm = L.sag_box(f'{bid}_by_s{s}_{j}_{x:.1f}', _vadd(at, (x, my, bz)), (beam_w, ly, beam_h),
                                       mats['concrete'], _corner_sag, cuts=8)
                    else:
                        bm = L.box(f'{bid}_by_s{s}_{j}_{x:.1f}', _vadd(at, (x, my, bz)), (beam_w, ly, beam_h),
                                   mats['concrete'], bevel=0.008)
                    ctx.add(bm, bid, f'{bid}.beam', *([f'{bid}.corner_beam'] if is_cb else []), f'{bid}.s{s}', f'{bid}.{s}')
        # Simple recessed corner glazing when facade=True
        if p['facade']:
            gz = z_bot + sh * 0.45
            gh = sh - slab_t - beam_h - 0.12
            if gh > 0.3:
                gl = L.box(
                    f'{bid}_gl_s{s}',
                    _vadd(at, (fc_x - sx * 0.9, fc_y - sy * 0.08, gz)),
                    (1.4, 0.03, gh),
                    mats['glass'],
                    bevel=0.0,
                )
                ctx.add(gl, bid, f'{bid}.facade', f'{bid}.corner_glass', f'{bid}.s{s}', f'{bid}.{s}')
        # Stiff shear core opposite free corner + interior partition
        core_x = cx - sx * (sw * 0.22)
        core_y = cy - sy * (sd * 0.22)
        core_obj = L.box(
            f'{bid}_core_s{s}',
            _vadd(at, (core_x, core_y, z_bot + col_h / 2 + 0.003)),
            (1.1, 0.22, col_h),
            mats['concrete'],
            bevel=0.008,
        )
        ctx.add(core_obj, bid, f'{bid}.core', f'{bid}.s{s}', f'{bid}.{s}')
        int_obj = L.box(
            f'{bid}_int_s{s}',
            _vadd(at, (cx, cy, z_bot + col_h / 2 + 0.003)),
            (0.14, max(0.8, sd * 0.35), col_h - 0.04),
            mats['slab'],
            bevel=0.006,
        )
        ctx.add(int_obj, bid, f'{bid}.interior', f'{bid}.s{s}', f'{bid}.{s}')

    if p['roof']:
        rz = storeys * sh + 0.22
        parapet_h, parapet_t = 0.40, 0.16
        for name, pos, size in (
            ('n', (cx, y1 - parapet_t / 2 - 0.01, rz), (sw - 0.04, parapet_t, parapet_h)),
            ('s', (cx, y0 + parapet_t / 2 + 0.01, rz), (sw - 0.04, parapet_t, parapet_h)),
            ('e', (x1 - parapet_t / 2 - 0.01, cy, rz), (parapet_t, sd - 2 * parapet_t - 0.04, parapet_h)),
            ('w', (x0 + parapet_t / 2 + 0.01, cy, rz), (parapet_t, sd - 2 * parapet_t - 0.04, parapet_h)),
        ):
            po = L.box(f'{bid}_parapet_{name}', _vadd(at, pos), size, mats['slab'], bevel=0.01)
            ctx.add(po, bid, f'{bid}.roof')


def _build_wall_opening(ctx, bid, at, p, mats, name_prefix=None, extra_tags=()):
    pfx = name_prefix or bid
    w, h = p['size']
    t = p['thickness']
    ox, oz, ow, oh = p['opening']
    # Four wall strips around the opening (clean non-overlapping boxes)
    left_w = max(0.08, (ox - ow / 2) - (-w / 2))
    right_w = max(0.08, (w / 2) - (ox + ow / 2))
    parts = [
        ('left', (-w / 2 + left_w / 2, 0.0, h / 2), (left_w - 0.004, t, h)),
        ('right', (w / 2 - right_w / 2, 0.0, h / 2), (right_w - 0.004, t, h)),
    ]
    if oz > 0.05:
        parts.append(('sill', (ox, 0.0, oz / 2), (ow, t, oz - 0.004)))
    top_h = h - (oz + oh)
    if top_h > 0.05:
        parts.append(('lintel', (ox, 0.0, oz + oh + top_h / 2), (ow, t, top_h - 0.004)))
    def _lintel_sag(wx, _wy, _wz, _ax=at[0]):
        u = max(0.0, 1.0 - abs((wx - _ax) - ox) / max(0.1, ow / 2))
        return 0.06 * (u * u)
    for tag, pos, sz in parts:
        if tag == 'lintel':
            obj = L.sag_box(f'{pfx}_wall_{tag}', _vadd(at, pos), sz, mats['concrete'], _lintel_sag, cuts=6)
        else:
            obj = L.box(f'{pfx}_wall_{tag}', _vadd(at, pos), sz, mats['concrete'], bevel=0.008)
        ctx.add(obj, bid, f'{bid}.wall', *extra_tags)
    if p['fill'] != 'void':
        fw = float(p.get('frame', 0.0))
        if fw > 0.0:
            fy = p['recess']
            for ftag, fpos, fsz in (
                ('top', (ox, fy, oz + oh - fw / 2), (ow, fw * 1.4, fw)),
                ('bot', (ox, fy, oz + fw / 2), (ow, fw * 1.4, fw)),
                ('left', (ox - ow / 2 + fw / 2, fy, oz + oh / 2), (fw, fw * 1.4, max(0.02, oh - 2 * fw))),
                ('right', (ox + ow / 2 - fw / 2, fy, oz + oh / 2), (fw, fw * 1.4, max(0.02, oh - 2 * fw))),
            ):
                fobj = L.box(f'{pfx}_frame_{ftag}', _vadd(at, fpos), fsz, mats['steel'], bevel=0.004)
                ctx.add(fobj, bid, f'{bid}.frame', *extra_tags)
        mat = mats['glass'] if p['fill'] == 'glass' else mats['wood']
        thick = 0.025 if p['fill'] == 'glass' else 0.06
        pane = L.box(f'{pfx}_fill', _vadd(at, (ox, p['recess'], oz + oh / 2)),
                     (ow - 2 * p['frame'] - 0.01, thick, oh - 2 * p['frame'] - 0.01), mat, bevel=0.0)
        ctx.add(pane, bid, f'{bid}.glass' if p['fill'] == 'glass' else f'{bid}.frame', *extra_tags)


def _build_penthouse(ctx, bid, at, p, mats):
    w, d, h = p['size']
    t = 0.18
    for tag, pos, sz in (
        ('back', (0.0, d / 2 - t / 2, h / 2), (w, t, h)),
        ('left', (-w / 2 + t / 2, 0.0, h / 2), (t, d - 2 * t - 0.01, h)),
        ('right', (w / 2 - t / 2, 0.0, h / 2), (t, d - 2 * t - 0.01, h)),
        ('roof', (0.0, 0.0, h + 0.08), (w + 0.16, d + 0.16, 0.14)),
    ):
        obj = L.box(f'{bid}_{tag}', _vadd(at, pos), sz, mats['concrete'], bevel=0.01)
        ctx.add(obj, bid, f'{bid}.roof' if tag == 'roof' else f'{bid}.wall')
    if p['window']:
        _build_wall_opening(ctx, bid, _vadd(at, (0.0, -d / 2 + t / 2, 0.0)),
                            {'size': [w - 2 * t - 0.02, h], 'thickness': t,
                             'opening': [0.0, h * 0.25, w * 0.55, h * 0.5], 'fill': 'glass',
                             'recess': 0.05, 'frame': 0.04}, mats,
                            name_prefix=f'{bid}_front', extra_tags=(f'{bid}.window',))
    if p.get('door'):
        dw, dh = min(0.95, w * 0.32), min(2.05, h * 0.82)
        door = L.box(f'{bid}_door', _vadd(at, (w / 2 - t / 2 + 0.02, -d * 0.15, dh / 2 + 0.01)),
                     (0.06, dw, dh), mats['wood'], bevel=0.008)
        ctx.add(door, bid, f'{bid}.door')


def _build_rebar_cage(ctx, bid, at, p, mats):
    counts = {}
    a, b = _vadd(at, p['a']), _vadd(at, p['b'])
    sw, sh = p['section']
    dx, dy, dz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    length = max(0.2, math.sqrt(dx * dx + dy * dy + dz * dz))
    ux, uy = dx / length, dy / length
    px, py = -uy, ux  # horizontal perpendicular
    for row_name, count, z_off in (('top', int(p['top']), sh / 2), ('bot', int(p['bottom']), -sh / 2)):
        for i in range(count):
            frac = (i / max(1, count - 1) - 0.5) if count > 1 else 0.0
            off = (px * frac * sw, py * frac * sw, z_off)
            bar = L.cylinder(f'{bid}_{row_name}_{i}', _vadd(a, off), _vadd(b, off), 0.022, mats['rebar'], sides=10)
            _add_indexed(ctx, counts, bar, bid, 'bars')
    steps = max(2, int(length / p['stirrup_step']))
    for k in range(steps + 1):
        u = k / steps
        cx, cy, cz = a[0] + dx * u, a[1] + dy * u, a[2] + dz * u
        pts = [
            (cx - px * sw / 2, cy - py * sw / 2, cz - sh / 2),
            (cx + px * sw / 2, cy + py * sw / 2, cz - sh / 2),
            (cx + px * sw / 2, cy + py * sw / 2, cz + sh / 2),
            (cx - px * sw / 2, cy - py * sw / 2, cz + sh / 2),
        ]
        st = L.tube(f'{bid}_st_{k}', pts, 0.014, mats['steel'], closed=True)
        _add_indexed(ctx, counts, st, bid, 'stirrups')


def _build_anchor_bars(ctx, bid, at, p, mats):
    counts = {}
    pts = [_vadd(at, pt) for pt in p['path']]
    cnt = int(p['count'])
    for i in range(cnt):
        off = (i - (cnt - 1) / 2) * (p['radius'] * 3.0)
        shifted = [(q[0], q[1] + off, q[2]) for q in pts]
        bar = L.tube(f'{bid}_bar_{i}', shifted, p['radius'], mats['roles']['restraint'])
        _add_indexed(ctx, counts, bar, bid, 'bar')


def _build_steel_jacket(ctx, bid, at, p, mats):
    counts = {}
    cx, cy, cz = _vadd(at, p['column'])
    h = float(p['height'])
    r = 0.22
    base = L.box(f'{bid}_base', (cx, cy, cz + 0.03), (0.62, 0.62, 0.06), mats['steel'], bevel=0.008)
    ctx.add(base, bid, f'{bid}.base')
    for idx, (sx, sy) in enumerate(((-1, -1), (1, -1), (1, 1), (-1, 1))):
        ang = L.box(f'{bid}_ang_{idx}', (cx + sx * r, cy + sy * r, cz + h / 2 + 0.04),
                    (0.06, 0.06, h - 0.08), mats['steel'], bevel=0.005)
        _add_indexed(ctx, counts, ang, bid, 'angles')
    nb = int(p['battens'])
    for k in range(nb):
        z = cz + (k + 0.5) * h / nb
        for side, pos, sz in (
            ('n', (cx, cy + r + 0.035, z), (2 * r + 0.06, 0.025, 0.10)),
            ('s', (cx, cy - r - 0.035, z), (2 * r + 0.06, 0.025, 0.10)),
            ('e', (cx + r + 0.035, cy, z), (0.025, 2 * r + 0.06, 0.10)),
            ('w', (cx - r - 0.035, cy, z), (0.025, 2 * r + 0.06, 0.10)),
        ):
            st = L.box(f'{bid}_bat_{k}_{side}', pos, sz, mats['steel'], bevel=0.004)
            _add_indexed(ctx, counts, st, bid, 'battens')
            b_off = 0.02 if side in ('n', 'e') else -0.02
            b_pos = (pos[0], pos[1] + b_off, z) if side in ('n', 's') else (pos[0] + b_off, pos[1], z)
            bolt = L.box(f'{bid}_bolt_{k}_{side}', b_pos, (0.035, 0.035, 0.035), mats['accent'], bevel=0.005)
            _add_indexed(ctx, counts, bolt, bid, 'bolts')


def _build_x_brace(ctx, bid, at, p, mats):
    counts = {}
    (x0, y0), (x1, y1) = p['bay']
    z0, sh, storeys = float(p['z0']), float(p['storey_h']), int(p['storeys'])
    mat = mats['roles']['restraint']
    for s in range(storeys):
        za = z0 + s * sh + 0.08
        zb = z0 + (s + 1) * sh - 0.08
        p00, p10 = _vadd(at, (x0, y0, za)), _vadd(at, (x1, y1, za))
        p01, p11 = _vadd(at, (x0, y0, zb)), _vadd(at, (x1, y1, zb))
        d1 = L.cylinder(f'{bid}_d1_s{s}', p00, p11, 0.065, mat, sides=12)
        d2 = L.cylinder(f'{bid}_d2_s{s}', p10, p01, 0.065, mat, sides=12)
        _add_indexed(ctx, counts, d1, bid, 'bars')
        _add_indexed(ctx, counts, d2, bid, 'bars')
        if p['gusset']:
            dx_b, dy_b = abs(x1 - x0), abs(y1 - y0)
            g_size = (0.30, 0.035, 0.30) if dx_b >= dy_b else (0.035, 0.30, 0.30)
            for gname, gp in (('g00', p00), ('g10', p10), ('g01', p01), ('g11', p11)):
                g = L.box(f'{bid}_{gname}_s{s}', gp, g_size, mats['steel'], bevel=0.006)
                _add_indexed(ctx, counts, g, bid, 'gussets')
    for idx, (px, py) in enumerate(((x0, y0), (x1, y1))):
        post = L.cylinder(f'{bid}_post_{idx}', _vadd(at, (px, py, z0)),
                          _vadd(at, (px, py, z0 + storeys * sh)), 0.07, mats['steel'], sides=12)
        _add_indexed(ctx, counts, post, bid, 'posts')


def _build_glazing_head(ctx, bid, at, p, mats):
    w = float(p['width'])
    slab = L.box(f'{bid}_slab', _vadd(at, (0.0, 0.0, 1.48)), (w + 0.3, 0.45, 0.24), mats['slab'], bevel=0.012)
    ctx.add(slab, bid, f'{bid}.slab')
    track = L.box(f'{bid}_track', _vadd(at, (0.0, 0.0, 1.30)), (w + 0.08, 0.14, 0.10), mats['frame'], bevel=0.006)
    ctx.add(track, bid, f'{bid}.track')
    gap = 0.06 if p['mode'] == 'sliding' else 0.005
    pane_h = 1.20 - gap
    pane = L.box(f'{bid}_pane', _vadd(at, (0.0, 0.0, pane_h / 2 + 0.02)), (w, 0.03, pane_h), mats['glass'], bevel=0.0)
    ctx.add(pane, bid, f'{bid}.pane')
    if p['mode'] == 'sliding':
        strip = L.box(f'{bid}_strip', _vadd(at, (0.0, 0.0, 1.22)), (w, 0.05, 0.04), mats['strip'], bevel=0.004)
        ctx.add(strip, bid, f'{bid}.strip')
    else:
        cr = L.cracks(f'{bid}_cracks', _vadd(at, (0.0, -0.02, 1.18)), 'xz', mats['crack'], reach=0.8)
        ctx.add(cr, bid, f'{bid}.cracks')


def _build_force_arrow(ctx, bid, at, p, mats):
    a, b = _vadd(at, p['a']), _vadd(at, p['b'])
    mat = mats['roles'][p['role']]
    if p['form'] == 'flat':
        arr = L.flat_arrow(f'{bid}_arr', a, b, 0.18, 0.05, mat)
        arr['ve_grow_x'] = 1
        ctx.add(arr, bid, f'{bid}.stem', f'{bid}.tip', annotation=True)
    else:
        stem, tip = L.arrow(f'{bid}_arr', [a, b], 0.065, mat)
        ctx.add(stem, bid, f'{bid}.stem', annotation=True)
        ctx.add(tip, bid, f'{bid}.tip', annotation=True)


def _build_moment_ring(ctx, bid, at, p, mats):
    c = _vadd(at, p['centre'])
    r = float(p['radius'])
    pts = []
    for k in range(25):
        ang = math.radians(-140 + 280 * k / 24)
        if p['axis'] == 'z':
            pts.append((c[0] + r * math.cos(ang), c[1] + r * math.sin(ang), c[2]))
        elif p['axis'] == 'y':
            pts.append((c[0] + r * math.cos(ang), c[1], c[2] + r * math.sin(ang)))
        else:
            pts.append((c[0], c[1] + r * math.cos(ang), c[2] + r * math.sin(ang)))
    ring = L.tube(f'{bid}_ring', pts, 0.04, mats['roles']['compression'])
    ctx.add(ring, bid, f'{bid}.ring', annotation=True)


def _build_arc_ribbon(ctx, bid, at, p, mats):
    c = _vadd(at, p['centre'])
    body, head = L.ribbon_arc(f'{bid}_arc', c, p['radius'], p['a0'], p['a1'], 0.24, 0.05, mats['roles']['compression'])
    ctx.add(body, bid, f'{bid}.body', annotation=True)
    ctx.add(head, bid, f'{bid}.head', annotation=True)


def _build_map_pin(ctx, bid, at, p, mats):
    head_pos = _vadd(at, p['at'])
    foot_pos = (head_pos[0], head_pos[1], at[2] + p['foot_z'])
    mat = mats['roles'][p['role']]
    stem = L.cylinder(f'{bid}_stem', foot_pos, head_pos, 0.04, mat, sides=12)
    ball = L.box(f'{bid}_ball', head_pos, (0.28, 0.28, 0.28), mat, bevel=0.11)
    ctx.add(stem, bid, f'{bid}.stem', annotation=True)
    ctx.add(ball, bid, f'{bid}.ball', annotation=True)



def _build_glb_model(ctx, bid, at, p, mats):
    w, d, h = p.get('size', [1.0, 1.0, 1.0])
    centre = _vadd(at, (0.0, 0.0, h / 2))
    parts_dir = getattr(ctx, 'parts_dir', None)
    path = parts_dir / p.get('file', 'model.glb') if parts_dir else None
    mesh = L.import_fitted(path, mats['steel'], (w, d, h)) if path and path.is_file() else None
    if mesh is None:
        print(f'[ve] glb_model {bid}: {path} not usable, drawing a placeholder box')
        obj = L.box(f'{bid}_glb', centre, (w, d, h), mats['steel'], bevel=0.01)
    else:
        obj = L.instance(f'{bid}_glb', mesh, centre)
    ctx.add(obj, bid, f'{bid}.mesh')

def _build_text3d(ctx, bid, at, p, mats):
    w, d, h = p.get('size', [2.0, 0.2, 0.6])
    ctx.add(L.box(f'{bid}_text', _vadd(at, (0.0, 0.0, h / 2)), (w, d, h), mats['roles'][p['role']], bevel=0.01), bid, f'{bid}.glyphs')

def _build_svg_extrude(ctx, bid, at, p, mats):
    w, d, h = p.get('size', [1.6, 0.15, 1.6])
    ctx.add(L.box(f'{bid}_svg', _vadd(at, (0.0, 0.0, h / 2)), (w, d, h), mats['roles'][p['role']], bevel=0.01), bid, f'{bid}.shape')

def _build_primitive(ctx, bid, at, p, mats):
    w, d, h = p.get('size', [1.0, 1.0, 1.0])
    ctx.add(L.box(f'{bid}_prim', _vadd(at, (0.0, 0.0, h / 2)), (w, d, h), mats['roles'][p['role']], bevel=0.02), bid, f'{bid}.body')

def _build_lathe(ctx, bid, at, p, mats):
    prof = p.get('profile', [[0.2, 0.0], [0.4, 1.0]])
    r = max(pt[0] for pt in prof)
    h = max(pt[1] for pt in prof)
    ctx.add(L.cylinder(f'{bid}_lathe', at, _vadd(at, (0.0, 0.0, h)), r, mats['roles'][p['role']], sides=int(p.get('segments', 24))), bid, f'{bid}.body')

def _build_tube_path(ctx, bid, at, p, mats):
    pts = [_vadd(at, q) for q in p['points']]
    ctx.add(L.tube(f'{bid}_tube', pts, float(p['radius']), mats['roles'][p['role']]), bid, f'{bid}.tube')

def _build_instances(ctx, bid, at, p, mats):
    counts = {}
    n, sp = int(p['count']), float(p['spacing'])
    w, d, h = p['size']
    cols = max(1, math.ceil(math.sqrt(n)))
    for i in range(n):
        if p['layout'] == 'circle':
            ang = 2 * math.pi * i / n
            x, y = math.cos(ang) * sp, math.sin(ang) * sp
        elif p['layout'] == 'line':
            x, y = (i - (n - 1) / 2) * sp, 0.0
        else:
            r, c = divmod(i, cols)
            x, y = (c - (cols - 1) / 2) * sp, (r - (math.ceil(n / cols) - 1) / 2) * sp
        _add_indexed(ctx, counts, L.box(f'{bid}_inst_{i}', _vadd(at, (x, y, h / 2)), (w, d, h), mats['steel'], bevel=0.008), bid, 'items')

def _build_particles(ctx, bid, at, p, mats):
    import random
    counts = {}
    rng = random.Random(int(p['seed']))
    sw, sd, sh = p['spread']
    r = float(p['radius']) * 2
    for i in range(int(p['count'])):
        pos = _vadd(at, ((rng.random() - 0.5) * sw, (rng.random() - 0.5) * sd, rng.random() * sh))
        _add_indexed(ctx, counts, L.box(f'{bid}_pt_{i}', pos, (r, r, r), mats['roles'][p['role']], bevel=r * 0.3), bid, 'dots')

def _build_device_mockup(ctx, bid, at, p, mats):
    w, d, h = p['size']
    ctx.add(L.box(f'{bid}_body', _vadd(at, (0.0, 0.0, h / 2)), (w, d, h), mats['frame'], bevel=0.02), bid, f'{bid}.body')
    ctx.add(L.box(f'{bid}_screen', _vadd(at, (0.0, -d / 2 - 0.005, h / 2)), (w * 0.9, 0.01, h * 0.9), mats['glass'], bevel=0.0), bid, f'{bid}.screen')

def _build_chart3d(ctx, bid, at, p, mats):
    counts = {}
    vals = [float(v) for v in p['values']]
    w = float(p['width'])
    ctx.add(L.box(f'{bid}_base', _vadd(at, (0.0, 0.0, 0.04)), (w + 0.3, 0.5, 0.08), mats['plinth'], bevel=0.01), bid, f'{bid}.base')
    step = w / max(1, len(vals))
    for i, vh in enumerate(vals):
        x = -w / 2 + step * (i + 0.5)
        _add_indexed(ctx, counts, L.box(f'{bid}_bar_{i}', _vadd(at, (x, 0.0, 0.08 + max(0.05, vh) / 2)), (step * 0.65, 0.28, max(0.05, vh)), mats['roles'][p['role']], bevel=0.01), bid, 'bars')

BUILDERS = {
    'rc_building': _build_rc_building,
    'wall_opening': _build_wall_opening,
    'penthouse': _build_penthouse,
    'rebar_cage': _build_rebar_cage,
    'anchor_bars': _build_anchor_bars,
    'steel_jacket': _build_steel_jacket,
    'x_brace': _build_x_brace,
    'glazing_head': _build_glazing_head,
    'force_arrow': _build_force_arrow,
    'moment_ring': _build_moment_ring,
    'arc_ribbon': _build_arc_ribbon,
    'map_pin': _build_map_pin,
    'plinth': _build_plinth,
    'ground': _build_ground,
    'glb_model': _build_glb_model,
    'text3d': _build_text3d,
    'svg_extrude': _build_svg_extrude,
    'primitive': _build_primitive,
    'lathe': _build_lathe,
    'tube_path': _build_tube_path,
    'instances': _build_instances,
    'particles': _build_particles,
    'device_mockup': _build_device_mockup,
    'chart3d': _build_chart3d,
}


def build_blocks(ctx, resolved_blocks):
    """Build all resolved blocks from film.compiled.json into the current Blender scene."""
    mats = _palette()
    for blk in resolved_blocks:
        BUILDERS[blk['type']](ctx, blk['id'], tuple(blk['at']), blk['params'], mats)
