"""Corner-column removal explainer (9:16): geometry only.

Camera, timing, visibility and motion live in film.json; this module builds objects and registers them
under node names with ctx.add().  Artistic architectural study, not a structural analysis.
World: +X right street, -Y front street, Z up.  The free corner is (+X, -Y).
"""
import math

import bpy
from mathutils import Vector

H = 1.7                       # storey height
N = 5                         # storeys
XS = (-3.9, 0.0, 3.9)         # column grid
YS = (-3.5, 0.0, 3.5)
HX, HY = 4.2, 3.8             # slab half sizes
CW = 0.44                     # column width
CORNER = (XS[2], YS[0])
CORE = (-2.7, 2.3)            # stiff rear-left core = twist axis
MACRO_X = 60.0
SAG = 0.34                    # exaggerated corner drop at sag = 1
L = None                      # mograph.blender.lib, taken from the context

def level(k):
    return ('s0', 's1')[k] if k < 2 else 'hi'

def build_world(ctx):
    global L
    L = ctx.L
    M = materials()
    parts = {k: L.import_part(ctx.parts_dir / f'{k}.glb', M[m]) for k, m in
             {'hex_bolt': 'zinc', 'batten_strap': 'jacket', 'l_angle': 'jacket', 'base_plate': 'jacket',
              'gusset': 'brace', 'head_bracket': 'frame', 'slip_track': 'track'}.items()}

    def add(obj, tag, k=0, *extra, **flags):
        return ctx.add(obj, f'{tag}.{level(k)}', *extra, **flags)

    levels = [ctx.add(L.empty(f'storey_{k}', (CORE[0], CORE[1], 0)), f'storey.{k}') for k in range(N)]
    add(L.box('plinth', (0, 0, -0.23), (10.3, 9.5, 0.44), M['plinth'], bevel=0.05), 'base')

    columns(ctx, M, add, levels)
    outline(ctx, M)
    slabs_and_beams(M, add, levels)
    facade(M, add, levels)
    corner_glass(M, add, levels)
    roof(M, add, levels[N - 1])
    load_rig(ctx, M)
    torsion_rig(ctx, M)
    rebar_rig(ctx, M)
    jacket_rig(ctx, M, parts)
    brace_rig(ctx, M, levels, parts)
    macro_rig(ctx, M, parts)

# ------------------------------------------------------------------ materials
def materials():
    m = L.material
    return {
        'plinth': m('travertine', '#d6cfc0', 0.8, noise=0.16, noise_scale=3.5),
        'slab': m('concrete_slab', '#cfcbc3', 0.82, noise=0.14, noise_scale=2.6),
        'conc': m('concrete_column', '#bcb8b0', 0.8, noise=0.2, noise_scale=4.5),
        'core': m('concrete_core', '#aaa69e', 0.85, noise=0.18, noise_scale=3),
        'frame': m('dark_aluminium', '#2b3035', 0.38, 0.75),
        'pier': m('graphite_panel', '#3b4045', 0.55, 0.35, noise=0.06),
        'wood': m('oak_louvre', '#a8713f', 0.55, noise=0.4, noise_scale=5, grain=(9, 9, 0.6)),
        'floorwood': m('oak_floor', '#b08a63', 0.6, noise=0.25, noise_scale=4, grain=(0.7, 8, 1)),
        'clear_glass': m('detail_glass', '#8fb4c0', 0.03, 0.3, alpha=0.24),
        'glass': m('facade_glass', '#56707c', 0.04, 0.35, alpha=0.40),
        'rail': m('rail_glass', '#a9c6cc', 0.03, 0.2, alpha=0.18),
        'wall': m('plaster', '#d9d2c4', 0.9, noise=0.05),
        'lamp': m('warm_strip', '#ffd9a0', 0.5, emit=1.6),
        'leaf': m('foliage', '#66794b', 0.85, noise=0.5, noise_scale=14),
        'zinc': m('zinc_steel', '#aeb3ba', 0.3, 0.95),
        'jacket': m('jacket_steel', '#24505a', 0.36, 0.8, noise=0.08, noise_scale=9),
        'brace': m('brace_steel', '#355f72', 0.42, 0.75, noise=0.08),
        'track': m('track_aluminium', '#4a525c', 0.32, 0.85, alpha=0.3),
        'rebar': m('rebar_steel', '#5b4a40', 0.42, 0.85, noise=0.3, noise_scale=30),
        'stirrup': m('stirrup_steel', '#70767d', 0.34, 0.9),
        'anchor': m('anchor_bar', '#12a7b0', 0.35, 0.5, emit=0.75),
        'amber': m('flow_amber', '#e8920c', 0.45, emit=0.55),
        'red': m('flow_red', '#d93a2b', 0.45, emit=0.35),
        'teal': m('flow_teal', '#13857a', 0.45, emit=0.3),
        'pin_cr': m('pin_stiffness', '#1f4fb4', 0.3, 0.1, emit=0.12),
        'pin_cm': m('pin_mass', '#e59a12', 0.3, 0.1, emit=0.12),
        'crack': m('glass_fracture', '#f4fbff', 0.2, emit=1.4),
        'gasket': m('slip_strip', '#14d6bd', 0.5, emit=1.5),
        'sealant': m('dark_void', '#111417', 0.8),
    }

