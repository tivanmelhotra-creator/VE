"""Corner-column removal explainer (9:16), synced to the Persian narration.

Artistic architectural study, not a structural analysis: displacements are exaggerated cues.
World: +X right street, -Y front street, Z up.  The free corner is (+X, -Y).
"""
import math
from pathlib import Path

import bpy
from mathutils import Vector

from mograph.blender import lib as L

DURATION = 101.09
FBX_TIME = 93.0                # state exported to FBX: the strengthened building
H = 1.7                       # storey height
N = 5                         # storeys
XS = (-3.9, 0.0, 3.9)         # column grid
YS = (-3.5, 0.0, 3.5)
HX, HY = 4.2, 3.8             # slab half sizes
CW = 0.44                     # column width
CORNER = (XS[2], YS[0])
CORE = (-2.7, 2.3)            # stiff rear-left core = twist axis
MACRO_X = 60.0

# beat name -> (start, end); cut points follow the narration pauses
BEATS = [('intro', 0.0, 12.3), ('cantilever', 12.3, 16.25), ('load', 16.25, 28.0), ('torsion', 28.0, 45.25),
         ('rebar', 45.25, 56.9), ('jacket', 56.9, 62.1), ('brace', 62.1, 66.6), ('macro', 66.6, 84.6),
         ('final', 84.6, DURATION)]
T = {name: (a, b) for name, a, b in BEATS}

# Contact-sheet / QA samples: (label, seconds)
QA_FRAMES = [('1a corner column blinking', 1.4), ('1b column removal', 3.9), ('1c panoramic corner', 7.2), ('1d two cantilevers', 15.0),
             ('2 deflection + load path', 27.2), ('3 seismic torsion CR/CM', 39.0), ('4 rebar cage', 53.0),
             ('5a steel jackets x2', 60.8), ('5b balancing braces', 65.5), ('6a creep: rigid vs slip', 72.0),
             ('6b cracked vs intact', 83.0), ('6c strengthened summary', 93.0)]


def build(project_dir):
    scene = L.reset()
    parts_dir = Path(project_dir) / 'assets' / 'parts'
    M = materials()
    parts = {k: L.import_part(parts_dir / f'{k}.glb', M[m]) for k, m in
             {'hex_bolt': 'zinc', 'batten_strap': 'jacket', 'l_angle': 'jacket', 'base_plate': 'jacket',
              'gusset': 'brace', 'head_bracket': 'frame', 'slip_track': 'track'}.items()}
    L.studio()
    reg = []                                       # (object, tag, storey)

    def add(obj, tag, storey=0):
        reg.append((obj, tag, storey))
        return obj

    levels = [L.empty(f'storey_{k}', (CORE[0], CORE[1], 0)) for k in range(N)]
    plinth = L.box('plinth', (0, 0, -0.23), (10.3, 9.5, 0.44), M['plinth'], bevel=0.05)
    add(plinth, 'base')

    columns(M, add, levels)
    sag_keys = slabs_and_beams(M, add, levels)
    facade(M, add, levels)
    corner_glass(M, add, levels)
    roof(M, add, levels[N - 1])
    load = load_rig(M, add)
    torsion = torsion_rig(M, add)
    cage = rebar_rig(M, add)
    jackets = jacket_rig(M, add, parts)
    braces = brace_rig(M, add, levels, parts)
    macro = macro_rig(M, add, parts)

    visibility(reg)
    animate_corner(reg)
    animate_sag(sag_keys)
    animate_cantilever(reg)
    animate_load(load, reg)
    animate_torsion(levels, torsion, reg)
    animate_rebar(cage)
    animate_jackets(jackets, reg)
    animate_braces(braces, reg)
    animate_macro(macro)
    cameras()
    scene.frame_start, scene.frame_end = 1, int(math.ceil(DURATION * L.FPS))
    return scene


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
def columns(M, add, levels):
    for k in range(N):
        z = k * H + (H - 0.2) / 2
        for x in XS:
            for y in YS:
                corner = (x, y) == CORNER
                edge = (x, y) in ((XS[1], YS[0]), (XS[2], YS[1]))
                tag = 'corner_col' if corner else 'edge_col' if edge else 'inner_col' if (x, y) == (XS[1], YS[1]) else 'col'
                mat = M['conc']
                add(L.box(f'col_{k}', (x, y, z - 0.002), (CW, CW, H - 0.204), mat, levels[k]), tag, k)
        # stiff rear-left shear core
        add(L.box('core_back', (-2.75, 3.42, z), (2.1, 0.2, H - 0.2), M['core'], levels[k]), 'core', k)
        add(L.box('core_side', (-3.8, 2.3, z), (0.2, 2.05, H - 0.2), M['core'], levels[k]), 'core', k)
        add(L.box('core_lift', (-2.1, 2.25, z), (0.2, 1.5, H - 0.2), M['core'], levels[k]), 'core', k)


def sag_field(amount):
    def field(x, y):
        u = max(0.0, min(1.0, x / HX))
        v = max(0.0, min(1.0, -y / HY))
        return amount * (u * v) ** 1.6
    return field


