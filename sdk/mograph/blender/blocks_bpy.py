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


def _palette(look=None):
    mood = (look or {}).get('mood', 'studio')
    warm_emit = 0.0 if mood == 'studio' else (0.35 if mood == 'golden_hour' else 0.72)
    return {
        'concrete': L.material('blk_concrete', '#dbd5ca', rough=0.84, noise=0.18, noise_scale=11.0, ao=0.34),
        'slab': L.material('blk_slab', '#cfc8bc', rough=0.86, noise=0.16, noise_scale=9.5, ao=0.36),
        'plinth': L.material('blk_plinth', '#c8c0b3', rough=0.88, noise=0.14, noise_scale=7.5, ao=0.28),
        'steel': L.material('blk_steel', '#d2d7dc', rough=0.22, metal=0.88, noise=0.03, noise_scale=22.0),
        'rebar': L.material('blk_rebar', '#4b5563', rough=0.38, metal=0.85),
        'frame': L.material('blk_frame', '#2c3239', rough=0.35, metal=0.68),
        'glass': L.material('blk_glass', '#384c57' if warm_emit == 0.0 else '#e6b87c', rough=0.04, metal=0.14, alpha=0.42, transmission=0.58, ior=1.52, emit=warm_emit),
        'balcony_glass': L.material('blk_balcony_glass', '#7b96a3', rough=0.05, alpha=0.38, transmission=0.6, ior=1.52),
        'interior_dark': L.material('blk_interior_dark', '#1e1c19', rough=0.95),
        'interior_room': L.material('blk_interior_room', '#2d2924', rough=0.92, ao=0.45),
        'interior_room_warm': L.material('blk_interior_room_warm', '#5c4935', rough=0.88, emit=0.16),
        'spandrel': L.material('blk_spandrel', '#343d4a', rough=0.55, metal=0.2),
        'tie': L.material('blk_tie', '#6f6a60', rough=0.9),
        'wood': L.material('blk_wood', '#d9c5a9', rough=0.68, noise=0.10, noise_scale=7.0, grain=(1, 6, 1), ao=0.22),
        'louver_wood': L.material('blk_louver_wood', '#9c6637', rough=0.52, noise=0.15, noise_scale=11.0, grain=(1, 10, 1), ao=0.28),
        'door_leaf': L.material('blk_door_leaf', '#aba69d', rough=0.72, noise=0.04, noise_scale=12.0),
        'door_jamb': L.material('blk_door_jamb', '#8b867d', rough=0.65),
        'acrylic': L.material('blk_acrylic', '#d4f1fa', rough=0.03, alpha=0.32, transmission=0.92, ior=1.49),
        'acrylic_edge': L.material('blk_acrylic_edge', '#4dc3f0', rough=0.15, alpha=0.82,
                                   emit=0.85 if mood == 'night' else (0.65 if mood == 'twilight' else 0.35)),
        'water': L.material('blk_water', '#52a4b5', rough=0.05, noise=0.18, noise_scale=6.0, alpha=0.68,
                            transmission=0.90, ior=1.333, emit=0.35 if mood == 'night' else (0.24 if mood == 'twilight' else 0.0)),
        'acrylic_rim': L.material('blk_acrylic_rim', '#cfeaf0', rough=0.12, alpha=0.85),
        'pool_tile': L.material('blk_pool_tile', '#e4e6df', rough=0.6),
        'stone': L.material('blk_stone', '#d8d3c6', rough=0.84, noise=0.13, noise_scale=10.0),
        'water_surface': L.material('blk_water_surface', '#52a4b5', rough=0.05, alpha=0.68, ior=1.333,
                                    transmission=0.90, veins='#e6fbff',
                                    emit=0.32 if mood == 'night' else (0.22 if mood == 'twilight' else 0.0)),
        'water_volume': L.material('blk_water_vol', '#2e7f91', rough=0.08, alpha=0.52, transmission=0.85, ior=1.333,
                                   emit=0.52 if mood == 'night' else (0.38 if mood == 'twilight' else 0.0)),
        'neoprene': L.material('blk_neoprene', '#1f2328', rough=0.88, metal=0.05),
        'terracotta': L.material('blk_terracotta', '#a64d36', rough=0.76, noise=0.12, noise_scale=12.0, ao=0.28),
        'slate_roof': L.material('blk_slate_roof', '#3b434d', rough=0.62, noise=0.10, noise_scale=10.0, ao=0.28),
        'brass': L.material('blk_brass', '#cfa24b', rough=0.24, metal=0.86, noise=0.03, noise_scale=18.0),
        'soil_top': L.material('blk_soil_top', '#7d634a', rough=0.92, alpha=0.45, noise=0.18, noise_scale=8.0),
        'soil_deep': L.material('blk_soil_deep', '#534336', rough=0.94, alpha=0.52, noise=0.18, noise_scale=7.0),
        'bedrock': L.material('blk_bedrock', '#3c4047', rough=0.90, alpha=0.65, noise=0.15, noise_scale=6.0),
        'mep_z0': L.material('blk_mep_z0', '#0c4a8a', rough=0.34, metal=0.25),
        'mep_z1': L.material('blk_mep_z1', '#1578c7', rough=0.32, metal=0.25),
        'mep_z2': L.material('blk_mep_z2', '#25a8d9', rough=0.30, metal=0.25),
        'mep_z3': L.material('blk_mep_z3', '#4fd1e8', rough=0.28, metal=0.20),
        'mep_z4': L.material('blk_mep_z4', '#88e8f5', rough=0.26, metal=0.15),
        'cab_glow': L.material('blk_cab_glow', '#f5c97a', rough=0.25, metal=0.1, emit=0.55),
        'teal_steel': L.material('blk_teal_steel', '#0a8a77', rough=0.34, metal=0.52, noise=0.03, noise_scale=14.0),
        'accent': L.material('blk_accent', '#e6513b', rough=0.40, emit=0.12),
        'strip': L.material('blk_strip', '#008974', rough=0.45, emit=0.08),
        'crack': L.material('blk_crack', '#1a1d21', rough=0.7),
        'roles': {k: L.material(f'blk_role_{k}', hx, rough=0.36, emit=0.10) for k, hx in ROLE_HEX.items()},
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
    pmat = mats.get(p.get('material', 'plinth'), mats['plinth'])
    obj = L.box(f'{bid}_base', _vadd(at, (0.0, 0.0, -h / 2)), (w, d, h), pmat, bevel=0.02)
    ctx.add(obj, bid, f'{bid}.base')


def _build_ground(ctx, bid, at, p, mats):
    # Studio already provides the seamless cyclorama floor at z=-0.46; register a subtle plinth-free anchor if custom z
    if abs(p['z'] - (-0.46)) > 0.05:
        s = p['size']
        obj = L.box(f'{bid}_ground', _vadd(at, (0.0, 0.0, p['z'] - 0.025)), (s, s, 0.05), mats['plinth'], bevel=0.0)
        ctx.add(obj, bid, f'{bid}.base')



def _rc_height(p):
    sh = float(p.get('storey_h', 3.2))
    return (float(p.get('ground_h') or 0) or sh) + (int(p.get('storeys', 3)) - 1) * sh


class _Notched:
    """A roof-level pool cuts its own recess: every box of the building loses the part inside `cuts`."""

    def __init__(self, ctx, cuts):
        self.ctx, self.cuts = ctx, cuts

    def __getattr__(self, name):
        return getattr(self.ctx, name)

    def add(self, obj, *tags, **kwargs):
        co = [v.co for v in obj.data.vertices]
        box = []
        for a in range(3):
            box += [obj.location[a] + min(c[a] for c in co), obj.location[a] + max(c[a] for c in co)]
        parts, cut = [box], False
        for k in self.cuts:
            rest_parts = []
            for b in parts:
                if not all(b[2 * a] < k[2 * a + 1] and b[2 * a + 1] > k[2 * a] for a in range(3)):
                    rest_parts.append(b)
                    continue
                cut, rest = True, list(b)
                for a in range(3):
                    lo, hi = 2 * a, 2 * a + 1
                    if rest[lo] < k[lo]:
                        piece = list(rest)
                        piece[hi] = k[lo]
                        rest_parts.append(piece)
                        rest[lo] = k[lo]
                    if rest[hi] > k[hi]:
                        piece = list(rest)
                        piece[lo] = k[hi]
                        rest_parts.append(piece)
                        rest[hi] = k[hi]
            parts = rest_parts
        if not cut:
            return self.ctx.add(obj, *tags, **kwargs)
        name, mat = obj.name, obj.data.materials[0]
        import bpy  # here: this module must stay importable without Blender
        bpy.data.objects.remove(obj, do_unlink=True)
        for i, b in enumerate(parts):
            size = tuple(b[2 * a + 1] - b[2 * a] for a in range(3))
            if size[0] > 0.02 and size[1] > 0.02 and size[2] > 0.01:
                at = tuple((b[2 * a] + b[2 * a + 1]) / 2 for a in range(3))
                self.ctx.add(L.box(f'{name}_n{i}', at, size, mat, bevel=0.004), *tags, **kwargs)
        return None


def _block_world_aabb(blk):
    at = blk.get('at') or (0.0, 0.0, 0.0)
    p = blk.get('params') or {}
    t = blk.get('type')
    if t in ('acrylic_pool', 'bridge_bearing', 'penthouse', 'primitive'):
        w, d, h = p.get('size', (1.0, 1.0, 1.0))
        return (at[0] - w / 2, at[0] + w / 2, at[1] - d / 2, at[1] + d / 2, at[2], at[2] + h)
    if t == 'slab':
        w, d = p.get('size', (6.0, 6.0))
        h = p.get('thickness', 0.25)
        return (at[0] - w / 2, at[0] + w / 2, at[1] - d / 2, at[1] + d / 2, at[2], at[2] + h)
    if t == 'rc_building':
        gx, gy = p.get('grid_x', (0.0, 5.0)), p.get('grid_y', (0.0, 5.0))
        h = _rc_height(p) + (1.2 if p.get('roof', True) else 0.25)
        return (at[0] + min(gx) - 0.35, at[0] + max(gx) + 0.35, at[1] + min(gy) - 0.35, at[1] + max(gy) + 0.35, at[2], at[2] + h)
    return None


def _subtract_intervals(start, end, cuts, min_len=0.24):
    segs = [(start, end)]
    for c0, c1 in cuts:
        nxt = []
        for a, b in segs:
            if c1 <= a or c0 >= b:
                nxt.append((a, b))
            else:
                if c0 > a + 0.01:
                    nxt.append((a, c0))
                if c1 < b - 0.01:
                    nxt.append((c1, b))
        segs = nxt
    return [(a, b) for a, b in segs if (b - a) >= min_len]


def _parse_open_sides(raw):
    out = set()
    for tok in str(raw or '').lower().replace(',', ' ').replace(';', ' ').split():
        if tok in ('n', '+y', 'north'):
            out.add('n')
        elif tok in ('s', '-y', 'south'):
            out.add('s')
        elif tok in ('e', '+x', 'east'):
            out.add('e')
        elif tok in ('w', '-x', 'west'):
            out.add('w')
    return out


def _edge_cuts_from_neighbors(bid, at, axis, fixed, z_min, z_max, all_blocks, pad=0.16, types_only=None):
    cuts = []
    for nb in all_blocks or ():
        if not nb or nb.get('id') == bid:
            continue
        if types_only and nb.get('type') not in types_only:
            continue
        if nb.get('type') in ('arrow', 'force_arrow', 'moment_ring', 'arc_ribbon', 'map_pin', 'anchor_bars', 'text3d', 'svg_extrude', 'tube_path', 'particles', 'ground', 'ground_plane', 'plinth', 'brace_x', 'x_brace', 'seismic_waves', 'load_path'):
            continue
        box = _block_world_aabb(nb)
        if not box:
            continue
        bx0, bx1, by0, by1, bz0, bz1 = box
        if bz1 < z_min or bz0 > z_max:
            continue
        if axis == 'x':
            wy = at[1] + fixed
            if by0 - pad <= wy <= by1 + pad:
                cuts.append((bx0 - at[0] - pad, bx1 - at[0] + pad))
        else:
            wx = at[0] + fixed
            if bx0 - pad <= wx <= bx1 + pad:
                cuts.append((by0 - at[1] - pad, by1 - at[1] + pad))
    return cuts


PIER_W, PIER_OUT = 0.3, 0.33       # width along the face; reach from the column line (slabs stop at 0.25)


def _parse_face_styles(raw):
    out = {}
    for item in str(raw or '').split(','):
        face, sep, seq = item.partition(':')
        if sep:
            out[face.strip()] = [v.strip() for v in seq.split('|')]
    return out


def _build_piers(ctx, bid, at, mats, grid, s, sh, z_bot, all_blocks):
    """Vertical piers of one storey; a pier that would pierce a pool or bearing is left out."""
    gx, gy = grid
    solids = [_block_world_aabb(nb) for nb in all_blocks or ()
              if nb.get('type') in ('acrylic_pool', 'bridge_bearing')]

    def pier(tag, x, y, w, d):
        lo = _vadd(at, (x - w / 2, y - d / 2, z_bot))
        hi = _vadd(at, (x + w / 2, y + d / 2, z_bot + sh))
        if any(lo[0] < b[1] and hi[0] > b[0] and lo[1] < b[3] and hi[1] > b[2] and lo[2] < b[5] and hi[2] > b[4]
               for b in solids):
            return
        ctx.add(L.box(f'{bid}_pier_s{s}_{tag}', _vadd(at, (x, y, z_bot + sh / 2)), (w, d, sh - 0.006),
                      mats['concrete'], bevel=0.008), bid, f'{bid}.pier', f'{bid}.facade', f'{bid}.s{s}', f'{bid}.{s}')

    min_x, max_x, min_y, max_y = min(gx), max(gx), min(gy), max(gy)
    for i in range(1, len(gx) - 1):
        pier(f's{i}', gx[i], min_y - PIER_OUT / 2, PIER_W, PIER_OUT)
        pier(f'n{i}', gx[i], max_y + PIER_OUT / 2, PIER_W, PIER_OUT)
    for j in range(1, len(gy) - 1):
        pier(f'w{j}', min_x - PIER_OUT / 2, gy[j], PIER_OUT, PIER_W)
        pier(f'e{j}', max_x + PIER_OUT / 2, gy[j], PIER_OUT, PIER_W)
    half, side = PIER_W / 2, PIER_OUT + PIER_W / 2
    for x, ox in ((min_x, -1), (max_x, 1)):
        for y, oy in ((min_y, -1), (max_y, 1)):
            pier(f'c{ox}{oy}', x + ox * (PIER_OUT - half) / 2, y + oy * (PIER_OUT - half) / 2, side, side)


def _build_rc_building(ctx, bid, at, p, mats, all_blocks=()):
    gx, gy = p['grid_x'], p['grid_y']
    storeys, upper_h = int(p['storeys']), float(p['storey_h'])
    ground_h = float(p.get('ground_h') or 0) or upper_h
    height = _rc_height(p)
    groups = [int(v) for v in str(p.get('bands') or '').split(',') if v.strip()]
    group_ends = {sum(groups[:i + 1]) - 1 for i in range(len(groups))}
    pools = []
    for nb in all_blocks:
        box = _block_world_aabb(nb) if nb.get('type') == 'acrylic_pool' else None
        if box and box[4] > at[2] + height * 0.5:
            pools.append((box[0] - 0.02, box[1] + 0.02, box[2] - 0.02, box[3] + 0.02, box[4] - 0.02, box[5] + 1.4))
    if pools:
        ctx = _Notched(ctx, pools)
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

    for s in range(storeys):
        sh = ground_h if s == 0 else upper_h
        z_bot = 0.0 if s == 0 else ground_h + (s - 1) * upper_h
        z_slab = z_bot + sh - slab_t / 2
        # inside a floor group the slab stops behind the facade and no beam shows
        joint = bool(groups) and s not in group_ends and s < storeys - 1
        # 3mm clearance top & bottom avoids G02 coplanar contact
        col_h = sh - 0.006 if joint else sh - slab_t - 0.006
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
        slab_size = ((max(gx) - min(gx) - col_w - 0.02, max(gy) - min(gy) - col_w - 0.02, slab_t) if joint
                     else (sw, sd, slab_t))
        sl = L.sag_box(f'{bid}_slab_s{s}', _vadd(at, (cx, cy, z_slab)), slab_size, mats['slab'], _corner_sag, cuts=8)
        ctx.add(sl, bid, f'{bid}.slab', f'{bid}.corner_slab', f'{bid}.s{s}', f'{bid}.{s}')
        # Perimeter beams along X and Y (inset to avoid column/slab intersection)
        bz = z_slab - slab_t / 2 - beam_h / 2 - 0.003
        for y in (min(gy), max(gy)):
            for i in range(len(gx) - 1):
                lx = (gx[i + 1] - gx[i]) - col_w - 0.01
                if lx > 0.1 and not joint:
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
                if ly > 0.1 and not joint:
                    my = (gy[j] + gy[j + 1]) / 2
                    is_cb = (abs(x - fc_x) < 1e-4) and (abs(gy[j] - fc_y) < 1e-4 or abs(gy[j + 1] - fc_y) < 1e-4)
                    if is_cb:
                        bm = L.sag_box(f'{bid}_by_s{s}_{j}_{x:.1f}', _vadd(at, (x, my, bz)), (beam_w, ly, beam_h),
                                       mats['concrete'], _corner_sag, cuts=8)
                    else:
                        bm = L.box(f'{bid}_by_s{s}_{j}_{x:.1f}', _vadd(at, (x, my, bz)), (beam_w, ly, beam_h),
                                   mats['concrete'], bevel=0.008)
                    ctx.add(bm, bid, f'{bid}.beam', *([f'{bid}.corner_beam'] if is_cb else []), f'{bid}.s{s}', f'{bid}.{s}')
        facade_style = p.get('facade_style', 'architectural')
        if p['facade'] and facade_style != 'skeleton':
            gz = z_bot + (sh - slab_t) * 0.5
            gh = sh - slab_t - beam_h - 0.06
            if facade_style == 'minimal':
                if gh > 0.3:
                    gl = L.box(
                        f'{bid}_gl_s{s}',
                        _vadd(at, (fc_x - sx * 0.9, fc_y - sy * 0.08, gz)),
                        (1.4, 0.03, gh),
                        mats['glass'],
                        bevel=0.0,
                    )
                    ctx.add(gl, bid, f'{bid}.facade', f'{bid}.corner_glass', f'{bid}.s{s}', f'{bid}.{s}')
            elif gh > 0.3:
                use_balc = p.get('balconies', True) and s > 0
                balc_faces = {v.strip() for v in str(p.get('balcony_faces', 'n,s,e,w')).split(',')}
                styles = _parse_face_styles(p.get('face_styles', ''))

                def _style_at(face, k):
                    if face in styles:
                        return styles[face][k % len(styles[face])]
                    return 'balcony' if use_balc and face in balc_faces else 'window'

                def _balcony_on(face):
                    if s == 0:
                        return False
                    return 'balcony' in styles[face] if face in styles else use_balc and face in balc_faces

                def _panel_bay(tag_name, pos_x, pos_y, span, along_x, sign_out, slot):
                    def put(name, offset, width, depth, height, z, mat, inward):
                        x = pos_x + offset if along_x else pos_x - sign_out * inward
                        y = pos_y - sign_out * inward if along_x else pos_y + offset
                        size = (width, depth, height) if along_x else (depth, width, height)
                        ctx.add(L.box(f'{bid}_{name}_{tag_name}', _vadd(at, (x, y, z)), size, mats[mat], bevel=0.004),
                                bid, f'{bid}.facade', f'{bid}.s{s}', f'{bid}.{s}')
                    full = sh - slab_t - 0.004
                    mid_z = z_bot + full / 2 + 0.002

                    def ties(tag, offset, width):             # form-tie holes of exposed concrete
                        if width < 0.22:
                            return
                        for u, v in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
                            put(f'tie_{tag}_{u}_{v}', offset + u * width * 0.3, 0.045, 0.012, 0.045,
                                mid_z + v * full * 0.28, 'tie', -0.163)
                    if not slot:
                        put('panel', 0.0, span - 0.015, 0.12, full, mid_z, 'concrete', -0.10)
                        ties('c', 0.0, span)
                        return
                    ww = min(0.42, span * 0.3)
                    side = (span - ww) / 2
                    for sg in (-1, 1):
                        put(f'panel{sg}', sg * (ww + side) / 2, side - 0.008, 0.12, full, mid_z, 'concrete', -0.10)
                        ties(sg, sg * (ww + side) / 2, side)
                    put('slot', 0.0, ww, 0.025, full, mid_z, 'glass', -0.145)
                    put('slotbar', 0.0, ww, 0.055, 0.055, z_bot + full * 0.3, frame_key, -0.15)
                    if room_mode != 'off':
                        put('slotback', 0.0, ww + 0.04, 0.06, full - 0.02, mid_z, room_mat, 0.16)
                def _small_bay(tag_name, pos_x, pos_y, span, along_x, sign_out):   # small window, closed panel
                    _panel_bay(tag_name, pos_x, pos_y, span, along_x, sign_out, False)
                    full = sh - slab_t - 0.004
                    ww, wh = min(0.55, span * 0.55), full * 0.45
                    for nm, w, h, depth, out, mat in (('smallf', ww + 0.07, wh + 0.07, 0.012, 0.166, 'frame'),
                                                      ('small', ww, wh, 0.01, 0.174, 'glass')):
                        x = pos_x if along_x else pos_x + sign_out * out
                        y = pos_y + sign_out * out if along_x else pos_y
                        ctx.add(L.box(f'{bid}_{nm}_{tag_name}', _vadd(at, (x, y, z_bot + full * 0.55)),
                                      (w, depth, h) if along_x else (depth, w, h), mats[mat], bevel=0.0),
                                bid, f'{bid}.facade', f'{bid}.s{s}', f'{bid}.{s}')

                def _joint(tag_name, pos_x, pos_y, span, along_x, sign_out, style):   # spandrel inside a group
                    if not joint:
                        return
                    mat = 'spandrel' if style in ('window', 'tall') else 'concrete'
                    x = pos_x if along_x else pos_x + sign_out * 0.11
                    y = pos_y + sign_out * 0.11 if along_x else pos_y
                    h = slab_t + 0.02
                    ctx.add(L.box(f'{bid}_joint_{tag_name}', _vadd(at, (x, y, z_bot + sh - h / 2 - 0.004)),
                                  (span - 0.01, 0.07, h) if along_x else (0.07, span - 0.01, h), mats[mat], bevel=0.0),
                            bid, f'{bid}.facade', f'{bid}.s{s}', f'{bid}.{s}')
                win_h = sh - slab_t - 0.04
                win_z = z_bot + win_h / 2 + 0.01
                f_t = 0.055
                frame_key = 'louver_wood' if p.get('frame_material', 'dark') in ('wood', 'bronze') else 'frame'
                room_mode = p.get('interior_rooms', 'on')
                room_mat = 'interior_room_warm' if room_mode == 'warm' else 'interior_room'

                def _tall_bay(tag_name, pos_x, pos_y, span, along_x, is_corner, sign_out):
                    def put(name, offset, width, depth, height, z, mat, inward, extra=()):
                        x = pos_x + offset if along_x else pos_x - sign_out * inward
                        y = pos_y - sign_out * inward if along_x else pos_y + offset
                        size = (width, depth, height) if along_x else (depth, width, height)
                        ctx.add(L.box(f'{bid}_{name}_{tag_name}', _vadd(at, (x, y, z)), size, mats[mat], bevel=0.0),
                                bid, f'{bid}.facade', *extra, f'{bid}.s{s}', f'{bid}.{s}')
                    full = sh - slab_t - 0.004
                    sp_h = full * 0.16
                    glass_h = full - sp_h - 0.02
                    glass_z = z_bot + sp_h + glass_h / 2 + 0.01
                    put('tall', 0.0, span - 0.05, 0.025, glass_h, glass_z, 'glass', -0.145,
                        (f'{bid}.corner_glass',) if is_corner else ())
                    put('tallmul', 0.0, 0.055, 0.075, glass_h, glass_z, frame_key, -0.15)
                    for sg in (-1, 1):
                        put(f'talljmb{sg}', sg * (span / 2 - 0.03), 0.06, 0.08, glass_h, glass_z, frame_key, -0.15)
                    put('spandrel', 0.0, span - 0.015, 0.05, sp_h, z_bot + sp_h / 2 + 0.01, 'spandrel', -0.145)
                    put('sill', 0.0, span - 0.02, 0.08, 0.045, z_bot + sp_h + 0.01, frame_key, -0.15)
                    if room_mode != 'off':
                        put('tallback', 0.0, span - 0.06, 0.06, glass_h, glass_z, room_mat, 0.24)
                def _add_bay(tag_name, pos_x, pos_y, span, along_x, is_balc, is_corner, sign_out):
                    recess = 0.52 if is_balc else 0.10
                    gx_p = pos_x + (0.0 if along_x else -sign_out * recess)
                    gy_p = pos_y + (-sign_out * recess if along_x else 0.0)
                    extra = (f'{bid}.corner_glass',) if is_corner else ()
                    pane_sz = (span - 0.08, 0.025, win_h - 0.06) if along_x else (0.025, span - 0.08, win_h - 0.06)
                    if room_mode != 'off':
                        bk_r = recess + 0.38
                        bx_p = pos_x + (0.0 if along_x else -sign_out * bk_r)
                        by_p = pos_y + (-sign_out * bk_r if along_x else 0.0)
                        ctx.add(L.box(f'{bid}_room_{tag_name}', _vadd(at, (bx_p, by_p, win_z)), pane_sz, mats[room_mat], bevel=0.0), bid, f'{bid}.facade', f'{bid}.s{s}', f'{bid}.{s}')
                    ctx.add(L.box(f'{bid}_win_{tag_name}', _vadd(at, (gx_p, gy_p, win_z)), pane_sz, mats['glass'], bevel=0.0),
                            bid, f'{bid}.facade', *extra, f'{bid}.s{s}', f'{bid}.{s}')
                    m_sz = (f_t, 0.07, win_h - 0.02) if along_x else (0.07, f_t, win_h - 0.02)
                    ctx.add(L.box(f'{bid}_mul_{tag_name}', _vadd(at, (gx_p, gy_p, win_z)), m_sz, mats[frame_key], bevel=0.004),
                            bid, f'{bid}.facade', f'{bid}.s{s}', f'{bid}.{s}')
                    tr_z = (z_bot + win_h * 0.72) if s == 0 else (z_bot + win_h * 0.34)
                    t_sz = (span - 0.04, 0.065, f_t * 0.85) if along_x else (0.065, span - 0.04, f_t * 0.85)
                    ctx.add(L.box(f'{bid}_trn_{tag_name}', _vadd(at, (gx_p, gy_p, tr_z)), t_sz, mats[frame_key], bevel=0.004),
                            bid, f'{bid}.facade', f'{bid}.s{s}', f'{bid}.{s}')
                    if is_balc:
                        rail_h = min(0.95, win_h * 0.44)
                        rail_z = z_bot + rail_h / 2 + 0.02
                        rx = pos_x if along_x else pos_x + sign_out * 0.02
                        ry = pos_y + sign_out * 0.02 if along_x else pos_y
                        rp_sz = (span - 0.06, 0.022, rail_h - 0.05) if along_x else (0.022, span - 0.06, rail_h - 0.05)
                        ctx.add(L.box(f'{bid}_balg_{tag_name}', _vadd(at, (rx, ry, rail_z)), rp_sz, mats['balcony_glass'], bevel=0.0),
                                bid, f'{bid}.facade', f'{bid}.balcony', f'{bid}.s{s}', f'{bid}.{s}')
                        tr_sz = (span - 0.04, 0.05, 0.04) if along_x else (0.05, span - 0.04, 0.04)
                        ctx.add(L.box(f'{bid}_balr_{tag_name}', _vadd(at, (rx, ry, z_bot + rail_h + 0.02)), tr_sz, mats['frame'], bevel=0.004),
                                bid, f'{bid}.facade', f'{bid}.balcony', f'{bid}.s{s}', f'{bid}.{s}')
                for y_val, sign_y, stag in ((min(gy), -1, 's'), (max(gy), 1, 'n')):
                    for i in range(len(gx) - 1):
                        span = (gx[i + 1] - gx[i]) - col_w - 0.01
                        if span > 0.25:
                            mx = (gx[i] + gx[i + 1]) / 2
                            is_c = (i == 0 or i == len(gx) - 2)
                            is_fc = (abs(y_val - fc_y) < 1e-4) and (abs(gx[i] - fc_x) < 1e-4 or abs(gx[i + 1] - fc_x) < 1e-4)
                            style = _style_at(stag, i)
                            _joint(f'{stag}{s}_{i}', mx, y_val, span, True, sign_y, style)
                            if style == 'small':
                                _small_bay(f'{stag}{s}_{i}', mx, y_val, span, True, sign_y)
                                continue
                            if style in ('narrow', 'wall'):
                                _panel_bay(f'{stag}{s}_{i}', mx, y_val, span, True, sign_y, style == 'narrow')
                                continue
                            if style == 'louver':
                                _add_bay(f'{stag}{s}_{i}', mx, y_val, span, True, False, is_fc, sign_y)
                                l_span = min(span * 0.56, 1.15)
                                n_slats = max(4, min(7, round(l_span / 0.16)))
                                base_off = -span * 0.5 + l_span * 0.5 + 0.05
                                for k in range(n_slats):
                                    u = base_off - l_span * 0.45 + (l_span * 0.9 * k) / max(1, n_slats - 1)
                                    ctx.add(L.box(f'{bid}_lvr_{stag}{s}_{i}_{k}', _vadd(at, (mx + u, y_val + sign_y * 0.02, win_z)),
                                                  (0.075, 0.16, win_h - 0.02), mats['louver_wood'], bevel=0.004),
                                            bid, f'{bid}.facade', f'{bid}.s{s}', f'{bid}.{s}')
                                continue
                            if style == 'tall':
                                _tall_bay(f'{stag}{s}_{i}', mx, y_val, span, True, is_fc, sign_y)
                                continue
                            # one style for a whole face keeps balconies on the corner bays; a list is literal
                            fb = _balcony_on(stag) and style == 'balcony'
                            deep = fb and (is_c or len(styles.get(stag, ())) > 1)
                            lo = 0.35 if fb and i == 0 else 0.0
                            hi = 0.35 if fb and i == len(gx) - 2 else 0.0
                            _add_bay(f'{stag}{s}_{i}', mx + (lo - hi) / 2, y_val, span - lo - hi, True, deep, is_fc, sign_y)
                for x_val, sign_x, stag in ((min(gx), -1, 'w'), (max(gx), 1, 'e')):
                    for j in range(len(gy) - 1):
                        span = (gy[j + 1] - gy[j]) - col_w - 0.01
                        if span > 0.25:
                            my = (gy[j] + gy[j + 1]) / 2
                            is_c = (j == 0 or j == len(gy) - 2)
                            is_fc = (abs(x_val - fc_x) < 1e-4) and (abs(gy[j] - fc_y) < 1e-4 or abs(gy[j + 1] - fc_y) < 1e-4)
                            style = _style_at(stag, j)
                            _joint(f'{stag}{s}_{j}', x_val, my, span, False, sign_x, style)
                            if style == 'small':
                                _small_bay(f'{stag}{s}_{j}', x_val, my, span, False, sign_x)
                                continue
                            if style in ('narrow', 'wall'):
                                _panel_bay(f'{stag}{s}_{j}', x_val, my, span, False, sign_x, style == 'narrow')
                                continue
                            if style == 'louver':
                                _add_bay(f'{stag}{s}_{j}', x_val, my, span, False, False, is_fc, sign_x)
                                l_span = min(span * 0.56, 1.15)
                                n_slats = max(4, min(7, round(l_span / 0.16)))
                                base_off = -span * 0.5 + l_span * 0.5 + 0.05
                                for k in range(n_slats):
                                    u = base_off - l_span * 0.45 + (l_span * 0.9 * k) / max(1, n_slats - 1)
                                    ctx.add(L.box(f'{bid}_lvr_{stag}{s}_{j}_{k}', _vadd(at, (x_val + sign_x * 0.02, my + u, win_z)),
                                                  (0.16, 0.075, win_h - 0.02), mats['louver_wood'], bevel=0.004),
                                            bid, f'{bid}.facade', f'{bid}.s{s}', f'{bid}.{s}')
                                continue
                            if style == 'tall':
                                _tall_bay(f'{stag}{s}_{j}', x_val, my, span, False, is_fc, sign_x)
                                continue
                            # one style for a whole face keeps balconies on the corner bays; a list is literal
                            fb = _balcony_on(stag) and style == 'balcony'
                            deep = fb and (is_c or len(styles.get(stag, ())) > 1)
                            lo = 0.35 if fb and j == 0 else 0.0
                            hi = 0.35 if fb and j == len(gy) - 2 else 0.0
                            _add_bay(f'{stag}{s}_{j}', x_val, my + (lo - hi) / 2, span - lo - hi, False, deep, is_fc, sign_x)
                # behind the deepest glazing plane, or the backing swallows the recessed windows
                inset = 1.8 if any(map(_balcony_on, 'nsew')) else 1.15
                in_w, in_d = max(0.4, sw - inset), max(0.4, sd - inset)
                ctx.add(L.box(f'{bid}_back_s{s}', _vadd(at, (cx, cy, z_bot + col_h / 2 + 0.004)),
                              (in_w, in_d, col_h - 0.04), mats['interior_dark'], bevel=0.0),
                        bid, f'{bid}.interior', f'{bid}.s{s}', f'{bid}.{s}')
        if p.get('piers', False):
            _build_piers(ctx, bid, at, mats, (gx, gy), s, sh, z_bot, all_blocks)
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

    top = (f'{bid}.s{storeys - 1}', f'{bid}.{storeys - 1}')     # the roof rides on the top storey
    if p.get('pitched_roof'):
        roof_top = height
        pitch = float(p.get('roof_pitch', 0.36))
        over = 0.42
        span_x, span_y = sw + over * 2, sd + over * 2
        rise = max(0.8, sd * pitch)
        r_mat = mats['slate_roof'] if p.get('roof_color') == 'slate' else (mats['concrete'] if p.get('roof_color') == 'concrete' else mats['terracotta'])
        # Stepped gable infill core + two tilted overhanging roof planes + ridge cap
        steps = 6
        for k in range(steps):
            frac = (k + 0.5) / steps
            gw = sd * (1.0 - frac)
            gh = rise / steps + 0.04
            ctx.add(L.box(f'{bid}_gable_{k}', _vadd(at, (cx, cy, roof_top + rise * frac)), (sw - 0.08, max(0.2, gw), gh), mats['concrete'], bevel=0.005), bid, f'{bid}.roof', *top)
        slope_len = math.hypot(span_y / 2.0, rise + 0.18)
        tilt = math.atan2(rise, sd / 2.0)
        for tag, sy in (('s', -1), ('n', 1)):
            ro = L.box(f'{bid}_roof_slope_{tag}', _vadd(at, (cx, cy + sy * (span_y / 4.0), roof_top + rise / 2.0 + 0.12)), (span_x, slope_len, 0.16), r_mat, bevel=0.01)
            ro.rotation_euler[0] = sy * (-tilt)
            ctx.add(ro, bid, f'{bid}.roof', *top)
        ctx.add(L.box(f'{bid}_roof_ridge', _vadd(at, (cx, cy, roof_top + rise + 0.22)), (span_x + 0.06, 0.26, 0.18), r_mat, bevel=0.01), bid, f'{bid}.roof', *top)
    elif p['roof']:
        roof_top = height
        rz = roof_top + 0.20
        parapet_h, parapet_t = 0.36, 0.16
        for name, pos, size in (
            ('n', (cx, y1 - parapet_t / 2 - 0.01, rz), (sw - 0.04, parapet_t, parapet_h)),
            ('s', (cx, y0 + parapet_t / 2 + 0.01, rz), (sw - 0.04, parapet_t, parapet_h)),
            ('e', (x1 - parapet_t / 2 - 0.01, cy, rz), (parapet_t, sd - 2 * parapet_t - 0.04, parapet_h)),
            ('w', (x0 + parapet_t / 2 + 0.01, cy, rz), (parapet_t, sd - 2 * parapet_t - 0.04, parapet_h)),
        ):
            po = L.box(f'{bid}_parapet_{name}', _vadd(at, pos), size, mats['concrete'], bevel=0.01)
            ctx.add(po, bid, f'{bid}.roof', *top)
        roof_deck = p.get('roof_deck', 'none')
        if roof_deck and roof_deck != 'none':
            d_mat = mats['wood'] if roof_deck == 'wood' else mats['slab']
            ctx.add(L.box(f'{bid}_roof_deck', _vadd(at, (cx, cy, roof_top + 0.045)),
                          (sw - parapet_t * 2 - 0.06, sd - parapet_t * 2 - 0.06, 0.07), d_mat, bevel=0.006),
                    bid, f'{bid}.roof', f'{bid}.deck', *top)
        if p.get('roof_railing', False):
            r_base = roof_top + parapet_h + 0.02
            r_h, r_t = 0.92, 0.035
            inset = parapet_t * 0.5 + 0.02
            rx0, rx1, ry0, ry1 = x0 + inset, x1 - inset, y0 + inset, y1 - inset
            z_rmin, z_rmax = at[2] + roof_top - 0.5, at[2] + roof_top + parapet_h + 1.25
            open_sides = _parse_open_sides(p.get('railing_open_sides', ''))
            for nm, axis, fixed, a0, a1 in (
                ('n', 'x', ry1, rx0, rx1),
                ('s', 'x', ry0, rx0, rx1),
                ('e', 'y', rx1, ry0, ry1),
                ('w', 'y', rx0, ry0, ry1),
            ):
                if nm in open_sides:
                    continue
                cuts = _edge_cuts_from_neighbors(bid, at, axis, fixed, z_rmin, z_rmax, all_blocks, pad=0.18)
                for si, (s0, s1) in enumerate(_subtract_intervals(a0, a1, cuts, min_len=0.25)):
                    mid, length = (s0 + s1) / 2, s1 - s0
                    top_pos = (mid, fixed, r_base + r_h) if axis == 'x' else (fixed, mid, r_base + r_h)
                    mid_pos = (mid, fixed, r_base + r_h * 0.52) if axis == 'x' else (fixed, mid, r_base + r_h * 0.52)
                    top_sz = (length, r_t, r_t) if axis == 'x' else (r_t, length, r_t)
                    mid_sz = (length, r_t * 0.7, r_t * 0.7) if axis == 'x' else (r_t * 0.7, length, r_t * 0.7)
                    glass = p.get('railing_style', 'glass') != 'metal'
                    metal = mats['steel'] if glass else mats['frame']
                    ctx.add(L.box(f'{bid}_rrail_{nm}_{si}', _vadd(at, top_pos), top_sz, metal, bevel=0.003),
                            bid, f'{bid}.roof', f'{bid}.railing', *top)
                    if glass:
                        g_pos = (mid, fixed, r_base + r_h * 0.48) if axis == 'x' else (fixed, mid, r_base + r_h * 0.48)
                        g_sz = (length, 0.016, r_h * 0.86) if axis == 'x' else (0.016, length, r_h * 0.86)
                        ctx.add(L.box(f'{bid}_rglass_{nm}_{si}', _vadd(at, g_pos), g_sz, mats['balcony_glass'], bevel=0.0),
                                bid, f'{bid}.roof', f'{bid}.railing', *top)
                    else:
                        ctx.add(L.box(f'{bid}_rrail_{nm}m_{si}', _vadd(at, mid_pos), mid_sz, metal, bevel=0.002),
                                bid, f'{bid}.roof', f'{bid}.railing', *top)
                    n_posts = max(2, int(round(length / 1.35)) + 1)
                    for pi in range(n_posts):
                        c = s0 + length * (pi / (n_posts - 1))
                        p_pos = (c, fixed, r_base + r_h / 2) if axis == 'x' else (fixed, c, r_base + r_h / 2)
                        ctx.add(L.box(f'{bid}_rpost_{nm}_{si}_{pi}', _vadd(at, p_pos), (r_t, r_t, r_h), metal, bevel=0.002),
                                bid, f'{bid}.roof', f'{bid}.railing', *top)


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
        share = float(p.get('window_w') or 0)
        ow = min(w - 2 * t - 0.14, w * share) if share else w * 0.55
        oz, oh = (h * 0.06, h * 0.72) if share else (h * 0.25, h * 0.5)
        if share:
            panes = max(2, round(ow / 0.65))
            for i in range(1, panes):
                ctx.add(L.box(f'{bid}_pmul_{i}', _vadd(at, (-ow / 2 + ow * i / panes, -d / 2 + 0.11, oz + oh / 2)),
                              (0.05, 0.1, oh), mats['frame'], bevel=0.0), bid, f'{bid}.window', f'{bid}.frame')
        _build_wall_opening(ctx, bid, _vadd(at, (0.0, -d / 2 + t / 2, 0.0)),
                            {'size': [w - 2 * t - 0.02, h], 'thickness': t,
                             'opening': [0.0, oz, ow, oh], 'fill': 'glass',
                             'recess': 0.05, 'frame': 0.04}, mats,
                            name_prefix=f'{bid}_front', extra_tags=(f'{bid}.window',))
    else:
        ctx.add(L.box(f'{bid}_front', _vadd(at, (0.0, -d / 2 + t / 2, h / 2)), (w, t, h),
                      mats['concrete'], bevel=0.01), bid, f'{bid}.wall')
    if p.get('roof_hatch'):
        ctx.add(L.box(f'{bid}_hatch', _vadd(at, (0.0, d * 0.08, h + 0.21)), (w * 0.42, d * 0.2, 0.12),
                      mats['concrete'], bevel=0.01), bid, f'{bid}.roof')
    if p.get('door', True):
        side = p.get('door_side', 'e')
        count = max(1, min(2, int(p.get('doors', 1))))
        dw = min(0.88, (d if side in ('e', 'w') else w) * 0.24)
        dh = min(2.05, h * 0.80)
        d_off = float(p.get('door_offset') or 0.0)
        offsets = (-0.26, 0.24) if count == 2 else (d_off,)
        for idx, frac in enumerate(offsets):
            if side in ('e', 'w'):
                sx = (w / 2 - 0.01) if side == 'e' else (-w / 2 + 0.01)
                sy = d * frac
                ctx.add(L.box(f'{bid}_door_frame_{idx}', _vadd(at, (sx, sy, dh / 2 + 0.01)),
                              (0.09, dw + 0.08, dh + 0.05), mats['door_jamb'], bevel=0.004), bid, f'{bid}.door')
                ctx.add(L.box(f'{bid}_door_leaf_{idx}', _vadd(at, (sx + (0.02 if side == 'e' else -0.02), sy, dh / 2 + 0.01)),
                              (0.07, dw, dh), mats['door_leaf'], bevel=0.003), bid, f'{bid}.door')
            else:
                sy = (d / 2 - 0.01) if side == 'n' else (-d / 2 + 0.01)
                sx = w * frac
                ctx.add(L.box(f'{bid}_door_frame_{idx}', _vadd(at, (sx, sy, dh / 2 + 0.01)),
                              (dw + 0.08, 0.09, dh + 0.05), mats['door_jamb'], bevel=0.004), bid, f'{bid}.door')
                ctx.add(L.box(f'{bid}_door_leaf_{idx}', _vadd(at, (sx, sy + (0.02 if side == 'n' else -0.02), dh / 2 + 0.01)),
                              (dw, 0.07, dh), mats['door_leaf'], bevel=0.003), bid, f'{bid}.door')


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
    if p.get('form', 'flat') != 'round':
        arr = L.flat_arrow(
            f'{bid}_arr', a, b, 0.18 * p['thickness'], max(0.055, 0.085 * p['thickness']),
            mat, double_headed=bool(p.get('double_headed', False)), face=p.get('face', 'auto'),
        )
        arr['ve_grow_x'] = 1
        ctx.add(arr, bid, f'{bid}.stem', f'{bid}.tip', annotation=True)
    else:
        stem, tip = L.arrow(f'{bid}_arr', [a, b], 0.065 * p['thickness'], mat)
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
    m_name = p.get('material', 'role')
    mat = mats[m_name] if (m_name and m_name != 'role' and m_name in mats) else mats['roles'][p['role']]
    ctx.add(L.box(f'{bid}_prim', _vadd(at, (0.0, 0.0, h / 2)), (w, d, h), mat, bevel=0.02), bid, f'{bid}.body')

def _build_lathe(ctx, bid, at, p, mats):
    prof = p.get('profile', [[0.2, 0.0], [0.4, 1.0]])
    r = max(pt[0] for pt in prof)
    h = max(pt[1] for pt in prof)
    ctx.add(L.cylinder(f'{bid}_lathe', at, _vadd(at, (0.0, 0.0, h)), r, mats['roles'][p['role']], sides=int(p.get('segments', 24))), bid, f'{bid}.body')

def _build_tube_path(ctx, bid, at, p, mats):
    pts = [_vadd(at, q) for q in p['points']]
    mat = mats['roles'][p['role']]
    if p['head']:
        for part in L.arrow(f'{bid}_tube', pts, float(p['radius']), mat, head=3.0):
            ctx.add(part, bid, f'{bid}.tube')
    else:
        ctx.add(L.tube(f'{bid}_tube', pts, float(p['radius']), mat), bid, f'{bid}.tube')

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

def _build_acrylic_pool(ctx, bid, at, p, mats, all_blocks=()):
    L_len, W, H = p['size']
    wt, bt = float(p['wall_thick']), float(p['bottom_thick'])
    w_lvl = max(0.1, min(0.96, float(p['water_level'])))
    cutaway = bool(p.get('cutaway', False))
    hi_edge = bool(p.get('highlight_edges', False))
    in_w = max(0.2, W - 2 * wt)
    in_h = max(0.2, H - bt)
    water_h = in_h * w_lvl
    ctx.add(L.box(f'{bid}_bottom', _vadd(at, (0, 0, bt / 2)), (L_len, W, bt), mats['acrylic'], bevel=0.01), bid, f'{bid}.bottom')
    for side, sy in (('n', W / 2 - wt / 2), ('s', -W / 2 + wt / 2)):
        ctx.add(L.box(f'{bid}_wall_{side}', _vadd(at, (0, sy, bt + in_h / 2)), (L_len, wt, in_h), mats['acrylic'], bevel=0.008), bid, f'{bid}.walls')
        rim_mat = mats['acrylic_edge'] if hi_edge else mats['acrylic']
        ctx.add(L.box(f'{bid}_rim_{side}', _vadd(at, (0, sy, H + 0.012)), (L_len, wt + 0.01, 0.028), rim_mat, bevel=0.004), bid, f'{bid}.rim')
    if not cutaway:
        for end_t, ex in (('w', -L_len / 2 + wt / 2), ('e', L_len / 2 - wt / 2)):
            ctx.add(L.box(f'{bid}_end_{end_t}', _vadd(at, (ex, 0, bt + in_h / 2)), (wt, in_w, in_h), mats['acrylic'], bevel=0.008), bid, f'{bid}.walls')
    else:
        edge_mat = mats['acrylic_edge'] if hi_edge else mats['roles']['tension']
        cx = -L_len / 2 + 0.02
        ctx.add(L.box(f'{bid}_u_bot', _vadd(at, (cx, 0, bt / 2)), (0.06, W + 0.02, bt + 0.02), edge_mat, bevel=0.004), bid, f'{bid}.rim')
        ctx.add(L.box(f'{bid}_u_n', _vadd(at, (cx, W / 2 - wt / 2, bt + in_h / 2)), (0.06, wt + 0.02, in_h), edge_mat, bevel=0.004), bid, f'{bid}.rim')
        ctx.add(L.box(f'{bid}_u_s', _vadd(at, (cx, -W / 2 + wt / 2, bt + in_h / 2)), (0.06, wt + 0.02, in_h), edge_mat, bevel=0.004), bid, f'{bid}.rim')
    if not hi_edge:                                   # polished edges, as in the Three.js builder
        e = 0.045
        for sy in (-1, 1):
            for tag, y, z in (('top_o', W / 2, H), ('top_i', W / 2 - wt, H), ('bot', W / 2, 0.0)):
                ctx.add(L.box(f'{bid}_edge_{tag}_{sy}', _vadd(at, (0, sy * y, z)), (L_len, e, e), mats['acrylic_rim'], bevel=0.0), bid, f'{bid}.rim')
            for sx in (-1, 1):
                ctx.add(L.box(f'{bid}_edge_post_{sx}_{sy}', _vadd(at, (sx * L_len / 2, sy * W / 2, H / 2)), (e, e, H), mats['acrylic_rim'], bevel=0.0), bid, f'{bid}.rim')
    water_len = L_len - 0.08 if cutaway else L_len - 2 * wt - 0.04
    ctx.add(L.box(f'{bid}_water', _vadd(at, (0, 0, bt + water_h / 2)), (water_len, in_w - 0.02, water_h), mats['water'], bevel=0.005), bid, f'{bid}.water')
    ctx.add(L.box(f'{bid}_water_surface', _vadd(at, (0, 0, bt + water_h + 0.006)), (water_len, in_w - 0.02, 0.008), mats['water_surface'], bevel=0.0), bid, f'{bid}.water')
    if p.get('steps', False) and L_len > 4.0:
        n_steps, step_d = 5, 0.34
        step_h = (water_h * 0.96) / n_steps
        only = {'w': -1, 'e': 1}.get(p.get('steps_end'))
        for d_sgn in (d for d in ((1,) if cutaway else (-1, 1)) if only in (None, d)):
            for k in range(n_steps):
                sh_k = step_h * (n_steps - k)
                sx = d_sgn * (L_len / 2 - wt - step_d * (k + 0.5) - 0.02)
                ctx.add(L.box(f'{bid}_step_{d_sgn}_{k}', _vadd(at, (sx, 0, bt + sh_k / 2)), (step_d - 0.04, in_w - 0.06, sh_k), mats['pool_tile'], bevel=0.006), bid, f'{bid}.steps')
    if p.get('end_cradles'):
        c_len = max(1.8, min(2.6, L_len * 0.18))
        c_wall = max(0.95, c_len * 0.46)
        c_bot, c_side, c_h = 0.62, 0.42, H + 0.22
        span_y = W + 2 * c_side
        for end_tag, sx in (('w', -1), ('e', 1)):
            ex = sx * (L_len / 2 + 0.25 - c_len / 2)
            wx = sx * (L_len / 2 + 0.25 - c_wall / 2)
            ctx.add(L.box(f'{bid}_cradle_bot_{end_tag}', _vadd(at, (ex, 0.0, -c_bot / 2 + 0.09)), (c_len, span_y, c_bot + 0.18), mats['concrete'], bevel=0.02), bid, f'{bid}.rim')
            ctx.add(L.box(f'{bid}_cradle_wall_{end_tag}', _vadd(at, (wx, 0.0, (c_h - c_bot) / 2)), (c_wall, span_y, c_h + c_bot), mats['concrete'], bevel=0.02), bid, f'{bid}.rim')
            # Stepped 45-degree haunch fillet between outer wall and inner bearing toe
            h_span = max(0.25, c_len - c_wall)
            for k in range(3):
                frac = (k + 0.5) / 3.0
                hx = sx * (L_len / 2 + 0.25 - c_wall - h_span * (1.0 - frac) * 0.5)
                hz = 0.18 + h_span * frac * 0.5
                ctx.add(L.box(f'{bid}_cradle_haunch_{end_tag}_{k}', _vadd(at, (hx, 0.0, hz)), (h_span * (1.0 - frac), span_y - 0.02, h_span / 3.0 + 0.04), mats['concrete'], bevel=0.01), bid, f'{bid}.rim')
    if p.get('coping', True):
        _pool_coping(ctx, bid, at, (L_len, W, H), mats, all_blocks)


def _pool_coping(ctx, bid, at, size, mats, all_blocks):
    """Stone edge where the pool is sunk into a roof deck (mirrors the Three.js builder)."""
    L_len, W, H = size
    cw, ch, z = 0.28, 0.08, at[2] + H + 0.012 - 0.04 + 0.02
    for blk in all_blocks:
        if blk['type'] != 'rc_building':
            continue
        bx0, bx1, by0, by1, _, bz1 = _block_world_aabb(blk)
        x0, x1 = max(bx0 + 0.3, at[0] - L_len / 2), min(bx1 - 0.3, at[0] + L_len / 2)
        y0, y1 = max(by0 + 0.3, at[1] - W / 2), min(by1 - 0.3, at[1] + W / 2)
        if x1 - x0 < 0.3 or y1 - y0 < 0.3 or bz1 < at[2]:
            continue
        for k, y in (('s', at[1] - W / 2 - cw / 2), ('n', at[1] + W / 2 + cw / 2)):
            ctx.add(L.box(f'{bid}_coping_{blk["id"]}_{k}', ((x0 + x1) / 2, y, z), (x1 - x0, cw, ch), mats['stone'],
                          bevel=0.006), bid, f'{bid}.rim')
        for k, x, sg in (('w', at[0] - L_len / 2, -1), ('e', at[0] + L_len / 2, 1)):
            if bx0 + 0.3 < x < bx1 - 0.3:
                ctx.add(L.box(f'{bid}_coping_{blk["id"]}_{k}', (x + sg * cw / 2, at[1], z), (cw, W + 2 * cw, ch),
                              mats['stone'], bevel=0.006), bid, f'{bid}.rim')

def _build_bridge_bearing(ctx, bid, at, p, mats):
    W, D, H = p['size']
    accent = mats['teal_steel'] if p.get('role', 'restraint') == 'restraint' else mats['roles'][p['role']]
    plate_h, pad_h = H * 0.16, H * 0.22
    rocker_h = H - plate_h * 2 - pad_h
    if p.get('style') == 'pot':
        r_out = min(W, D) * 0.40
        r_in = r_out * 0.80
        ctx.add(L.box(f'{bid}_base_plate', _vadd(at, (0, 0, plate_h / 2)), (W, D, plate_h), mats['steel'], bevel=0.01), bid, f'{bid}.base_plate')
        b_r = min(W, D) * 0.05
        for idx, (sx, sy) in enumerate(((-1, -1), (1, -1), (-1, 1), (1, 1))):
            bx, by = sx * W * 0.38, sy * D * 0.38
            ctx.add(L.cylinder(f'{bid}_bbolt_{idx}', _vadd(at, (bx, by, plate_h)), _vadd(at, (bx, by, plate_h + b_r * 1.5)), b_r, mats['steel'], sides=6), bid, f'{bid}.bolts')
            ctx.add(L.cylinder(f'{bid}_tbolt_{idx}', _vadd(at, (bx, by, H - plate_h - b_r * 1.2)), _vadd(at, (bx, by, H - plate_h)), b_r, mats['steel'], sides=6), bid, f'{bid}.bolts')
        pot_h = (H - 2 * plate_h) * 0.56
        ring_h = (H - 2 * plate_h) * 0.16
        ctx.add(L.cylinder(f'{bid}_pot', _vadd(at, (0, 0, plate_h)), _vadd(at, (0, 0, plate_h + pot_h)), r_out, mats['steel'], sides=24), bid, f'{bid}.slider')
        ctx.add(L.cylinder(f'{bid}_pad', _vadd(at, (0, 0, plate_h + pot_h)), _vadd(at, (0, 0, plate_h + pot_h + ring_h)), r_in * 1.03, mats['neoprene'], sides=24), bid, f'{bid}.pad')
        ctx.add(L.cylinder(f'{bid}_piston', _vadd(at, (0, 0, plate_h + pot_h + ring_h)), _vadd(at, (0, 0, H - plate_h)), r_in, mats['steel'], sides=24), bid, f'{bid}.slider')
        ctx.add(L.box(f'{bid}_top_plate', _vadd(at, (0, 0, H - plate_h / 2)), (W * 0.96, D * 0.96, plate_h), mats['steel'], bevel=0.01), bid, f'{bid}.top_plate')
        if p.get('recess'):
            wt = max(0.10, min(W, D) * 0.14)
            ctx.add(L.box(f'{bid}_seat', _vadd(at, (0, 0, -wt * 0.5)), (W + wt * 2.2, D + wt * 1.4, wt), mats['concrete'], bevel=0.01), bid, f'{bid}.base_plate')
        return
    ctx.add(L.box(f'{bid}_base_plate', _vadd(at, (0, 0, plate_h / 2)), (W, D, plate_h), accent, bevel=0.012), bid, f'{bid}.base_plate')
    b_r = min(W, D) * 0.055
    for idx, (sx, sy) in enumerate(((-1, -1), (1, -1), (-1, 1), (1, 1))):
        bx, by = sx * W * 0.38, sy * D * 0.38
        ctx.add(L.cylinder(f'{bid}_bbolt_{idx}', _vadd(at, (bx, by, plate_h)), _vadd(at, (bx, by, plate_h + b_r * 1.6)), b_r, mats['steel'], sides=6), bid, f'{bid}.bolts')
        ctx.add(L.cylinder(f'{bid}_tbolt_{idx}', _vadd(at, (bx, by, H)), _vadd(at, (bx, by, H + b_r * 1.4)), b_r, mats['steel'], sides=6), bid, f'{bid}.bolts')
    ctx.add(L.box(f'{bid}_pad', _vadd(at, (0, 0, plate_h + pad_h / 2)), (W * 0.78, D * 0.78, pad_h), mats['neoprene'], bevel=0.008), bid, f'{bid}.pad')
    z_mid = plate_h + pad_h + rocker_h / 2
    along_x = p.get('slide_axis', 'x') == 'x'
    pa = (0, -D * 0.34, z_mid) if along_x else (-W * 0.34, 0, z_mid)
    pb = (0, D * 0.34, z_mid) if along_x else (W * 0.34, 0, z_mid)
    ctx.add(L.cylinder(f'{bid}_pin', _vadd(at, pa), _vadd(at, pb), min(rocker_h * 0.38, min(W, D) * 0.18), mats['steel'], sides=16), bid, f'{bid}.slider')
    for sgn in (-1, 1):
        c_pos = (0, sgn * D * 0.24, z_mid) if along_x else (sgn * W * 0.24, 0, z_mid)
        c_sz = (W * 0.48, D * 0.14, rocker_h) if along_x else (W * 0.14, D * 0.48, rocker_h)
        ctx.add(L.box(f'{bid}_cheek_{sgn}', _vadd(at, c_pos), c_sz, mats['steel'], bevel=0.008), bid, f'{bid}.slider')
    ctx.add(L.box(f'{bid}_top_plate', _vadd(at, (0, 0, H - plate_h / 2)), (W * 0.94, D * 0.94, plate_h), accent, bevel=0.012), bid, f'{bid}.top_plate')
    if p.get('recess'):
        wt = max(0.10, min(W, D) * 0.14)
        pad_x, pad_y, pocket_h = W + wt * 2.2, D + wt * 1.4, H * 1.15
        ctx.add(L.box(f'{bid}_seat', _vadd(at, (0, 0, -wt * 0.5)), (pad_x, pad_y, wt), mats['concrete'], bevel=0.01), bid, f'{bid}.base_plate')
        ctx.add(L.box(f'{bid}_pocket_back', _vadd(at, (0, D * 0.5 + wt * 0.45, pocket_h * 0.5 - wt * 0.5)), (pad_x, wt * 0.9, pocket_h + wt), mats['concrete'], bevel=0.01), bid, f'{bid}.base_plate')
        for sx in (-1, 1):
            ctx.add(L.box(f'{bid}_pocket_side_{sx}', _vadd(at, (sx * (W * 0.5 + wt * 0.6), 0, pocket_h * 0.5 - wt * 0.5)), (wt, pad_y, pocket_h + wt), mats['concrete'], bevel=0.01), bid, f'{bid}.base_plate')




def _build_foundation_piles(ctx, bid, at, p, mats):
    W, D = p.get('size', (18.0, 14.0))
    mt = float(p.get('mat_thick', 1.6))
    pd = float(p.get('pile_depth', 14.0))
    pr = float(p.get('pile_radius', 0.48))
    nx, ny = [max(1, int(round(v))) for v in p.get('pile_grid', (4, 3))]
    ctx.add(L.box(f'{bid}_mat', _vadd(at, (0.0, 0.0, -mt / 2)), (W, D, mt), mats['concrete'], bevel=0.02), bid, f'{bid}.mat')
    pad_x, pad_y = max(pr * 2.2, W * 0.10), max(pr * 2.2, D * 0.10)
    pi = 0
    for ix in range(nx):
        px = 0.0 if nx == 1 else -W / 2 + pad_x + ((W - 2 * pad_x) * ix) / (nx - 1)
        for iy in range(ny):
            py = 0.0 if ny == 1 else -D / 2 + pad_y + ((D - 2 * pad_y) * iy) / (ny - 1)
            ctx.add(L.cylinder(f'{bid}_pile_{pi}', _vadd(at, (px, py, -mt)), _vadd(at, (px, py, -(mt + pd))), pr, mats['slab']), bid, f'{bid}.piles')
            pi += 1
    if p.get('soil_cutaway', True):
        sw, sd = W + 3.2, D + 3.2
        h1, h2, h3 = pd * 0.42, pd * 0.48, max(1.4, pd * 0.18)
        ctx.add(L.box(f'{bid}_soil_top', _vadd(at, (0.0, 0.0, -(mt + h1 / 2))), (sw, sd, h1), mats['soil_top'], bevel=0.01), bid, f'{bid}.soil')
        ctx.add(L.box(f'{bid}_soil_deep', _vadd(at, (0.0, 0.0, -(mt + h1 + h2 / 2))), (sw, sd, h2), mats['soil_deep'], bevel=0.01), bid, f'{bid}.soil')
        ctx.add(L.box(f'{bid}_bedrock', _vadd(at, (0.0, 0.0, -(mt + h1 + h2 + h3 / 2))), (sw, sd, h3), mats['bedrock'], bevel=0.01), bid, f'{bid}.bedrock')


def _build_tuned_mass_damper(ctx, bid, at, p, mats):
    import bpy
    W, D, H = p.get('size', (8.0, 8.0, 9.0))
    r = min(float(p.get('mass_radius', 2.4)), min(W, D) * 0.42)
    col_t = max(0.24, min(W, D) * 0.045)
    pivot_z = H - col_t
    mass_z = H * 0.42
    rel_mass_z = mass_z - pivot_z
    f_mat = mats['steel'] if p.get('finish') == 'steel' else (mats['accent'] if p.get('finish') == 'orange' else mats['brass'])
    for sx in (-1, 1):
        for sy in (-1, 1):
            ctx.add(L.box(f'{bid}_col_{sx}_{sy}', _vadd(at, (sx * (W / 2 - col_t / 2), sy * (D / 2 - col_t / 2), H / 2)), (col_t, col_t, H), mats['frame'], bevel=0.01), bid, f'{bid}.frame')
        ctx.add(L.box(f'{bid}_tbeam_y_{sx}', _vadd(at, (sx * (W / 2 - col_t / 2), 0.0, H - col_t / 2)), (col_t, D, col_t), mats['frame'], bevel=0.01), bid, f'{bid}.frame')
    for sy in (-1, 1):
        ctx.add(L.box(f'{bid}_tbeam_x_{sy}', _vadd(at, (0.0, sy * (D / 2 - col_t / 2), H - col_t / 2)), (W, col_t, col_t), mats['frame'], bevel=0.01), bid, f'{bid}.frame')
    ctx.add(L.box(f'{bid}_pivot_x', _vadd(at, (0.0, 0.0, pivot_z)), (W - col_t, col_t * 0.9, col_t * 0.9), mats['steel'], bevel=0.008), bid, f'{bid}.frame')
    ctx.add(L.box(f'{bid}_pivot_y', _vadd(at, (0.0, 0.0, pivot_z)), (col_t * 0.9, D - col_t, col_t * 0.9), mats['steel'], bevel=0.008), bid, f'{bid}.frame')

    # Top-pivoted pendulum Empty (cables + sphere swing together on circular arc!)
    pend = bpy.data.objects.new(f'{bid}_pendulum', None)
    pend.location = _vadd(at, (0.0, 0.0, pivot_z))
    bpy.context.collection.objects.link(pend)
    ctx.add(pend, bid, f'{bid}.pendulum', f'{bid}.mass', f'{bid}.cables')

    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=20, radius=r, location=(0.0, 0.0, rel_mass_z))
    sp = bpy.context.active_object
    sp.name = f'{bid}_mass_sphere'
    sp.data.materials.append(f_mat)
    sp.parent = pend

    top_off = min(W, D) * 0.14
    cab_r = max(0.045, r * 0.026)
    ci = 0
    for sx in (-1, 1):
        for sy in (-1, 1):
            cab = L.cylinder(f'{bid}_cable_{ci}', (sx * top_off, sy * top_off, 0.0), (sx * r * 0.52, sy * r * 0.52, rel_mass_z + r * 0.74), cab_r, mats['steel'])
            cab.parent = pend
            # Target empty on sphere underside + Stretch-To hydraulic piston from floor corner
            tgt = bpy.data.objects.new(f'{bid}_piston_tgt_{ci}', None)
            tgt.location = (sx * r * 0.58, sy * r * 0.58, rel_mass_z - r * 0.62)
            bpy.context.collection.objects.link(tgt)
            tgt.parent = pend
            p_base = _vadd(at, (sx * (W / 2 - col_t / 2), sy * (D / 2 - col_t / 2), 0.25))
            p_end = _vadd(at, (sx * r * 0.58, sy * r * 0.58, mass_z - r * 0.62))
            pist = L.cylinder(f'{bid}_piston_{ci}', p_base, p_end, cab_r * 1.85, mats['accent'])
            # Shift origin to floor base & attach native Blender STRETCH_TO constraint
            con = pist.constraints.new('STRETCH_TO')
            con.target = tgt
            con.bulge = 0.0
            ctx.add(pist, bid, f'{bid}.pistons')
            ci += 1