# ------------------------------------------------------------------ building
def columns(ctx, M, add, levels):
    for k in range(N):
        z = k * H + (H - 0.2) / 2
        for x in XS:
            for y in YS:
                corner = (x, y) == CORNER
                edge = (x, y) in ((XS[1], YS[0]), (XS[2], YS[1]))
                inner = (x, y) == (XS[1], YS[1])
                tag = 'corner_col' if corner else 'edge_col' if edge else 'inner_col' if inner else 'col'
                extra = [f'corner_col_k{k}'] if corner else []
                if k < 2 and (edge or inner):
                    extra.append('pulse_edge' if edge else 'pulse_inner')
                col = L.box(f'col_{k}', (x, y, z - 0.002), (CW, CW, H - 0.204), M['conc'], levels[k])
                add(col, tag, k, *extra, column=True)
                if k < 2 and (edge or inner):
                    # B10: keeps the column continuous while the slabs are hidden in the rebar beat
                    fill = L.box('joint_fill', (x, y, k * H + H - 0.102), (CW, CW, 0.2), M['conc'], levels[k])
                    ctx.add(fill, f'joint_fill.{tag}', column=True)
        # stiff rear-left shear core
        for name, at, size in (('core_back', (-2.75, 3.42, z), (2.1, 0.2, H - 0.188)),
                               ('core_side', (-3.8, 2.3, z), (0.2, 2.05, H - 0.188)),
                               ('core_lift', (-2.1, 2.25, z), (0.2, 1.5, H - 0.188))):
            add(L.box(name, at, size, M['core'], levels[k]), 'core', k, 'pulse_core')

def outline(ctx, M):
    """S06: the removed column as a ghost outline."""
    x, y = CORNER
    half = CW / 2
    for k in range(2):
        z0, z1 = k * H + 0.03, k * H + H - 0.23
        pts = [(x - half, y - half), (x + half, y - half), (x + half, y + half), (x - half, y + half)]
        for px, py in pts:
            ctx.add(L.tube(f'outline_{k}', [(px, py, z0), (px, py, z1)], 0.018, M['red']), 'outline')
        for z in (z0, z1):
            ctx.add(L.tube(f'outline_{k}', [(px, py, z) for px, py in pts], 0.018, M['red'], closed=True), 'outline')

def corner_drop(x, y):
    u = max(0.0, min(1.0, x / HX))
    v = max(0.0, min(1.0, -y / HY))
    return SAG * (u * v) ** 1.6