def slabs_and_beams(M, add, levels):
    keys = []
    field = sag_field(0.34)
    for k in range(N):
        z = (k + 1) * H
        # fixed three-quarters + the doubly cantilevered quadrant
        add(L.box('slab_back', (0, HY / 2, z - 0.1), (2 * HX, HY, 0.2), M['slab'], levels[k]), 'slab', k)
        add(L.box('slab_left', (-HX / 2, -HY / 2, z - 0.1), (HX, HY, 0.2), M['slab'], levels[k]), 'slab', k)
        plate = L.sag_box(f'slab_corner_{k}', (HX / 2, -HY / 2, z - 0.1), (HX, HY, 0.2), M['slab'], field, levels[k])
        add(plate, 'corner_slab', k)
        keys.append(plate)
        bz = z - 0.47
        # edge beams: cantilever half (towards the free corner) and back-span half
        # beams butt against each other: no coincident faces at the free corner
        for name, at, size in (('beam_front', (1.925, YS[0], bz), (4.29, 0.34, 0.54)),
                               ('beam_right', (XS[2], -1.58, bz), (0.34, 3.5, 0.54))):
            beam = L.sag_box(f'{name}_{k}', at, size, M['conc'], field, levels[k])
            add(beam, 'corner_beam', k)
            keys.append(beam)
        add(L.box('beam_front_back', (-2.17, YS[0], bz), (3.9, 0.34, 0.54), M['conc'], levels[k]), 'beam', k)
        add(L.box('beam_right_back', (XS[2], 1.8, bz), (0.34, 3.26, 0.54), M['conc'], levels[k]), 'beam', k)
        add(L.box('beam_mid', (0, 0, bz), (7.8, 0.3, 0.42), M['conc'], levels[k]), 'beam', k)
        add(L.box('beam_rear', (0, YS[2], bz), (7.8, 0.3, 0.42), M['conc'], levels[k]), 'beam', k)
        add(L.box('beam_leftside', (XS[0], 0, bz), (0.3, 6.7, 0.42), M['conc'], levels[k]), 'beam', k)
    return keys


def facade(M, add, levels):
    """Front (-Y) and right (+X) street elevations plus quiet rear faces."""
    for k in range(N):
        z0, z1 = k * H, (k + 1) * H - 0.2
        h, zc = z1 - z0, (z0 + z1) / 2
        g = levels[k]

        def part(name, at, size, mat, tag='facade', bevel=0.006):
            return add(L.box(name, at, size, M[mat], g, bevel=bevel), tag, k)

        # front elevation, bays left of the corner zone: u in [-4.1, 1.55]
        def front(u, y, name, w, mat, height=h, z=zc, depth=0.06):
            part(name, (u, y, z), (w, depth, height), mat)

        def right(v, x, name, w, mat, height=h, z=zc, depth=0.06):
            part(name, (x, v, z), (depth, w, height), mat)

        for face, lo, hi, plane in ((front, -4.05, 1.55, -3.36), (right, -1.55, 3.65, 3.76)):
            span = hi - lo
            face((lo + hi) / 2, plane, 'pane', span, 'glass', depth=0.03)
            count = 7
            for i in range(count + 1):
                face(lo + span * i / count, plane + (-0.03 if face is front else 0.03), 'mullion', 0.05, 'frame',
                     depth=0.08)
            face((lo + hi) / 2, plane, 'transom', span, 'frame', height=0.06, z=z0 + h * 0.74, depth=0.09)
        out_y, out_x = -HY - 0.02, HX + 0.02
        if k == 0:
            continue
        # piers, oak louvres and balconies give each floor its rhythm
        for u in (-1.95, 0.0):
            part('pier_f', (u, -3.56, zc), (0.3, 0.3, h), 'pier')
        for v in (0.0, 1.95):
            part('pier_r', (3.96, v, zc), (0.3, 0.3, h), 'pier')
        for i in range(8):
            part('louvre_f', (-4.0 + i * 0.1, -3.78, zc), (0.045, 0.07, h - 0.08), 'wood') if k in (1, 3) else None
            part('louvre_r', (4.18, 2.75 + i * 0.11, zc), (0.07, 0.05, h - 0.08), 'wood')
        part('timber_fin', (1.62, -3.52, zc), (0.34, 0.16, h), 'wood')
        part('timber_fin_r', (3.92, -1.62, zc), (0.16, 0.34, h), 'wood')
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
        for i, x in enumerate((-1.0, 1.0, 3.0)):
            add(L.box('rear_pane', (x, 3.56, z0 + h / 2), (1.7, 0.04, h), M['glass'], g), 'facade', k)
            add(L.box('rear_fin', (x + 0.95, 3.6, z0 + h / 2), (0.2, 0.1, h), M['pier'], g), 'facade', k)
        add(L.box('left_wall', (-3.98, -1.0, z0 + h / 2), (0.14, 3.6, h), M['wall'], g), 'facade', k)
        # interior: partitions, furniture silhouettes and a warm cove
        add(L.box('partition', (-0.2, 1.4, z0 + h / 2), (2.6, 0.1, h), M['wall'], g), 'interior', k)
        add(L.box('cabinet', (0.9, 1.28, z0 + 0.5), (1.4, 0.16, 1.0), M['wood'], g), 'interior', k)
        add(L.box('sofa', (-2.3, -1.6, z0 + 0.22), (1.3, 0.6, 0.4), M['pier'], g, bevel=0.08), 'interior', k)
        add(L.box('table', (0.6, -1.3, z0 + 0.34), (1.0, 0.6, 0.06), M['wood'], g), 'interior', k)
        add(L.box('cove', (-0.6, 1.3, z0 + h - 0.04), (2.6, 0.08, 0.04), M['lamp'], g), 'interior', k)