def _build_fracture_tower(ctx, bid, at, p, mats):
    import bpy, bmesh
    from mograph.film.physics import slab_shards_2d, _fracture_hash
    W, D = p.get('footprint', (10.0, 10.0))
    storeys = max(2, int(round(p.get('storeys', 8))))
    sh = float(p.get('storey_h', 3.1))
    slab_t, col_w = 0.42, 0.52
    col_h = max(0.4, sh - slab_t)
    hw, hd = W * 0.5, D * 0.5
    core_w, core_d = W * 0.34, D * 0.34
    col_offs = [
        (-hw + col_w * 0.65, -hd + col_w * 0.65),
        ( hw - col_w * 0.65, -hd + col_w * 0.65),
        (-hw + col_w * 0.65,  hd - col_w * 0.65),
        ( hw - col_w * 0.65,  hd - col_w * 0.65),
    ]
    for s in range(storeys):
        z_base = s * sh
        z_slab = z_base + sh - slab_t * 0.5
        z_col = z_base + col_h * 0.5
        shards = slab_shards_2d(W, D, s + 1)
        # Solid central core
        core_grp = bpy.data.objects.new(f'{bid}_s{s}_core', None)
        core_grp.location = _vadd(at, (0.0, 0.0, z_col))
        bpy.context.collection.objects.link(core_grp)
        ctx.add(core_grp, bid, f'{bid}.{s}', f'{bid}.s{s}_core', f'{bid}.core')
        cob_core = L.box(f'{bid}_core_b_{s}', (0.0, 0.0, 0.0), (core_w, core_d, col_h * 0.98), mats['concrete'], bevel=0.01)
        cob_core.parent = core_grp
        # 5 slab shards + 3 chunky rubble children each
        for k, (cx, cy, local_pts) in enumerate(shards):
            grp = bpy.data.objects.new(f'{bid}_s{s}_sh{k}', None)
            grp.location = _vadd(at, (cx, cy, z_slab))
            bpy.context.collection.objects.link(grp)
            ctx.add(grp, bid, f'{bid}.{s}', f'{bid}.s{s}_sh{k}', f'{bid}.shards')
            mesh = bpy.data.meshes.new(f'{bid}_slab_{s}_{k}')
            bm = bmesh.new()
            bot_v = [bm.verts.new((vx, vy, -slab_t * 0.5)) for vx, vy in local_pts]
            top_v = [bm.verts.new((vx, vy,  slab_t * 0.5)) for vx, vy in local_pts]
            bm.faces.new(bot_v[::-1])
            bm.faces.new(top_v)
            n_v = len(local_pts)
            for i in range(n_v):
                j = (i + 1) % n_v
                bm.faces.new((bot_v[i], bot_v[j], top_v[j], top_v[i]))
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
            bm.to_mesh(mesh)
            bm.free()
            ob = bpy.data.objects.new(f'{bid}_slab_{s}_{k}', mesh)
            ob.data.materials.append(mats['slab'] if k == 0 else mats['concrete'])
            bpy.context.collection.objects.link(ob)
            ob.parent = grp
            for r in range(3):
                rgrp = bpy.data.objects.new(f'{bid}_s{s}_sh{k}_r{r}', None)
                rgrp.location = _vadd(at, (cx, cy, z_slab))
                bpy.context.collection.objects.link(rgrp)
                ctx.add(rgrp, bid, f'{bid}.{s}', f'{bid}.s{s}_sh{k}_r{r}', f'{bid}.rubble')
                rad = 0.65 + 0.38 * _fracture_hash((s + 1) * 97 + k * 17 + r * 7)
                bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=rad, location=(0.0, 0.0, 0.0))
                rob = bpy.context.active_object
                rob.name = f'{bid}_rub_{s}_{k}_{r}'
                rob.scale = (1.1, 1.0, 0.65)
                rob.data.materials.append(mats['concrete'])
                rob.parent = rgrp
        for c, (ox, oy) in enumerate(col_offs):
            cgrp = bpy.data.objects.new(f'{bid}_s{s}_col{c}', None)
            cgrp.location = _vadd(at, (ox, oy, z_col))
            bpy.context.collection.objects.link(cgrp)
            ctx.add(cgrp, bid, f'{bid}.{s}', f'{bid}.s{s}_col{c}', f'{bid}.columns')
            cob = L.box(f'{bid}_cbody_{s}_{c}', (0.0, 0.0, 0.0), (col_w, col_w, col_h), mats['concrete'], bevel=0.01)
            cob.parent = cgrp
            sx = -1.0 if ox > 0 else 1.0
            sy = -1.0 if oy > 0 else 1.0
            for idx_g, (gloc, gdim, gmat) in enumerate((
                ((sx * (W * 0.21), sy * 0.08, -col_h * 0.36), (W * 0.40, 0.22, col_h * 0.26), mats['concrete']),
                ((sx * 0.08, sy * (D * 0.21), -col_h * 0.36), (0.22, D * 0.40, col_h * 0.26), mats['concrete']),
                ((sx * (W * 0.20), sy * 0.14, col_h * 0.12), (W * 0.38, 0.05, col_h * 0.68), mats['glass']),
                ((sx * 0.14, sy * (D * 0.20), col_h * 0.12), (0.05, D * 0.38, col_h * 0.68), mats['glass']),
            )):
                gob = L.box(f'{bid}_cglz_{s}_{c}_{idx_g}', gloc, gdim, gmat, bevel=0.005)
                gob.parent = cgrp
    dust_mat = bpy.data.materials.new(f'{bid}_dust_mat')
    dust_mat.use_nodes = True
    bsdf = dust_mat.node_tree.nodes.get('Principled BSDF')
    if bsdf:
        bsdf.inputs['Base Color'].default_value = (0.64, 0.61, 0.56, 1.0)
        bsdf.inputs['Roughness'].default_value = 0.98
        bsdf.inputs['Alpha'].default_value = 0.32
    dust_mat.blend_method = 'BLEND'
    dust_ring = [
        ( W * 0.32, -D * 0.28, 0.9), ( W * 0.48,  D * 0.18, 1.1),
        (-W * 0.24,  D * 0.42, 1.0), (-W * 0.44, -D * 0.26, 0.9),
        ( W * 0.08,  D * 0.04, 1.6), ( W * 0.58, -D * 0.04, 1.0),
        (-W * 0.06, -D * 0.48, 1.0), ( W * 0.26,  D * 0.44, 1.2),
        (-W * 0.42,  D * 0.20, 1.1), ( W * 0.00,  D * 0.00, 2.4),
    ]
    for d_i, (dx, dy, dz) in enumerate(dust_ring):
        dgrp = bpy.data.objects.new(f'{bid}_dust_{d_i}', None)
        dgrp.location = _vadd(at, (dx, dy, dz))
        bpy.context.collection.objects.link(dgrp)
        ctx.add(dgrp, bid, f'{bid}.dust_{d_i}', f'{bid}.dust')
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=1.4, location=(0.0, 0.0, 0.0))
        sob = bpy.context.active_object
        sob.name = f'{bid}_dust_m_{d_i}'
        sob.scale = (1.0, 1.0, 0.55)
        sob.data.materials.append(dust_mat)
        sob.parent = dgrp