def slabs_and_beams(M, add, levels):
    def field(x, y, z):
        return corner_drop(x, y)

    for k in range(N):
        z = (k + 1) * H
        # fixed three-quarters + the doubly cantilevered quadrant
        add(L.box('slab_back', (0, HY / 2, z - 0.1), (2 * HX, HY, 0.2), M['slab'], levels[k]), 'slab', k)
        add(L.box('slab_left', (-HX / 2, -HY / 2, z - 0.1), (HX, HY, 0.2), M['slab'], levels[k]), 'slab', k)
        plate = L.sag_box(f'slab_corner_{k}', (HX / 2, -HY / 2, z - 0.1), (HX, HY, 0.2), M['slab'], field, levels[k])
        add(plate, 'corner_slab', k, 'sag')
        bz = z - 0.47
        # beams butt against each other: no coincident faces at the free corner
        for name, at, size in (('beam_front', (1.925, YS[0], bz), (4.29, 0.34, 0.54)),
                               ('beam_right', (XS[2], -1.58, bz), (0.34, 3.5, 0.54))):
            beam = L.sag_box(f'{name}_{k}', at, size, M['conc'], field, levels[k])
            add(beam, 'corner_beam', k, 'sag', 'pulse_corner')
        for name, at, size in (('beam_front_back', (-2.17, YS[0], bz), (3.9, 0.34, 0.54)),
                               ('beam_right_back', (XS[2], 1.8, bz), (0.34, 3.26, 0.54)),
                               ('beam_mid', (0, 0, bz), (7.8, 0.3, 0.42)),
                               ('beam_rear', (0, YS[2], bz), (7.8, 0.3, 0.42)),
                               ('beam_leftside', (XS[0], 0, bz), (0.3, 6.7, 0.42))):
            add(L.box(name, at, size, M['conc'], levels[k]), 'beam', k)

def facade(M, add, levels):
    """Front (-Y) and right (+X) street elevations plus quiet rear faces."""
    for k in range(N):
        z0, z1 = k * H, (k + 1) * H - 0.2
        h, zc = z1 - z0, (z0 + z1) / 2
        g = levels[k]

        def part(name, at, size, mat, bevel=0.006):
            return add(L.box(name, at, size, M[mat], g, bevel=bevel), 'facade', k)

        def sag_part(name, at, size, mat, k=k, z0=z0, h=h):
            def field(x, y, z):
                share = 1.0 if k else max(0.0, min(1.0, (z - z0) / h))
                return corner_drop(x, y) * share
            if corner_drop(at[0] + size[0] / 2, at[1] - size[1] / 2) < 0.001:      # never enters the cantilever
                return part(name, at, size, mat)
            return add(L.sag_box(name, at, size, M[mat], field, g, cuts=6), 'facade', k, 'sag')

        # panes stop short of the slabs: no glass contact
        gh, gz = h - 0.012, zc - 0.001
        for front, lo, hi, plane in ((True, -4.05, 1.55, -3.36), (False, -1.55, 3.65, 3.76)):
            def face(u, depth_at, name, w, mat, height, z, depth):
                at = (u, depth_at, z) if front else (depth_at, u, z)
                size = (w, depth, height) if front else (depth, w, height)
                sag_part(name, at, size, mat)

            span = hi - lo
            face((lo + hi) / 2, plane, 'pane', span, 'glass', gh, gz, 0.03)
            for i in range(8):
                face(lo + span * i / 7, plane + (-0.03 if front else 0.03), 'mullion', 0.05, 'frame', h, zc, 0.08)
            face((lo + hi) / 2, plane, 'transom', span, 'frame', 0.06, z0 + h * 0.74, 0.09)
        out_y, out_x = -HY - 0.02, HX + 0.02
        if k == 0:
            continue
        # piers, oak louvres and balconies give each floor its rhythm
        part('pier_f', (-1.95, -3.56, zc), (0.3, 0.3, h), 'pier')
        part('pier_r', (3.96, 1.95, zc), (0.3, 0.3, h), 'pier')
        for i in range(8):
            if k in (1, 3):
                part('louvre_f', (-4.0 + i * 0.1, -3.78, zc), (0.045, 0.07, h - 0.08), 'wood')
            part('louvre_r', (4.18, 2.75 + i * 0.11, zc), (0.07, 0.05, h - 0.08), 'wood')
        part('timber_fin', (1.49, -3.52, zc), (0.14, 0.16, h), 'wood')
        part('timber_fin_r', (3.92, -1.49, zc), (0.16, 0.14, h), 'wood')
        # balconies: left-of-centre on the front, rear bay on the right street
        part('deck_f', (-1.0, out_y - 0.27, z0 - 0.04), (2.5, 0.55, 0.1), 'floorwood')
        part('rail_f', (-1.0, out_y - 0.52, z0 + 0.38), (2.5, 0.025, 0.72), 'rail', bevel=0)
        part('cap_f', (-1.0, out_y - 0.52, z0 + 0.76), (2.56, 0.05, 0.035), 'frame')
        part('deck_r', (out_x + 0.27, 2.4, z0 - 0.04), (0.55, 2.3, 0.1), 'floorwood')
        part('rail_r', (out_x + 0.52, 2.4, z0 + 0.38), (0.025, 2.3, 0.72), 'rail', bevel=0)
        part('cap_r', (out_x + 0.52, 2.4, z0 + 0.76), (0.05, 2.36, 0.035), 'frame')
    for k in range(N):
        z0, h = k * H, H - 0.2
        g = levels[k]
        for x in (-1.0, 1.0, 3.0):
            add(L.box('rear_pane', (x, 3.56, z0 + h / 2 - 0.001), (1.69, 0.04, h - 0.012), M['glass'], g), 'facade', k)
            add(L.box('rear_fin', (x + 0.95, 3.6, z0 + h / 2), (0.2, 0.1, h), M['pier'], g), 'facade', k)
        add(L.box('left_wall', (-3.97, -1.0, z0 + h / 2), (0.14, 3.6, h), M['wall'], g), 'facade', k)
        # interior: partitions, furniture silhouettes and a warm cove
        for name, at, size, mat, bevel in (
                ('partition', (-0.2, 1.4, z0 + h / 2), (2.6, 0.1, h), 'wall', 0.012),
                ('cabinet', (0.9, 1.28, z0 + 0.5), (1.4, 0.16, 1.0), 'wood', 0.012),
                ('sofa', (-2.3, -1.6, z0 + 0.22), (1.3, 0.6, 0.4), 'pier', 0.08),
                ('table', (0.6, -1.3, z0 + 0.34), (1.0, 0.6, 0.06), 'wood', 0.012),
                ('cove', (-0.6, 1.3, z0 + h - 0.04), (2.6, 0.08, 0.04), 'lamp', 0.012)):
            add(L.box(name, at, size, M[mat], g, bevel=bevel), 'interior', k)