def corner_glass(M, add, levels):
    """Post-free panoramic corner: only exists once the column is gone."""
    for k in range(N):
        z0, h = k * H, H - 0.2
        g = levels[k]

        def part(name, at, size, mat, bevel=0.005):
            return add(L.box(name, at, size, M[mat], g, bevel=bevel), 'corner_glass', k)

        part('pano_f', (2.82, -3.62, z0 + h / 2), (2.55, 0.03, h), 'glass', 0)
        part('pano_r', (4.02, -2.6, z0 + h / 2), (0.03, 2.05, h), 'glass', 0)
        part('pano_joint', (4.02, -3.62, z0 + h / 2), (0.035, 0.035, h), 'frame')
        for u in (1.56, 2.82):
            part('pano_mull_f', (u, -3.64, z0 + h / 2), (0.045, 0.07, h), 'frame')
        for v in (-1.58, -2.6):
            part('pano_mull_r', (4.04, v, z0 + h / 2), (0.07, 0.045, h), 'frame')
        for z in (z0 + 0.03, z0 + h - 0.03):
            part('pano_sill_f', (2.82, -3.64, z), (2.6, 0.07, 0.05), 'frame')
            part('pano_sill_r', (4.04, -2.6, z), (0.07, 2.1, 0.05), 'frame')


def roof(M, add, g):
    z = N * H

    def part(name, at, size, mat, tag='roof', bevel=0.012):
        return add(L.box(name, at, size, M[mat], g, bevel=bevel), tag, N - 1)

    for s in (-1, 1):
        part('parapet_y', (0, s * (HY - 0.09), z + 0.22), (2 * HX, 0.18, 0.44), 'slab')
        part('parapet_x', (s * (HX - 0.09), 0, z + 0.22), (0.18, 2 * HY - 0.36, 0.44), 'slab')
        part('roofrail_y', (0, s * (HY - 0.09), z + 0.68), (2 * HX, 0.02, 0.46), 'rail', bevel=0)
        part('roofrail_x', (s * (HX - 0.09), 0, z + 0.68), (0.02, 2 * HY - 0.2, 0.46), 'rail', bevel=0)
        part('roofcap_y', (0, s * (HY - 0.09), z + 0.92), (2 * HX, 0.045, 0.035), 'frame')
        part('roofcap_x', (s * (HX - 0.09), 0, z + 0.92), (0.045, 2 * HY - 0.2, 0.035), 'frame')
    part('penthouse', (-1.45, 1.35, z + 0.72), (3.0, 2.6, 1.44), 'slab')
    part('penthouse_cap', (-1.45, 1.35, z + 1.48), (3.16, 2.76, 0.1), 'slab')
    part('penthouse_door', (-2.3, 0.03, z + 0.57), (0.55, 0.05, 1.14), 'frame')
    part('penthouse_window', (-0.65, 0.03, z + 0.62), (1.1, 0.04, 1.0), 'glass', bevel=0)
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


# ------------------------------------------------------------------ beat rigs
def load_rig(M, add):
    z = 2 * H + 0.55
    flows = [L.flat_arrow('flow_slab_0', (3.55, YS[0], z), (0.25, YS[0], z), 0.3, 0.09, M['amber']),
             L.flat_arrow('flow_slab_1', (XS[2], -3.15, z), (XS[2], -0.25, z), 0.3, 0.09, M['amber'])]
    downs = [[(0.0, -4.55, 2 * H + 0.35), (0.0, -4.55, 0.16)], [(4.95, 0.0, 2 * H + 0.35), (4.95, 0.0, 0.16)]]
    for i, p in enumerate(downs):
        flows += L.arrow(f'flow_down_{i}', p, 0.09, M['teal'])
    sag = L.arrow('deflection', [(4.75, -4.35, 2 * H + 0.75), (4.75, -4.35, 2 * H - 1.35)], 0.095, M['red'])
    rings = []
    for i, (centre, axis) in enumerate((((2.35, -4.42, 2 * H - 0.5), 'x'), ((4.82, -2.0, 2 * H - 0.5), 'y'))):
        pts = []
        for n in range(21):
            a = math.radians(-120 + n * 13.5)
            c, s = 0.46 * math.cos(a), 0.46 * math.sin(a)
            pts.append((centre[0], centre[1] + c, centre[2] + s) if axis == 'x'
                       else (centre[0] + c, centre[1], centre[2] + s))
        rings += L.arrow(f'twist_{i}', pts, 0.05, M['red'])
    for o in flows + list(sag) + rings:
        add(o, 'load_rig')
    return {'flows': flows, 'sag': sag, 'rings': rings}


def pin(M, add, name, at, mat, top, foot):
    x, y = at
    head_z = top + 0.3
    out = [L.cylinder(f'{name}_stem', (x, y, foot), (x, y, head_z - 0.7), 0.035, M[mat])]
    out.append(L.cylinder(f'{name}_tip', (x, y, head_z - 0.8), (x, y, head_z - 0.08), 0.015, M[mat], radius_end=0.34))
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=20, radius=0.4, location=(x, y, head_z + 0.08))
    ball = bpy.context.object
    ball.name = f'{name}_ball'
    ball.data.materials.append(M[mat])
    for f in ball.data.polygons:
        f.use_smooth = True
    out.append(ball)
    for o in out:
        add(o, 'torsion_rig')
    return out