def _build_mep_risers(ctx, bid, at, p, mats):
    H = float(p.get('height', 40.0))
    W = float(p.get('width', 6.0))
    zones = max(1, min(5, int(round(p.get('zones', 3)))))
    z_mats = [mats['mep_z0'], mats['mep_z1'], mats['mep_z2'], mats['mep_z3'], mats['mep_z4']]
    zh = H / zones
    for z in range(zones):
        z0, z1 = z * zh, (z + 1) * zh
        zm = z_mats[z % len(z_mats)]
        x_pipe = -W * 0.34 + z * 0.55
        ctx.add(L.cylinder(f'{bid}_riser_{z}', _vadd(at, (x_pipe, 0.0, z0)), _vadd(at, (x_pipe, 0.0, z1)), 0.22, zm), bid, f'{bid}.risers')
        if z > 0:
            ctx.add(L.box(f'{bid}_tank_{z}', _vadd(at, (-W * 0.25, 0.0, z0 + 0.65)), (W * 0.38, 1.35, 1.2), zm, bevel=0.01), bid, f'{bid}.tanks')
            ctx.add(L.box(f'{bid}_manifold_{z}', _vadd(at, (-W * 0.25, 0.0, z0 + 0.08)), (W * 0.44, 1.45, 0.16), mats['steel'], bevel=0.008), bid, f'{bid}.tanks')
    if p.get('elevator', True):
        ex = W * 0.24
        sw, sd = min(2.6, W * 0.42), 2.4
        for sx in (-1, 1):
            for sy in (-1, 1):
                ctx.add(L.box(f'{bid}_rail_{sx}_{sy}', _vadd(at, (ex + sx * (sw / 2), sy * (sd / 2), H / 2)), (0.12, 0.12, H), mats['frame'], bevel=0.005), bid, f'{bid}.shaft')
        ctx.add(L.box(f'{bid}_cab', _vadd(at, (ex, 0.0, H * 0.35)), (sw - 0.24, sd - 0.24, 3.0), mats['cab_glow'], bevel=0.02), bid, f'{bid}.cab')
        ctx.add(L.cylinder(f'{bid}_hoist', _vadd(at, (ex, 0.0, H * 0.35 + 1.5)), _vadd(at, (ex, 0.0, H)), 0.05, mats['steel']), bid, f'{bid}.shaft')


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
    'acrylic_pool': _build_acrylic_pool,
    'bridge_bearing': _build_bridge_bearing,
    'foundation_piles': _build_foundation_piles,
    'tuned_mass_damper': _build_tuned_mass_damper,
    'fracture_tower': _build_fracture_tower,
    'mep_risers': _build_mep_risers,
}


def build_blocks(ctx, resolved_blocks, look=None):
    """Build all resolved blocks from film.compiled.json into the current Blender scene."""
    mats = _palette(look)
    for blk in resolved_blocks:
        fn = BUILDERS[blk['type']]
        if blk['type'] in ('rc_building', 'acrylic_pool'):
            fn(ctx, blk['id'], tuple(blk['at']), blk['params'], mats, resolved_blocks)
        else:
            fn(ctx, blk['id'], tuple(blk['at']), blk['params'], mats)