def corner_glass(M, add, levels):
    """Post-free panoramic corner.  B08: it sags with the slabs.  B09: the glass sits inside the frames."""
    for k in range(N):
        z0, h = k * H, H - 0.2

        def field(x, y, z, k=k, z0=z0, h=h):
            # the ground storey stands on the plinth, so only its head follows the slab above
            share = 1.0 if k else max(0.0, min(1.0, (z - z0) / h))
            return corner_drop(x, y) * share

        def part(name, at, size, mat, *extra):
            obj = L.sag_box(f'{name}_{k}', at, size, M[mat], field, levels[k], cuts=6)
            add(obj, 'corner_glass', k, 'pano', 'sag', *extra)

        gz, gh = z0 + h / 2, h - 0.04
        part('pano_f', (2.80, -3.638, gz), (2.48, 0.012, gh), 'glass')
        part('pano_r', (4.03, -2.61, gz), (0.012, 2.06, gh), 'glass')
        part('pano_joint', (4.03, -3.638, z0 + h / 2), (0.04, 0.04, h), 'frame', 'pano_frame', 'pulse_corner')
        for u in (1.56, 2.82):
            part('pano_mull_f', (u, -3.64, z0 + h / 2), (0.045, 0.08, h), 'frame', 'pano_frame')
        for v in (-1.58, -2.6):
            part('pano_mull_r', (4.04, v, z0 + h / 2), (0.08, 0.045, h), 'frame', 'pano_frame')
        for z in (z0 + 0.035, z0 + h - 0.035):
            part('pano_sill_f', (2.82, -3.64, z), (2.6, 0.08, 0.05), 'frame', 'pulse_corner')
            part('pano_sill_r', (4.04, -2.6, z), (0.08, 2.1, 0.05), 'frame', 'pulse_corner')