def torsion_rig(M, add):
    top = N * H + 3.0
    pins = pin(M, add, 'CR', CORE, 'pin_cr', top, N * H + 1.56) + \
        pin(M, add, 'CM', (-0.15, -0.75), 'pin_cm', top - 0.25, N * H + 0.04)
    radius, z = 5.3, N * H + 1.75
    arc = L.ribbon_arc('torsion_arc', (CORE[0], CORE[1], z), radius, -96, 4, 0.55, 0.14, M['red'])
    link = L.tube('eccentricity', [(CORE[0], CORE[1], top + 0.38), (0.05, -0.3, top + 0.13)], 0.035, M['sealant'])
    for o in list(arc) + [link]:
        add(o, 'torsion_rig')
    return {'arc': arc, 'pins': pins, 'link': link}


def rebar_rig(M, add):
    """Cages inside the two cantilever beams (with back span) and the diagonal corner beam."""
    zc = 2 * H - 0.47
    out = {'bars': [], 'stirrups': [], 'anchors': []}

    def cage(a, b, name):
        a, b = Vector(a), Vector(b)
        along = (b - a).normalized()
        side = Vector((-along.y, along.x, 0))
        length = (b - a).length

        def at(s, u, v):
            return tuple(a + along * s + side * u + Vector((0, 0, v)))

        for u in (-0.12, -0.04, 0.04, 0.12):
            out['bars'].append(L.tube(f'{name}_top', [at(0, u, 0.19), at(length - 0.12, u, 0.19),
                                                      at(length - 0.04, u, 0.13), at(length - 0.04, u, -0.02)],
                                      0.036, M['rebar']))
        for u in (-0.12, 0.0, 0.12):
            out['bars'].append(L.tube(f'{name}_bottom', [at(0, u, -0.19), at(length - 0.06, u, -0.19)],
                                      0.032, M['rebar']))
        n = int(length / 0.26)
        for i in range(n):
            s = 0.1 + (length - 0.25) * i / max(1, n - 1)
            loop = L.rounded_rect(0, 0, 0.33, 0.47, 0.06, lambda u, v: at(s, u, v))
            out['stirrups'].append((L.tube(f'{name}_stirrup', loop, 0.022, M['stirrup'], closed=True), i / n))

    cage((-1.5, YS[0], zc), (4.05, YS[0], zc), 'front')
    cage((XS[2], 1.4, zc), (XS[2], -3.65, zc), 'right')
    cage((-0.6, 0.55, zc), (3.82, -3.42, zc), 'diagonal')
    # bent-up diagonal anchorage bars crossing each support into the back span
    for u in (-0.07, 0.07):
        out['anchors'].append(L.tube('anchor_front', [(3.7, YS[0] + u, zc + 0.33), (0.9, YS[0] + u, zc + 0.33),
                                                      (-0.5, YS[0] + u, zc - 0.15), (-1.45, YS[0] + u, zc - 0.15)],
                                     0.055, M['anchor']))
        out['anchors'].append(L.tube('anchor_right', [(XS[2] + u, -3.3, zc + 0.33), (XS[2] + u, -1.4, zc + 0.33),
                                                      (XS[2] + u, -0.2, zc - 0.15), (XS[2] + u, 1.35, zc - 0.15)],
                                     0.055, M['anchor']))
    a, b = Vector((-0.6, 0.55, zc)), Vector((3.82, -3.42, zc))
    diagonal = L.box('diagonal_beam', (a + b) / 2, ((b - a).length, 0.42, 0.54), M['conc'])
    diagonal.rotation_euler = (0, 0, math.atan2(b.y - a.y, b.x - a.x))
    add(diagonal, 'diag_beam', 1)
    for o in out['bars'] + out['anchors'] + [s for s, _ in out['stirrups']]:
        add(o, 'rebar_rig', 1)
    return out


def jacket_rig(M, add, parts):
    out = []
    half = CW / 2
    for column in ((XS[1], YS[0]), (XS[2], YS[1])):
        x, y = column
        out.append((add(L.instance('jacket_base', parts['base_plate'], (x, y, 0.004)), 'jacket_rig'), 0.0, None))
        for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            add_bolt = L.instance('anchor_bolt', parts['hex_bolt'], (x + dx * 0.33, y + dy * 0.33, 0.05))
            out.append((add(add_bolt, 'jacket_rig'), 0.1, None))
        for k in range(2):
            z0, h = k * H, H - 0.2 - (0.54 - 0.2 if k else 0.0)
            for i, (dx, dy) in enumerate(((-1, -1), (1, -1), (1, 1), (-1, 1))):
                origin = (x + dx * (half + 0.022), y + dy * (half + 0.022), z0 + 0.05)
                angle = L.instance('jacket_angle', parts['l_angle'], origin, rot=(0, 0, i * math.pi / 2),
                                   scale=(1, 1, h - 0.06))
                out.append((add(angle, 'jacket_rig'), 0.3 + 0.5 * k, (dx * 0.55, dy * 0.55, 0)))
            for n in range(4):
                z = z0 + 0.22 + n * (h - 0.34) / 3
                for face in range(4):
                    a = face * math.pi / 2
                    normal = Vector((math.sin(a), -math.cos(a), 0))
                    tangent = Vector((math.cos(a), math.sin(a), 0))
                    centre = Vector((x, y, z)) + normal * (half + 0.036)
                    strap = L.instance('batten', parts['batten_strap'], centre, rot=(0, 0, a), scale=(0.94, 1, 1))
                    when = 1.2 + 0.5 * k + n * 0.22
                    out.append((add(strap, 'jacket_rig'), when, tuple(normal * 0.4)))
                    for s in (-0.19, 0.19):
                        p = centre + tangent * s + normal * 0.012
                        axis = normal.to_track_quat('Z', 'Y').to_euler()
                        bolt = L.instance('hex_bolt', parts['hex_bolt'], p, rot=axis)
                        out.append((add(bolt, 'jacket_rig'), when + 0.6, tuple(normal * 0.3)))
    return out


def brace_rig(M, add, levels, parts):
    """Balancing X-bracing on the left bay of the front street, one X per storey."""
    out = []
    x0, x1, y = -4.05, -2.34, -4.0
    for k in range(N):
        z0, z1 = k * H + 0.04, (k + 1) * H - 0.16
        g = levels[k]
        for a, b, off in (((x0, z0), (x1, z1), 0.0), ((x1, z0), (x0, z1), -0.11)):
            bar = L.cylinder(f'brace_{k}', (a[0], y + off, a[1]), (b[0], y + off, b[1]), 0.075, M['brace'], g, sides=8)
            out.append((add(bar, 'brace_rig', k), 0.3 + k * 0.45))
        for x, sx in ((x0, 1), (x1, -1)):
            for z, sz in ((z0, 1), (z1, -1)):
                plate = L.instance('gusset', parts['gusset'], (x - sx * 0.04, y + 0.09, z), g,
                                   scale=(sx * 0.72, 1, sz * 0.72))
                out.append((add(plate, 'brace_rig', k), 0.2 + k * 0.45))
                bolt = L.instance('brace_bolt', parts['hex_bolt'], (x + sx * 0.05, y - 0.19, z + sz * 0.08), g,
                                  rot=(math.pi / 2, 0, 0))
                out.append((add(bolt, 'brace_rig', k), 0.4 + k * 0.45))
        for x in (x0, x1):
            post = L.box('brace_post', (x, y + 0.04, (z0 + z1) / 2), (0.13, 0.13, H - 0.04), M['brace'], g)
            out.append((add(post, 'brace_rig', k), 0.1 + k * 0.45))
    return out


def macro_rig(M, add, parts):
    """Vertical A/B: rigid head (cracks under slab creep) above a sliding deflection head."""
    X = MACRO_X
    result = {'slabs': [], 'glass_fx': [], 'cracks': [], 'sliding': [], 'arrows': []}

    def put(obj, group=None):
        add(obj, 'macro_rig')
        if group:
            result[group].append(obj)
        return obj

    plinth = L.box('macro_plinth', (X, 0, 0.07), (3.5, 1.2, 0.14), M['plinth'], bevel=0.02)
    put(plinth)
    for unit, base in (('slide', 0.14), ('rigid', 2.62)):
        slab_z = base + 1.92                       # underside of the concrete slab
        moving = L.empty(f'{unit}_slab_group', (X, 0, 0))
        result['slabs'].append(moving)

        def mbox(name, at, size, mat, parent=moving, bevel=0.012):
            return put(L.box(name, at, size, M[mat], parent, bevel=bevel))

        mbox(f'{unit}_slab', (X, 0.08, slab_z + 0.2), (3.25, 0.85, 0.4), 'slab')
        fixed = None
        mbox(f'{unit}_sill', (X, 0, base + 0.06), (2.5, 0.26, 0.12), 'frame', fixed)
        for s in (-1, 1):
            top = slab_z - (0.42 if unit == 'slide' else 0.18)
            mbox(f'{unit}_jamb', (X + s * 1.2, 0, (base + top) / 2), (0.11, 0.2, top - base), 'frame', fixed)
        if unit == 'rigid':
            bracket = L.instance('rigid_bracket', parts['head_bracket'], (X, -0.13, slab_z - 0.12), moving)
            put(bracket)
            mbox('rigid_head', (X, 0.0, slab_z - 0.13), (2.5, 0.22, 0.26), 'frame')
            for dx in (-0.9, -0.3, 0.3, 0.9):
                put(L.instance('rigid_bolt', parts['hex_bolt'], (X + dx, -0.15, slab_z - 0.1), moving,
                               rot=(math.pi / 2, 0, 0)))
            pane_top = slab_z - 0.25
        else:
            put(L.instance('slip_track', parts['slip_track'], (X, 0, slab_z), moving))
            for dx in (-0.95, 0.0, 0.95):
                put(L.instance('slide_bolt', parts['hex_bolt'], (X + dx, -0.132, slab_z - 0.07), moving,
                               rot=(math.pi / 2, 0, 0)))
            pane_top = slab_z - 0.25
            strip = mbox('slide_strip', (X, 0, pane_top + 0.045), (2.28, 0.17, 0.085), 'gasket', fixed, 0.004)
            result['sliding'].append(strip)
            mbox('slide_cap', (X, 0, pane_top - 0.03), (2.28, 0.07, 0.06), 'frame', fixed, 0.004)
        pane_bottom = base + 0.12
        pane = mbox(f'{unit}_pane', (X, 0, (pane_top + pane_bottom) / 2), (2.3, 0.035, pane_top - pane_bottom),
                    'clear_glass', fixed, 0)
        result['glass_fx'].append(pane)
        if unit == 'rigid':
            for c in L.cracks('fracture', (-0.1, pane_top - 0.1), lambda u, v: (X + u, -0.035, v), M['crack'],
                              bounds=(-1.12, 1.12, pane_bottom + 0.04, pane_top - 0.03), reach=1.35):
                put(c, 'cracks')
        ax = X + 1.5
        for part in L.arrow(f'{unit}_creep', [(ax, -0.2, slab_z - 0.02), (ax, -0.2, slab_z - 0.62)], 0.045, M['red']):
            put(part, 'arrows')
    return result