def roof(M, add, g):
    z = N * H

    def part(name, at, size, mat, bevel=0.012):
        return add(L.box(name, at, size, M[mat], g, bevel=bevel), 'roof', N - 1)

    for s in (-1, 1):
        part('parapet_y', (0, s * (HY - 0.09), z + 0.22), (2 * HX, 0.18, 0.44), 'slab')
        part('parapet_x', (s * (HX - 0.09), 0, z + 0.22), (0.18, 2 * HY - 0.36, 0.44), 'slab')
        part('roofrail_y', (0, s * (HY - 0.09), z + 0.68), (2 * HX, 0.02, 0.46), 'rail', bevel=0)
        part('roofrail_x', (s * (HX - 0.09), 0, z + 0.68), (0.02, 2 * HY - 0.2, 0.46), 'rail', bevel=0)
        part('roofcap_y', (0, s * (HY - 0.09), z + 0.92), (2 * HX, 0.045, 0.035), 'frame')
        part('roofcap_x', (s * (HX - 0.09), 0, z + 0.92), (0.045, 2 * HY - 0.2, 0.035), 'frame')
    penthouse(part, z)
    part('penthouse_door', (-2.3, 0.03, z + 0.57), (0.55, 0.05, 1.14), 'frame')
    for x in (0.25, 2.9):
        for y in (-1.6, 1.4):
            part('pergola_post', (x, y, z + 0.66), (0.09, 0.09, 1.32), 'frame')
    for y in (-1.6, 1.4):
        part('pergola_beam', (1.58, y, z + 1.32), (2.78, 0.09, 0.1), 'frame')
    for i in range(12):
        part('pergola_slat', (0.28 + i * 0.237, -0.1, z + 1.41), (0.07, 3.3, 0.07), 'wood')
    for px, py in ((-3.2, -2.9), (-2.1, -2.9), (2.9, 2.8), (1.8, 2.8), (2.0, -2.9)):
        part('planter', (px, py, z + 0.16), (0.9, 0.45, 0.32), 'core')
        for i in range(6):
            at = (px - 0.3 + 0.12 * i, py + 0.07 * math.sin(i * 2.2), z + 0.42 + 0.06 * math.cos(i * 1.7))
            bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=0.14, location=at)
            leaf = bpy.context.object
            leaf.data.materials.append(M['leaf'])
            leaf.parent = g
            leaf.matrix_parent_inverse = g.matrix_basis.inverted()
            add(leaf, 'roof', N - 1)

def penthouse(part, z):
    """A real recessed window: wall ring 14 cm deep, frame inside the reveal, glass 5 cm behind the face."""
    face, deep = 0.05, 0.19
    x0, x1, top = -2.95, 0.05, 1.44
    wx0, wx1, wz0, wz1 = -1.2, -0.1, 0.12, 1.12

    def wall(a, b, c, d):
        part('penthouse_wall', ((a + b) / 2, (face + deep) / 2, z + (c + d) / 2), (b - a, deep - face, d - c),
             'slab', bevel=0)

    part('penthouse', ((x0 + x1) / 2, (deep + 2.65) / 2, z + top / 2), (x1 - x0, 2.65 - deep, top), 'slab', bevel=0)
    wall(x0, wx0, 0, top)
    wall(wx1, x1, 0, top)
    wall(wx0, wx1, 0, wz0)
    wall(wx0, wx1, wz1, top)
    part('penthouse_cap', (-1.45, 1.35, z + 1.48), (3.16, 2.76, 0.1), 'slab')
    mid, w = (wx0 + wx1) / 2, wx1 - wx0
    part('window_back', (mid, deep - 0.012, z + (wz0 + wz1) / 2), (w - 0.02, 0.01, wz1 - wz0 - 0.02), 'sealant',
         bevel=0)
    for x in (wx0 + 0.025, mid, wx1 - 0.025):
        part('window_frame', (x, 0.105, z + (wz0 + wz1) / 2), (0.05, 0.04, wz1 - wz0), 'frame', bevel=0)
    for zz in (wz0 + 0.025, wz1 - 0.025):
        part('window_frame', (mid, 0.105, z + zz), (w - 0.1, 0.046, 0.05), 'frame', bevel=0)
    part('penthouse_window', (mid, 0.106, z + (wz0 + wz1) / 2), (w - 0.06, 0.012, wz1 - wz0 - 0.06), 'glass',
         bevel=0)