# ------------------------------------------------------------------ visibility per beat
HIDDEN, SOLID = None, 0.0


def state(beat, tag, storey):
    """Return ghost amount (0 solid .. 1 x-ray) or None when hidden."""
    macro = tag == 'macro_rig'
    if beat == 'macro':
        return SOLID if macro else HIDDEN
    if macro:
        return HIDDEN
    if tag == 'diag_beam':
        return 0.84 if beat == 'rebar' else HIDDEN
    if tag.endswith('_rig'):
        owner = {'load_rig': ('load',), 'torsion_rig': ('torsion',), 'rebar_rig': ('rebar',),
                 'jacket_rig': ('jacket', 'brace', 'final'), 'brace_rig': ('brace', 'final')}[tag]
        return SOLID if beat in owner else HIDDEN
    if tag == 'base':
        return SOLID
    if tag == 'corner_col':
        return SOLID if beat == 'intro' else HIDDEN
    building_skin = tag in ('facade', 'corner_glass', 'interior', 'roof')
    if beat in ('intro', 'torsion', 'final'):
        return SOLID
    if beat == 'cantilever':
        if building_skin:
            return HIDDEN
        return {'corner_beam': SOLID, 'slab': 0.9, 'corner_slab': 0.9, 'beam': 0.75}.get(tag, 0.6)
    if beat == 'load':
        if storey >= 2 or building_skin:
            return HIDDEN
        return SOLID
    if beat in ('rebar', 'jacket'):
        local = {'corner_beam': 0.83 if beat == 'rebar' else 0.0, 'edge_col': 0.55 if beat == 'rebar' else 0.0,
                 'inner_col': 0.7 if beat == 'rebar' else 0.25, 'corner_slab': HIDDEN if beat == 'rebar' else 0.72}
        if storey >= 2 or (beat == 'rebar' and storey != 1 and tag != 'edge_col' and tag != 'inner_col'):
            return HIDDEN
        return local.get(tag, HIDDEN)
    if tag == 'inner_col':
        tag = 'col'
    if tag == 'corner_slab':
        tag = 'slab'
    # brace: cut the skin around the two strengthened columns, x-ray the upper floors
    if storey < 2:
        if building_skin:
            return HIDDEN
        return 0.6 if tag == 'slab' else SOLID
    if beat == 'brace':
        return 0.35 if building_skin else SOLID
    return 0.9


def visibility(reg):
    for obj, tag, storey in reg:
        previous = 'unset'
        for name, t0, _ in BEATS:
            ghost = state(name, tag, storey)
            if ghost != previous:
                L.show(obj, t0, ghost is not None)
            L.hold(obj, 'ghost', t0, T[name][1], ghost or 0.0)
            previous = ghost


def tagged(reg, tag):
    return [o for o, t, _ in reg if t == tag]