# ------------------------------------------------------------------ beat rigs
def load_rig(ctx, M):
    z = 2 * H + 0.55

    def note(obj, *nodes):
        ctx.add(obj, *nodes, 'load', annotation=True)

    for i, (a, b) in enumerate((((3.55, YS[0], z), (0.25, YS[0], z)), ((XS[2], -3.15, z), (XS[2], -0.25, z)))):
        arrow = L.flat_arrow(f'flow_slab_{i}', a, b, 0.3, 0.09, M['amber'])
        arrow['ve_grow_x'] = 1
        note(arrow, f'flow_slab_{i}', 'flow_slab')

    def arrow(name, points, radius, mat, *nodes):
        stem, tip = L.arrow(name, points, radius, mat)
        tip['ve_tip'] = 1
        note(stem, *nodes)
        note(tip, *nodes)

    for i, p in enumerate(([(0.0, -4.55, 2 * H + 0.35), (0.0, -4.55, 0.16)],
                           [(4.95, 0.0, 2 * H + 0.35), (4.95, 0.0, 0.16)])):
        arrow(f'flow_down_{i}', p, 0.09, M['teal'], f'flow_down_{i}', 'flow_down')
    arrow('deflection', [(4.75, -4.35, 2 * H + 0.75), (4.75, -4.35, 2 * H - 1.35)], 0.095, M['red'], 'deflection')
    for i, (centre, axis) in enumerate((((2.35, -4.42, 2 * H - 0.5), 'x'), ((4.82, -2.0, 2 * H - 0.5), 'y'))):
        pts = []
        for n in range(21):
            a = math.radians(-120 + n * 13.5)
            c, s = 0.46 * math.cos(a), 0.46 * math.sin(a)
            pts.append((centre[0], centre[1] + c, centre[2] + s) if axis == 'x'
                       else (centre[0] + c, centre[1], centre[2] + s))
        arrow(f'twist_{i}', pts, 0.05, M['red'], f'twist_{i}', 'twist_rings')

def pin(ctx, M, name, at, mat, top, foot):
    x, y = at
    head_z = top + 0.3
    out = [L.cylinder(f'{name}_stem', (x, y, foot), (x, y, head_z - 0.7), 0.035, M[mat]),
           L.cylinder(f'{name}_tip', (x, y, head_z - 0.8), (x, y, head_z - 0.08), 0.015, M[mat], radius_end=0.34)]
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=20, radius=0.4, location=(x, y, head_z + 0.08))
    ball = bpy.context.object
    ball.name = f'{name}_ball'
    ball.data.materials.append(M[mat])
    for f in ball.data.polygons:
        f.use_smooth = True
    out.append(ball)
    for o in out:
        ctx.add(o, name, 'pins', 'torsion', annotation=True)

def torsion_rig(ctx, M):
    top = N * H + 3.0
    pin(ctx, M, 'CR', CORE, 'pin_cr', top, N * H + 1.56)
    pin(ctx, M, 'CM', (-0.15, -0.75), 'pin_cm', top - 0.25, N * H + 0.04)
    radius, z = 5.3, N * H + 1.75
    body, head = L.ribbon_arc('torsion_arc', (CORE[0], CORE[1], z), radius, -96, 4, 0.55, 0.14, M['red'])
    head['ve_tip'] = 1
    for o in (body, head):
        ctx.add(o, 'torsion_arc', 'torsion', annotation=True)
    link = L.tube('eccentricity', [(CORE[0], CORE[1], top + 0.38), (0.05, -0.3, top + 0.13)], 0.035, M['sealant'])
    ctx.add(link, 'eccentricity', 'pins', 'torsion', annotation=True)

def rebar_rig(ctx, M):
    """Cages inside the two cantilever beams (with back span) and the diagonal corner beam."""
    zc = 2 * H - 0.47
    stirrups = []

    def cage(a, b, name):
        a, b = Vector(a), Vector(b)
        along = (b - a).normalized()
        side = Vector((-along.y, along.x, 0))
        length = (b - a).length

        def at(s, u, v):
            return tuple(a + along * s + side * u + Vector((0, 0, v)))

        for u in (-0.12, -0.04, 0.04, 0.12):
            ctx.add(L.tube(f'{name}_top', [at(0, u, 0.19), at(length - 0.12, u, 0.19), at(length - 0.04, u, 0.13),
                                           at(length - 0.04, u, -0.02)], 0.036, M['rebar']), 'bars', 'rebar')
        for u in (-0.12, 0.0, 0.12):
            ctx.add(L.tube(f'{name}_bottom', [at(0, u, -0.19), at(length - 0.06, u, -0.19)], 0.032, M['rebar']),
                    'bars', 'rebar')
        n = int(length / 0.26)
        for i in range(n):
            s = 0.1 + (length - 0.25) * i / max(1, n - 1)
            loop = L.rounded_rect(0, 0, 0.33, 0.47, 0.06, lambda u, v: at(s, u, v))
            stirrups.append((L.tube(f'{name}_stirrup', loop, 0.022, M['stirrup'], closed=True), i / n))

    cage((-1.5, YS[0], zc), (4.05, YS[0], zc), 'front')
    cage((XS[2], 1.4, zc), (XS[2], -3.65, zc), 'right')
    cage((-0.6, 0.55, zc), (3.82, -3.42, zc), 'diagonal')
    for o, u in stirrups:
        ctx.add(o, f'stirrups.{min(9, int(u * 10))}', 'rebar')
    # bent-up diagonal anchorage bars crossing each support into the back span
    for u in (-0.07, 0.07):
        for name, pts in (('anchor_front', [(3.7, YS[0] + u, zc + 0.33), (0.9, YS[0] + u, zc + 0.33),
                                            (-0.5, YS[0] + u, zc - 0.15), (-1.45, YS[0] + u, zc - 0.15)]),
                          ('anchor_right', [(XS[2] + u, -3.3, zc + 0.33), (XS[2] + u, -1.4, zc + 0.33),
                                            (XS[2] + u, -0.2, zc - 0.15), (XS[2] + u, 1.35, zc - 0.15)])):
            ctx.add(L.tube(name, pts, 0.055, M['anchor']), 'anchors', 'rebar')
    a, b = Vector((-0.6, 0.55, zc)), Vector((3.82, -3.42, zc))
    diagonal = L.box('diagonal_beam', (a + b) / 2, ((b - a).length, 0.42, 0.54), M['conc'])
    diagonal.rotation_euler = (0, 0, math.atan2(b.y - a.y, b.x - a.x))
    ctx.add(diagonal, 'diag_beam')

def jacket_rig(ctx, M, parts):
    half = CW / 2

    def put(obj, node):
        ctx.add(obj, node, 'jacket')

    for x, y in ((XS[1], YS[0]), (XS[2], YS[1])):
        put(L.instance('jacket_base', parts['base_plate'], (x, y, -0.006)), 'jacket_base')
        for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            put(L.instance('anchor_bolt', parts['hex_bolt'], (x + dx * 0.33, y + dy * 0.33, 0.04)), 'jacket_base')
        for k in range(2):
            z0, h = k * H, H - 0.2 - (0.54 - 0.2 if k else 0.0)
            for i, (dx, dy) in enumerate(((-1, -1), (1, -1), (1, 1), (-1, 1))):
                origin = (x + dx * (half + 0.022), y + dy * (half + 0.022), z0 + 0.05)
                angle = L.instance('jacket_angle', parts['l_angle'], origin, rot=(0, 0, i * math.pi / 2),
                                   scale=(1, 1, h - 0.06))
                put(angle, f'jacket_angle{i}.{k}')
            for n in range(4):
                z = z0 + 0.22 + n * (h - 0.34) / 3
                for face in range(4):
                    a = face * math.pi / 2
                    normal = Vector((math.sin(a), -math.cos(a), 0))
                    tangent = Vector((math.cos(a), math.sin(a), 0))
                    centre = Vector((x, y, z)) + normal * (half + 0.036)
                    put(L.instance('batten', parts['batten_strap'], centre, rot=(0, 0, a), scale=(0.94, 1, 1)),
                        f'jacket_strap{face}.{k * 4 + n}')
                    for s in (-0.19, 0.19):
                        p = centre + tangent * s + normal * 0.012
                        axis = normal.to_track_quat('Z', 'Y').to_euler()
                        put(L.instance('hex_bolt', parts['hex_bolt'], p, rot=axis), f'jacket_bolt{face}.{k * 4 + n}')

def brace_rig(ctx, M, levels, parts):
    """Balancing X-bracing on the left bay of the front street, one X per storey."""
    x0, x1, y = -4.05, -2.34, -4.0
    for k in range(N):
        z0, z1 = k * H + 0.04, (k + 1) * H - 0.16
        g = levels[k]

        def put(obj, kind):
            ctx.add(obj, f'brace_{kind}.{k}', 'brace', 'braces')

        for a, b, off in (((x0, z0), (x1, z1), 0.0), ((x1, z0), (x0, z1), -0.11)):
            put(L.cylinder(f'brace_{k}', (a[0], y + off, a[1]), (b[0], y + off, b[1]), 0.075, M['brace'], g, sides=8),
                'bar')
        for x, sx in ((x0, 1), (x1, -1)):
            for z, sz in ((z0, 1), (z1, -1)):
                put(L.instance('gusset', parts['gusset'], (x - sx * 0.04, y + 0.09, z), g,
                               scale=(sx * 0.72, 1, sz * 0.72)), 'gusset')
                put(L.instance('brace_bolt', parts['hex_bolt'], (x + sx * 0.05, y - 0.19, z + sz * 0.08), g,
                               rot=(math.pi / 2, 0, 0)), 'bolt')
        for x in (x0, x1):
            put(L.box('brace_post', (x, y + 0.04, (z0 + z1) / 2), (0.13, 0.13, H - 0.04), M['brace'], g), 'post')