# ------------------------------------------------------------------ animation
def animate_corner(reg):
    """Beat 1: unmistakable blink, then the column stack is extracted; panoramic glass arrives."""
    cols = sorted(tagged(reg, 'corner_col'), key=lambda o: o.location.z)
    for o in cols:
        z = o.location.z
        t = 0.0
        while t < 3.0:                             # 2 Hz blink
            L.prop(o, 'blink', t, 1.0)
            L.prop(o, 'blink', t + 0.25, 0.08)
            t += 0.5
        L.prop(o, 'blink', 3.1, 1.0)
        level = int(z // H)
        start = 3.1 + level * 0.2
        out = (CORNER[0] + 1.0, CORNER[1] - 1.0, z)
        L.key(o, 'location', start, (CORNER[0], CORNER[1], z))
        L.key(o, 'scale', start, (1, 1, 1))
        L.key(o, 'location', start + 0.8, out)
        L.key(o, 'scale', start + 0.8, (0.85, 0.85, 0.92))
        L.key(o, 'scale', start + 1.3, (0.01, 0.01, 0.01))
        L.prop(o, 'ghost', start + 0.6, 0.0)
        L.prop(o, 'ghost', start + 1.3, 1.0)
        L.show(o, start + 1.32, False)
    for o in tagged(reg, 'corner_glass'):
        L.show(o, 0.0, False)
        L.show(o, 5.4, True)
        L.prop(o, 'ghost', 5.4, 1.0)
        L.prop(o, 'ghost', 6.8, 0.0)
    # "it can twist the whole frame and shatter the glazing": red pulse on the new corner
    for o in tagged(reg, 'corner_glass'):
        if o.name.startswith('pano_') and not o.name.startswith(('pano_f', 'pano_r')):
            for i in range(8):
                L.prop(o, 'blink', 7.6 + i * 0.55, 1.0 if i % 2 == 0 else 0.0)
            L.prop(o, 'blink', 12.3, 0.0)


def animate_sag(plates):
    """Exaggerated corner creep/deflection, one value per beat."""
    keys = [(0, 0), (4.0, 0), (6.5, 0.05), (12.3 - 0.05, 0.05), (12.3, 0.15), (16.2, 0.15),
            (16.3, 0.0), (19.4, 0.05), (23.0, 1.0), (28.0 - 0.05, 1.0), (28.0, 0.15), (45.2, 0.15),
            (45.3, 0.0), (56.9, 0.0), (84.6, 0.0)]
    for plate in plates:
        block = plate.data.shape_keys.key_blocks['sag']
        for t, v in keys:
            block.value = v
            block.keyframe_insert('value', frame=L.frame(t))


def pulse(objs, t0, t1, period=0.9, low=0.05, high=0.6):
    for o in objs:
        L.prop(o, 'blink', t0 - 1 / L.FPS, 0.0)
        t, i = t0, 0
        while t < t1 - 0.05:
            L.prop(o, 'blink', t, high if i % 2 else low)
            t += period / 2
            i += 1
        L.prop(o, 'blink', t1 - 1 / L.FPS, low)
        L.prop(o, 'blink', t1, 0.0)


def animate_cantilever(reg):
    beams = [o for o, t, s in reg if t == 'corner_beam']
    pulse(beams, *T['cantilever'], period=1.0, low=0.7, high=1.0)


def animate_load(load, reg):
    t0, t1 = T['load']
    for i, o in enumerate(load['flows']):
        late = o.name.startswith('flow_down')
        start = t0 + (8.6 if late else 6.2)        # "this corner load suddenly goes to the two columns"
        if o.name.startswith('flow_slab'):
            L.show(o, t0, False)
            L.show(o, start, True)
            L.key(o, 'scale', start, (0.02, 1, 1))
            L.key(o, 'scale', start + 1.2, (1, 1, 1))
        elif o.type == 'CURVE':
            L.grow(o, start, start + 1.4)
            L.show(o, t0, False)
            L.show(o, start, True)
        else:
            L.show(o, t0, False)
            L.show(o, start + 1.35, True)
    for o in load['sag']:
        L.show(o, t0, False)
        L.show(o, t0 + 3.2 if o.type == 'CURVE' else t0 + 4.4, True)
        if o.type == 'CURVE':
            L.grow(o, t0 + 3.2, t0 + 4.4)
    for o in load['rings']:                        # "severe torsion in the edge beams"
        L.show(o, t0, False)
        L.show(o, t0 + 5.7 if o.type == 'CURVE' else t0 + 6.9, True)
        if o.type == 'CURVE':
            L.grow(o, t0 + 5.7, t0 + 6.9)
    pulse([o for o, tag, s in reg if tag == 'edge_col' and s < 2], t0 + 8.8, t1, 0.8, 0.02, 0.45)


def animate_torsion(levels, rig, reg):
    """Elastic twist about the stiff core: amplitude grows with height and with the quake."""
    t0, t1 = T['torsion']
    for k, g in enumerate(levels):
        r = (k + 1) / N
        L.key(g, 'rotation_euler', 0.0, (0, 0, 0))
        L.key(g, 'rotation_euler', t0 - 1 / L.FPS, (0, 0, 0))
        t = t0
        while t < t1:
            amp = math.radians(5.2) * r * L.smooth(t0 + 0.2, t0 + 2.0, t)
            bias = math.radians(3.0) * r * L.smooth(t0 + 8.4, t0 + 11.0, t)
            L.key(g, 'rotation_euler', t, (0, 0, bias + amp * math.sin((t - t0) * 4.6)))
            t += 2 / L.FPS
        L.key(g, 'rotation_euler', t1, (0, 0, 0))
    for o in rig['arc']:
        start = t0 + 8.5
        L.show(o, t0, False)
        L.show(o, start + 1.6 if o.name.endswith('_head') else start, True)
        if not o.name.endswith('_head'):
            L.grow_faces(o, start, start + 1.7)
    for o in rig['pins'] + [rig['link']]:          # "stiffness centre drifts from mass centre"
        L.show(o, t0, False)
        L.show(o, t0 + 3.0, True)
    corner = [o for o, tag, s in reg if tag == 'corner_beam'] + \
             [o for o, tag, s in reg if tag == 'corner_glass' and o.name.startswith(('pano_sill', 'pano_joint'))]
    pulse(corner, t0 + 12.0, t1, 0.7, 0.05, 0.8)


def animate_rebar(cage):
    t0, _ = T['rebar']
    for o in cage['bars']:
        L.grow(o, t0 + 0.3, t0 + 2.8)
    for o, u in cage['stirrups']:
        L.show(o, t0, False)
        L.show(o, t0 + 2.2 + 2.2 * u, True)
    for o in cage['anchors']:
        start = t0 + 5.6
        L.show(o, t0, False)
        L.show(o, start, True)
        L.grow(o, start, start + 1.8)
    pulse(cage['anchors'], t0 + 7.4, T['rebar'][1], 1.0, 0.0, 0.0)


def animate_jackets(items, reg):
    t0, t1 = T['jacket']
    for obj, delay, offset in items:
        start = t0 + 0.2 + delay
        L.show(obj, t0, False)
        L.show(obj, start, True)
        if offset:
            end = Vector(obj.location)
            L.key(obj, 'location', start, end + Vector(offset))
            L.key(obj, 'location', start + 0.7, end)
        for later in ('brace', 'final'):
            L.show(obj, T[later][0], True)
        L.show(obj, T['macro'][0], False)
    # "control tension in the back column"
    back = [o for o, tag, s in reg if tag == 'inner_col' and s < 2]
    pulse(back, t0 + 0.2, t0 + 2.4, 0.6, 0.02, 0.5)


def animate_braces(items, reg):
    t0, t1 = T['brace']
    for obj, delay in items:
        L.show(obj, t0, False)
        L.show(obj, t0 + delay, True)
        L.show(obj, T['macro'][0], False)
        L.show(obj, T['final'][0], True)
    pulse([o for o, tag, s in reg if tag == 'core'], t0 + 1.0, t1, 0.9, 0.0, 0.18)


def animate_macro(rig):
    """Creep 69.6-75.7 s, glass fails at 79.3 s ("the glass shatters"), slip joint explained from 81.3 s."""
    for slab in rig['slabs']:
        x = slab.location.x
        for t, drop in ((66.6, 0.0), (69.8, 0.0), (75.7, -0.07), (79.0, -0.11), (84.6, -0.11)):
            L.key(slab, 'location', t, (x, 0, drop))
    for o in rig['cracks']:
        L.show(o, T['macro'][0], False)
        start = 78.6 if o.name.startswith('fracture_ray') else 79.0 if o.name.startswith('fracture_web') else 79.3
        L.show(o, start, True)
        L.grow(o, start, start + 0.7)
        L.show(o, T['final'][0], False)
    for o in rig['arrows']:
        L.show(o, T['macro'][0], False)
        L.show(o, 70.0, True)
        L.show(o, T['final'][0], False)
    pulse(rig['sliding'], 81.3, T['macro'][1], 0.8, 0.0, 0.5)


# ------------------------------------------------------------------ cameras
def cameras():
    cam = L.camera()
    c = L.corners
    whole = c((-5.15, -4.75, -0.45), (5.15, 4.75, 0.0)) + c((-HX - 0.3, -HY - 0.6, N * H + 0.95),
                                                           (HX + 0.3, HY, N * H + 0.95)) + \
        c((-3.05, 0.0, N * H + 1.55), (0.1, 2.7, N * H + 1.55))
    low = c((-5.15, -4.75, -0.45), (5.15, 4.75, 0.0)) + c((-HX, -HY - 0.3, 2 * H + 0.9), (HX + 0.9, HY, 2 * H + 0.9))
    L.shot(cam, whole, *T['intro'], az=(47, 36), el=(20, 17), push=1.06)
    L.shot(cam, whole, *T['cantilever'], az=(36, 41), el=(26, 28))
    L.shot(cam, low, *T['load'], az=(38, 46), el=(36, 33), push=1.03)
    L.shot(cam, whole + [(CORE[0], CORE[1], N * H + 3.3), (0.05, -0.3, N * H + 3.1), (CORE[0], -3.2, N * H + 1.85),
                         (2.9, CORE[1], N * H + 1.85), (1.4, -1.8, N * H + 1.85)],
           *T['torsion'], az=(27, 36), el=(26, 30))
    # close on the corner: both cantilevers, the diagonal and the start of their back spans
    rebar_box = c((-1.6, -3.75, 2 * H - 0.8), (4.15, -3.25, 2 * H - 0.2)) + \
        c((3.65, -3.75, 2 * H - 0.8), (4.15, 1.5, 2 * H - 0.2)) + c((-0.3, -0.3, H), (0.3, 0.3, 2 * H - 0.2))
    L.shot(cam, rebar_box, *T['rebar'], az=(40, 48), el=(46, 42), push=1.12)
    two = c((-0.45, -4.0, -0.1), (0.45, -3.1, 2 * H)) + c((3.5, -0.45, -0.1), (4.4, 0.45, 2 * H)) + \
        c((-0.3, -0.3, 0), (0.3, 0.3, 2 * H)) + c((3.9, -3.9, 2 * H - 0.8), (4.25, -3.65, 2 * H))
    L.shot(cam, two, *T['jacket'], az=(38, 46), el=(19, 17), push=1.07)
    L.shot(cam, whole + c((-4.2, -4.2, 0), (-2.1, -4.0, N * H)), *T['brace'], az=(24, 34), el=(16, 18))
    macro = c((MACRO_X - 1.72, -0.3, 0.0), (MACRO_X + 1.72, 0.45, 2.62 + 2.32))
    L.shot(cam, macro, *T['macro'], az=(16, 10), el=(15, 15))
    L.shot(cam, whole, *T['final'], az=(22, 50), el=(18, 21))