def macro_rig(ctx, M, parts):
    """Vertical A/B: rigid head (cracks under slab creep) above a sliding deflection head."""
    X = MACRO_X

    def put(obj, *nodes, **flags):
        ctx.add(obj, *nodes, 'macro', **flags)
        return obj

    put(L.box('macro_plinth', (X, 0, 0.07), (3.5, 1.2, 0.14), M['plinth'], bevel=0.02))
    for unit, base in (('slide', 0.14), ('rigid', 2.62)):
        slab_z = base + 1.92                       # underside of the concrete slab
        moving = ctx.add(L.empty(f'{unit}_slab_group', (X, 0, 0)), 'creep')

        def mbox(name, at, size, mat, parent=None, bevel=0.012, nodes=()):
            return put(L.box(name, at, size, M[mat], parent, bevel=bevel), *nodes)

        mbox(f'{unit}_slab', (X, 0.08, slab_z + 0.2), (3.25, 0.85, 0.4), 'slab', moving)
        mbox(f'{unit}_sill', (X, 0, base + 0.06), (2.5, 0.26, 0.12), 'frame')
        for s in (-1, 1):
            top = slab_z - (0.42 if unit == 'slide' else 0.18)
            mbox(f'{unit}_jamb', (X + s * 1.2, 0, (base + top) / 2), (0.11, 0.2, top - base), 'frame')
        pane_top = slab_z - 0.25
        if unit == 'rigid':
            put(L.instance('rigid_bracket', parts['head_bracket'], (X, -0.13, slab_z - 0.12), moving))
            mbox('rigid_head', (X, 0.0, slab_z - 0.13), (2.5, 0.22, 0.26), 'frame', moving, nodes=('rigid_head',))
            for dx in (-0.9, -0.3, 0.3, 0.9):
                put(L.instance('rigid_bolt', parts['hex_bolt'], (X + dx, -0.15, slab_z - 0.1), moving,
                               rot=(math.pi / 2, 0, 0)))
        else:
            put(L.instance('slip_track', parts['slip_track'], (X, 0, slab_z), moving))
            for dx in (-0.95, 0.0, 0.95):
                put(L.instance('slide_bolt', parts['hex_bolt'], (X + dx, -0.132, slab_z - 0.07), moving,
                               rot=(math.pi / 2, 0, 0)))
            mbox('slide_strip', (X, 0, pane_top + 0.045), (2.28, 0.17, 0.085), 'gasket', bevel=0.004,
                 nodes=('slip',))
            mbox('slide_cap', (X, 0, pane_top - 0.02), (2.28, 0.07, 0.06), 'frame', bevel=0.004)
        pane_bottom = base + 0.11
        mbox(f'{unit}_pane', (X, 0, (pane_top + pane_bottom) / 2), (2.3, 0.035, pane_top - pane_bottom),
             'clear_glass', bevel=0)
        if unit == 'rigid':
            for c in L.cracks('fracture', (-0.1, pane_top - 0.1), lambda u, v: (X + u, -0.035, v), M['crack'],
                              bounds=(-1.12, 1.12, pane_bottom + 0.04, pane_top - 0.03), reach=1.35):
                put(c, f"crack_{c.name.split('.')[0].rsplit('_', 1)[1]}")
        ax = X + 1.5
        stem, tip = L.arrow(f'{unit}_creep', [(ax, -0.2, slab_z - 0.02), (ax, -0.2, slab_z - 0.62)], 0.045,
                            M['red'], moving)
        tip['ve_tip'] = 1
        arrow = 'creep_arrow.hi' if unit == 'rigid' else 'creep_arrow.lo'
        put(stem, arrow, annotation=True)
        put(tip, arrow, annotation=True)
