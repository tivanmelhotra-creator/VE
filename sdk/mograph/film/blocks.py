"""Engine-neutral Block registry for VE compiled films (version 1).

Every block declares:
  - typed, bounded parameters with defaults and units
  - pure anchors(params) -> {name: (x, y, z)} in Z-up metres (local to block `at`)
  - pure bounds(params)  -> ((x0, y0, z0), (x1, y1, z1)) in Z-up metres (local to block `at`)
  - tags: sub-part suffixes cues may address as "<block_id>.<tag>"
  - channels: subset of CHANNELS animatable on this block

No bpy or Three.js imports: used by schema, compiler, camera, doctor, parity tests, and SKILLS/02-blocks.md.
"""
from dataclasses import dataclass
from typing import Any, Callable
import math

Vec3 = tuple[float, float, float]
Box = tuple[Vec3, Vec3]

CHANNELS = ('visible', 'ghost', 'blink', 'loc', 'rot_x', 'rot_y', 'rot_z', 'scale', 'grow', 'sag')


@dataclass(frozen=True)
class Param:
    type: str                  # 'int', 'float', 'bool', 'str', 'vec2', 'vec3', 'list'
    default: Any
    min: float | None = None
    max: float | None = None
    unit: str = ''
    help: str = ''
    choices: tuple[str, ...] = ()


@dataclass(frozen=True)
class Block:
    name: str
    params: dict[str, Param]
    anchors: Callable[[dict], dict[str, Vec3]]
    bounds: Callable[[dict], Box]
    tags: tuple[str, ...]
    channels: tuple[str, ...]
    summary: str = ''


def _vadd(a: Vec3, b: Vec3) -> Vec3:
    return (round(a[0] + b[0], 5), round(a[1] + b[1], 5), round(a[2] + b[2], 5))


def _corner_signs(code: str) -> tuple[int, int]:
    sx = 1 if '+x' in code else -1
    sy = 1 if '+y' in code else -1
    return sx, sy


def rc_height(p: dict) -> float:
    """Roof level of an rc_building (ground floor may be taller than the others)."""
    return (p.get('ground_h') or p['storey_h']) + (p['storeys'] - 1) * p['storey_h']


def _bad_bands(value: str, storeys: int) -> bool:
    try:
        groups = [int(v) for v in value.split(',')] if value.strip() else []
    except ValueError:
        return True
    return bool(groups) and (min(groups) < 1 or sum(groups) != storeys)


# ------------------------------------------------------------------ 14 v1 blocks
def _rc_building_anchors(p: dict) -> dict[str, Vec3]:
    gx = p['grid_x']
    gy = p['grid_y']
    h = rc_height(p)
    sx, sy = _corner_signs(p['free_corner'])
    fc_x = max(gx) if sx > 0 else min(gx)
    fc_y = max(gy) if sy > 0 else min(gy)
    cx = (min(gx) + max(gx)) / 2
    cy = (min(gy) + max(gy)) / 2
    # Centre of rigidity shifts opposite the removed corner column
    cr_x = cx - sx * (max(gx) - min(gx)) * 0.24
    cr_y = cy - sy * (max(gy) - min(gy)) * 0.24
    return {
        'free_corner': (fc_x, fc_y, h * 0.5),
        'cr': (cr_x, cr_y, h + 0.35),
        'cm': (cx, cy, h + 0.35),
        'roof': (cx, cy, h),
        'roof_edge_e': (max(gx) + 0.35, cy, h),
        'roof_edge_w': (min(gx) - 0.35, cy, h),
        'roof_edge_n': (cx, max(gy) + 0.35, h),
        'roof_edge_s': (cx, min(gy) - 0.35, h),
    }


def _rc_building_bounds(p: dict) -> Box:
    gx, gy = p['grid_x'], p['grid_y']
    h = rc_height(p) + ((max(gy) - min(gy)) * float(p.get('roof_pitch', 0.36)) + 0.4 if p.get('pitched_roof') else (1.2 if p['roof'] else 0.25))
    pad = 0.35
    return ((min(gx) - pad, min(gy) - pad, 0.0), (max(gx) + pad, max(gy) + pad, h))


def _wall_opening_anchors(p: dict) -> dict[str, Vec3]:
    w, h = p['size']
    ox, oz, ow, oh = p['opening']
    return {'center': (0.0, 0.0, h / 2), 'opening': (ox, 0.0, oz + oh / 2)}


def _wall_opening_bounds(p: dict) -> Box:
    w, h = p['size']
    t = p['thickness']
    return ((-w / 2, -t / 2, 0.0), (w / 2, t / 2, h))


def _penthouse_anchors(p: dict) -> dict[str, Vec3]:
    w, d, h = p['size']
    return {'center': (0.0, 0.0, h / 2), 'window': (0.0, -d / 2, h * 0.55)}


def _penthouse_bounds(p: dict) -> Box:
    w, d, h = p['size']
    return ((-w / 2, -d / 2, 0.0), (w / 2, d / 2, h))


def _rebar_cage_anchors(p: dict) -> dict[str, Vec3]:
    a, b = p['a'], p['b']
    mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, (a[2] + b[2]) / 2)
    return {'start': tuple(a), 'mid': mid, 'end': tuple(b)}


def _rebar_cage_bounds(p: dict) -> Box:
    a, b = p['a'], p['b']
    sw, sh = p['section']
    pad_xy, pad_z = sw / 2 + 0.05, sh / 2 + 0.05
    return (
        (min(a[0], b[0]) - pad_xy, min(a[1], b[1]) - pad_xy, min(a[2], b[2]) - pad_z),
        (max(a[0], b[0]) + pad_xy, max(a[1], b[1]) + pad_xy, max(a[2], b[2]) + pad_z),
    )


def _anchor_bars_anchors(p: dict) -> dict[str, Vec3]:
    pts = p['path']
    mid = pts[len(pts) // 2]
    return {'start': tuple(pts[0]), 'mid': tuple(mid), 'end': tuple(pts[-1])}


def _anchor_bars_bounds(p: dict) -> Box:
    pts = p['path']
    r = p['radius'] + 0.08
    xs, ys, zs = [q[0] for q in pts], [q[1] for q in pts], [q[2] for q in pts]
    return ((min(xs) - r, min(ys) - r, min(zs) - r), (max(xs) + r, max(ys) + r, max(zs) + r))


def _steel_jacket_anchors(p: dict) -> dict[str, Vec3]:
    c = p['column']
    h = p['height']
    return {'base': (c[0], c[1], c[2]), 'mid': (c[0], c[1], c[2] + h / 2), 'top': (c[0], c[1], c[2] + h)}


def _steel_jacket_bounds(p: dict) -> Box:
    c = p['column']
    h = p['height']
    r = 0.32
    return ((c[0] - r, c[1] - r, c[2]), (c[0] + r, c[1] + r, c[2] + h))


def _x_brace_anchors(p: dict) -> dict[str, Vec3]:
    a, b = p['bay']
    z0 = p['z0']
    z1 = z0 + p['storeys'] * p['storey_h']
    mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
    return {'base': (mx, my, z0), 'mid': (mx, my, (z0 + z1) / 2), 'top': (mx, my, z1)}


def _x_brace_bounds(p: dict) -> Box:
    a, b = p['bay']
    z0 = p['z0']
    z1 = z0 + p['storeys'] * p['storey_h']
    pad = 0.18
    return (
        (min(a[0], b[0]) - pad, min(a[1], b[1]) - pad, z0),
        (max(a[0], b[0]) + pad, max(a[1], b[1]) + pad, z1),
    )


def _glazing_head_anchors(p: dict) -> dict[str, Vec3]:
    w = p['width']
    return {'head': (0.0, 0.0, 1.35), 'pane': (0.0, 0.0, 0.65), 'center': (0.0, 0.0, 0.85)}


def _glazing_head_bounds(p: dict) -> Box:
    w = p['width']
    return ((-w / 2 - 0.15, -0.35, 0.0), (w / 2 + 0.15, 0.35, 1.65))


def _force_arrow_anchors(p: dict) -> dict[str, Vec3]:
    a, b = tuple(p['a']), tuple(p['b'])
    return {'tail': a, 'tip': b, 'mid': ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, (a[2] + b[2]) / 2)}


def _force_arrow_bounds(p: dict) -> Box:
    a, b = p['a'], p['b']
    pad = 0.18
    return (
        (min(a[0], b[0]) - pad, min(a[1], b[1]) - pad, min(a[2], b[2]) - pad),
        (max(a[0], b[0]) + pad, max(a[1], b[1]) + pad, max(a[2], b[2]) + pad),
    )


def _moment_ring_anchors(p: dict) -> dict[str, Vec3]:
    c = tuple(p['centre'])
    return {'centre': c}


def _moment_ring_bounds(p: dict) -> Box:
    c, r = p['centre'], p['radius'] + 0.08
    return ((c[0] - r, c[1] - r, c[2] - r), (c[0] + r, c[1] + r, c[2] + r))


def _arc_ribbon_anchors(p: dict) -> dict[str, Vec3]:
    c, r = p['centre'], p['radius']
    a1 = math.radians(p['a1'])
    tip = (c[0] + r * math.cos(a1), c[1] + r * math.sin(a1), c[2])
    return {'centre': tuple(c), 'tip': tip}


def _arc_ribbon_bounds(p: dict) -> Box:
    c, r = p['centre'], p['radius'] + 0.12
    return ((c[0] - r, c[1] - r, c[2] - 0.15), (c[0] + r, c[1] + r, c[2] + 0.15))


def _map_pin_anchors(p: dict) -> dict[str, Vec3]:
    x, y, z = p['at']
    return {'head': (x, y, z), 'foot': (x, y, p['foot_z'])}


def _map_pin_bounds(p: dict) -> Box:
    x, y, z = p['at']
    fz = p['foot_z']
    r = 0.22
    return ((x - r, y - r, min(z, fz)), (x + r, y + r, max(z, fz) + r))


def _plinth_anchors(p: dict) -> dict[str, Vec3]:
    return {'top': (0.0, 0.0, 0.0), 'base': (0.0, 0.0, -p['height'])}


def _plinth_bounds(p: dict) -> Box:
    w, d = p['size']
    return ((-w / 2, -d / 2, -p['height']), (w / 2, d / 2, 0.0))


def _ground_anchors(p: dict) -> dict[str, Vec3]:
    return {'center': (0.0, 0.0, p['z'])}


def _ground_bounds(p: dict) -> Box:
    s = p['size']
    return ((-s / 2, -s / 2, p['z'] - 0.05), (s / 2, s / 2, p['z']))



def _foundation_piles_anchors(p: dict) -> dict[str, Vec3]:
    mt = float(p['mat_thick'])
    pd = float(p['pile_depth'])
    return {'top': (0.0, 0.0, 0.0), 'center': (0.0, 0.0, -(mt + pd) / 2), 'tip': (0.0, 0.0, -(mt + pd))}


def _foundation_piles_bounds(p: dict) -> Box:
    w, d = p['size']
    mt, pd = float(p['mat_thick']), float(p['pile_depth'])
    pad = 1.6 if p.get('soil_cutaway', True) else 0.0
    return ((-w / 2 - pad, -d / 2 - pad, -(mt + pd + (1.4 if p.get('soil_cutaway', True) else 0.0))),
            (w / 2 + pad, d / 2 + pad, 0.0))


def tmd_pendulum_len(p: dict) -> float:
    """Pivot-to-mass distance of the pendulum the engines draw (buildTunedMassDamper and its Blender twin)."""
    w, d, h = p['size']
    return h * 0.58 - max(0.24, min(w, d) * 0.045)


def _tmd_anchors(p: dict) -> dict[str, Vec3]:
    _, _, h = p['size']
    return {'center': (0.0, 0.0, h * 0.46), 'pivot': (0.0, 0.0, h - 0.3), 'mass': (0.0, 0.0, h * 0.44)}


def _tmd_bounds(p: dict) -> Box:
    w, d, h = p['size']
    return ((-w / 2, -d / 2, 0.0), (w / 2, d / 2, h))


def _mep_risers_anchors(p: dict) -> dict[str, Vec3]:
    h = float(p['height'])
    return {'base': (0.0, 0.0, 0.0), 'center': (0.0, 0.0, h / 2), 'top': (0.0, 0.0, h), 'cab': (0.0, 0.0, h * 0.35)}


def _mep_risers_bounds(p: dict) -> Box:
    w, h = float(p['width']), float(p['height'])
    return ((-w / 2, -1.6, 0.0), (w / 2, 1.6, h))

REGISTRY: dict[str, Block] = {
    b.name: b for b in (
        Block(
            name='rc_building',
            summary='Multi-storey reinforced-concrete frame with optional facade, roof, and free corner',
            params={
                'storeys': Param('int', 5, 1, 12, 'fl', 'Number of storeys'),
                'storey_h': Param('float', 1.7, 1.2, 4.0, 'm', 'Storey-to-storey height'),
                'ground_h': Param('float', 0.0, 0.0, 6.0, 'm', 'Ground-floor height when it is taller (0 = storey_h)'),
                'bands': Param('str', '', help='Floor groups bottom-up, summing to storeys, e.g. "1,2,2,3": a concrete '
                                    'band only between groups, dark spandrels inside a group'),
                'grid_x': Param('list', [-3.6, 0.0, 3.6], help='Column X grid lines (m)'),
                'grid_y': Param('list', [-3.2, 0.0, 3.2], help='Column Y grid lines (m)'),
                'free_corner': Param('str', '+x-y', choices=('+x-y', '-x-y', '+x+y', '-x+y'),
                                     help='Corner column tagged as corner_col'),
                'facade': Param('bool', True, help='Include exterior facade and glazing'),
                'facade_style': Param('str', 'architectural', choices=('architectural', 'minimal', 'skeleton'),
                                      help='Facade detail level: architectural windows/mullions, minimal corner pane, or bare skeleton'),
                'interior_rooms': Param('str', 'auto', choices=('auto', 'off', 'day', 'warm'),
                                        help='Parallax interior rooms behind windows: auto (follows style.mood), day, warm, or off'),
                'balconies': Param('bool', True, help='Include recessed balconies with glass railings on architectural facades'),
                'balcony_faces': Param('str', 'n,s,e,w',
                                       help='Comma-separated faces that get balconies, e.g. "s" or "s,w"'),
                'face_styles': Param('str', '', help='Per-face facade override, e.g. "e:narrow,n:wall", or one '
                                     'style per bay with "|": "s:balcony|louver|tall". Faces n,s,e,w; styles balcony, '
                                     'window, louver, tall, narrow, small, wall. Bays run -x to +x (n,s) / -y to +y (e,w) and repeat'),
                'frame_material': Param('str', 'dark', choices=('dark', 'wood', 'bronze'),
                                        help='Window mullion/frame material: dark metal, warm wood, or bronze'),
                'piers': Param('bool', False, help='Continuous vertical concrete piers on every column line'),
                'roof': Param('bool', True, help='Include parapet roof'),
            'pitched_roof': Param('bool', False, help='Build a gabled pitched residential roof instead of a flat slab'),
            'roof_pitch': Param('float', 0.36, min=0.15, max=0.85, help='Pitched gable rise-to-span ratio'),
            'roof_color': Param('str', 'terracotta', choices=('terracotta', 'slate', 'concrete'), help='Pitched roof cladding finish'),
                'roof_deck': Param('str', 'none', choices=('none', 'wood', 'concrete'),
                                   help='Optional finished rooftop deck surface'),
                'roof_railing': Param('bool', False, help='Include perimeter dark-metal rooftop safety railing (auto-clips at pools/penthouses)'),
                'railing_style': Param('str', 'glass', choices=('glass', 'metal'),
                                       help='Roof railing: framed glass panes, or two dark metal rails'),
                'railing_open_sides': Param('str', '', help='Comma-separated roof sides with no railing (e.g. "e", "w", "n,s")'),
            },
            anchors=_rc_building_anchors,
            bounds=_rc_building_bounds,
            tags=('corner_col', 'edge_col', 'inner_col', 'col', 'slab', 'corner_slab', 'beam',
                  'corner_beam', 'facade', 'corner_glass', 'balcony', 'interior', 'roof', 'core', 'pier'),
            channels=('visible', 'ghost', 'blink', 'loc', 'rot_z', 'sag'),
        ),
        Block(
            name='wall_opening',
            summary='Wall panel with recessed window, door, or void opening',
            params={
                'size': Param('vec2', [3.6, 1.7], help='Wall width and height (m)'),
                'thickness': Param('float', 0.20, 0.08, 0.6, 'm', 'Wall thickness'),
                'opening': Param('list', [0.0, 0.4, 1.6, 1.0], help='Opening [x, z, w, h] (m)'),
                'fill': Param('str', 'glass', choices=('glass', 'door', 'void'), help='Opening fill'),
                'recess': Param('float', 0.06, 0.01, 0.2, 'm', 'Frame recess depth'),
                'frame': Param('float', 0.05, 0.02, 0.15, 'm', 'Frame member width'),
            },
            anchors=_wall_opening_anchors,
            bounds=_wall_opening_bounds,
            tags=('wall', 'frame', 'glass'),
            channels=('visible', 'ghost', 'blink', 'loc', 'sag'),
        ),
        Block(
            name='penthouse',
            summary='Rooftop penthouse enclosure built from four wall_opening panels',
            params={
                'size': Param('vec3', [3.2, 2.6, 1.6], help='Width, depth, height (m)'),
                'door': Param('bool', True, help='Include access door opening'),
            'door_side': Param('str', 'e', choices=('e', 'w', 'n', 's'), help='Roof-deck facing side for access door(s)'),
                'door_offset': Param('float', 0.0, min=-0.38, max=0.38, help='Horizontal offset fraction of door along its face'),
            'doors': Param('int', 1, min=1, max=2, help='Number of rooftop access doors (1 or 2)'),
                'window_w': Param('float', 0.0, 0.0, 0.95, help='Glazed share of the front (-y) wall, 0 = small window'),
                'window': Param('bool', True, help='Include front recessed window'),
                'roof_hatch': Param('bool', False, help='Low raised hatch / skylight on the penthouse roof'),
            },
            anchors=_penthouse_anchors,
            bounds=_penthouse_bounds,
            tags=('wall', 'frame', 'glass', 'roof'),
            channels=('visible', 'ghost', 'blink', 'loc'),
        ),
        Block(
            name='rebar_cage',
            summary='Reinforcing bar cage with top/bottom longitudinal bars and closed stirrups',
            params={
                'a': Param('vec3', [0.0, -3.2, 1.7], help='Start point (m)'),
                'b': Param('vec3', [3.6, -3.2, 1.7], help='End point (m)'),
                'section': Param('vec2', [0.33, 0.47], help='Cage width and depth (m)'),
                'top': Param('int', 4, 2, 8, '', 'Top longitudinal bars'),
                'bottom': Param('int', 3, 2, 8, '', 'Bottom longitudinal bars'),
                'stirrup_step': Param('float', 0.26, 0.10, 0.60, 'm', 'Stirrup spacing'),
            },
            anchors=_rebar_cage_anchors,
            bounds=_rebar_cage_bounds,
            tags=('bars', 'stirrups'),
            channels=('visible', 'ghost', 'blink', 'grow', 'loc'),
        ),
        Block(
            name='anchor_bars',
            summary='Continuous hooked/back-span anchorage bars along a polyline path',
            params={
                'path': Param('list', [[-3.6, -3.2, 1.9], [0.0, -3.2, 1.9], [3.6, -3.2, 1.9]],
                              help='Polyline points [[x,y,z], ...] (m)'),
                'count': Param('int', 2, 1, 6, '', 'Parallel bar count'),
                'radius': Param('float', 0.055, 0.015, 0.12, 'm', 'Bar radius'),
            },
            anchors=_anchor_bars_anchors,
            bounds=_anchor_bars_bounds,
            tags=('bar',),
            channels=('visible', 'ghost', 'blink', 'grow', 'loc'),
        ),
        Block(
            name='steel_jacket',
            summary='Steel column strengthening jacket (L-angles, batten straps, bolts, base plate)',
            params={
                'column': Param('vec3', [0.0, -3.2, 0.0], help='Column base [x, y, z] (m)'),
                'height': Param('float', 3.4, 1.0, 12.0, 'm', 'Jacket height'),
                'battens': Param('int', 4, 2, 12, '', 'Number of batten strap rings'),
            },
            anchors=_steel_jacket_anchors,
            bounds=_steel_jacket_bounds,
            tags=('angles', 'battens', 'bolts', 'base'),
            channels=('visible', 'ghost', 'blink', 'loc', 'scale'),
        ),
        Block(
            name='x_brace',
            summary='Steel X-bracing bay with diagonals, posts, and gusset plates',
            params={
                'bay': Param('list', [[-3.6, -3.2], [-3.6, 0.0]], help='Bay end columns [[x0,y0], [x1,y1]] (m)'),
                'z0': Param('float', 0.0, -2.0, 20.0, 'm', 'Base elevation'),
                'storeys': Param('int', 2, 1, 10, 'fl', 'Number of braced storeys'),
                'storey_h': Param('float', 1.7, 1.2, 4.0, 'm', 'Storey height'),
                'gusset': Param('bool', True, help='Include corner gusset plates'),
            },
            anchors=_x_brace_anchors,
            bounds=_x_brace_bounds,
            tags=('bars', 'gussets', 'posts'),
            channels=('visible', 'ghost', 'blink', 'grow', 'loc'),
        ),
        Block(
            name='glazing_head',
            summary='Glazing head-track detail comparing rigid vs sliding slip-joint head',
            params={
                'mode': Param('str', 'sliding', choices=('rigid', 'sliding'), help='Head connection type'),
                'width': Param('float', 2.5, 1.0, 5.0, 'm', 'Frame width'),
            },
            anchors=_glazing_head_anchors,
            bounds=_glazing_head_bounds,
            tags=('slab', 'track', 'pane', 'strip', 'cracks'),
            channels=('visible', 'ghost', 'blink', 'loc', 'grow'),
        ),
        Block(
            name='force_arrow',
            summary='3D structural force / load / reaction arrow with role colour',
            params={
                'a': Param('vec3', [3.6, -3.2, 4.5], help='Tail point [x, y, z] (m)'),
                'b': Param('vec3', [3.6, -3.2, 2.2], help='Tip point [x, y, z] (m)'),
                'role': Param('str', 'compression',
                              choices=('tension', 'compression', 'uplift', 'restraint', 'load'),
                              help='Structural colour role'),
                'form': Param('str', 'flat', choices=('flat', 'round'), help='Extruded flat 2D block arrow (default) or round'),
                'thickness': Param('float', 1.0, 0.3, 6.0, help='Size multiplier of shaft and head'),
                'double_headed': Param('bool', False, help='Arrowheads at both ends (flat form)'),
                'face': Param('str', 'auto', choices=('auto', 'up', 'front'), help='Broad face normal for flat arrow (auto/up/front)'),
            },
            anchors=_force_arrow_anchors,
            bounds=_force_arrow_bounds,
            tags=('stem', 'tip'),
            channels=('visible', 'ghost', 'blink', 'grow', 'loc'),
        ),
        Block(
            name='moment_ring',
            summary='Curved bending-moment or torsion indicator ring around an axis',
            params={
                'centre': Param('vec3', [0.0, 0.0, 2.0], help='Ring centre [x, y, z] (m)'),
                'axis': Param('str', 'x', choices=('x', 'y', 'z'), help='Normal axis'),
                'radius': Param('float', 0.46, 0.15, 2.5, 'm', 'Ring radius'),
            },
            anchors=_moment_ring_anchors,
            bounds=_moment_ring_bounds,
            tags=('ring',),
            channels=('visible', 'ghost', 'blink', 'grow', 'loc'),
        ),
        Block(
            name='arc_ribbon',
            summary='Offset circular arc ribbon with arrowhead for rotation/torsion diagrams',
            params={
                'centre': Param('vec3', [-1.5, 1.5, 9.0], help='Arc centre [x, y, z] (m)'),
                'radius': Param('float', 3.4, 0.5, 12.0, 'm', 'Arc radius'),
                'a0': Param('float', -45.0, -360.0, 360.0, 'deg', 'Start angle'),
                'a1': Param('float', 35.0, -360.0, 360.0, 'deg', 'End angle'),
            },
            anchors=_arc_ribbon_anchors,
            bounds=_arc_ribbon_bounds,
            tags=('body', 'head'),
            channels=('visible', 'ghost', 'blink', 'grow', 'loc'),
        ),
        Block(
            name='map_pin',
            summary='Floating pin with vertical stem and spherical head (e.g. CR / CM)',
            params={
                'at': Param('vec3', [0.0, 0.0, 9.6], help='Pin head position [x, y, z] (m)'),
                'foot_z': Param('float', 8.5, -5.0, 50.0, 'm', 'Stem base Z'),
                'role': Param('str', 'restraint',
                              choices=('tension', 'compression', 'uplift', 'restraint', 'load'),
                              help='Pin colour role'),
            },
            anchors=_map_pin_anchors,
            bounds=_map_pin_bounds,
            tags=('stem', 'ball'),
            channels=('visible', 'ghost', 'blink', 'loc', 'scale', 'grow'),
        ),
        Block(
            name='plinth',
            summary='Architectural diorama plinth beneath the structure',
            params={
                'size': Param('vec2', [10.0, 9.0], help='Plinth width and depth (m)'),
                'height': Param('float', 0.46, 0.1, 2.0, 'm', 'Plinth thickness'),
                'material': Param('str', 'plinth', choices=('plinth', 'wood', 'concrete', 'stone'),
                                  help='Plinth surface material: default architectural plinth, warm wood, concrete, or stone'),
            },
            anchors=_plinth_anchors,
            bounds=_plinth_bounds,
            tags=('base',),
            channels=('visible', 'ghost'),
        ),
        Block(
            name='ground',
            summary='Seamless studio ground plane',
            params={
                'size': Param('float', 260.0, 20.0, 1000.0, 'm', 'Plane diameter'),
                'z': Param('float', -0.46, -5.0, 5.0, 'm', 'Ground elevation'),
            },
            anchors=_ground_anchors,
            bounds=_ground_bounds,
            tags=('base',),
            channels=('visible',),
        ),
    )
}




# ------------------------------------------------------------------ ANI-11 General-purpose blocks
def _unit_anchors(p):
    s = p.get('size', [1.0, 1.0, 1.0])
    h = s[2] if isinstance(s, (list, tuple)) and len(s) >= 3 else float(p.get('height', 1.0))
    return {'center': (0.0, 0.0, h / 2), 'top': (0.0, 0.0, h), 'base': (0.0, 0.0, 0.0)}

def _box_bounds_from_size(p):
    s = p.get('size', [1.0, 1.0, 1.0])
    w, d, h = (float(s[0]), float(s[1]), float(s[2])) if isinstance(s, (list, tuple)) and len(s) >= 3 else (1.0, 1.0, 1.0)
    return ((-w / 2, -d / 2, 0.0), (w / 2, d / 2, h))

REGISTRY.update({
    'glb_model': Block(
        name='glb_model',
        params={
            'file': Param('str', 'model.glb', help='GLB filename under assets/parts/'),
            'size': Param('vec3', [1.0, 1.0, 1.0], help='Target fit bounding box [w, d, h] (m)'),
        },
        anchors=_unit_anchors,
        bounds=_box_bounds_from_size,
        tags=('mesh',),
        channels=('visible', 'ghost', 'blink', 'loc', 'rot_z', 'scale'),
        summary='External GLB model auto-fitted to target bounding box',
    ),
    'text3d': Block(
        name='text3d',
        params={
            'text': Param('str', 'VE', help='3D extruded text label'),
            'size': Param('vec3', [2.0, 0.2, 0.6], help='Text bounding box [w, depth, h] (m)'),
            'role': Param('str', 'load', choices=('tension', 'compression', 'uplift', 'restraint', 'load'), help='Color role'),
        },
        anchors=_unit_anchors,
        bounds=_box_bounds_from_size,
        tags=('glyphs',),
        channels=('visible', 'ghost', 'blink', 'loc', 'rot_z', 'scale', 'grow'),
        summary='3D extruded typography block',
    ),
    'svg_extrude': Block(
        name='svg_extrude',
        params={
            'file': Param('str', 'logo.svg', help='SVG filename under assets/'),
            'size': Param('vec3', [1.6, 0.15, 1.6], help='Extruded logo bounding box [w, depth, h] (m)'),
            'role': Param('str', 'restraint', choices=('tension', 'compression', 'uplift', 'restraint', 'load'), help='Color role'),
        },
        anchors=_unit_anchors,
        bounds=_box_bounds_from_size,
        tags=('shape',),
        channels=('visible', 'ghost', 'blink', 'loc', 'rot_z', 'scale', 'grow'),
        summary='Extruded 3D SVG logo or icon',
    ),
    'primitive': Block(
        name='primitive',
        params={
            'shape': Param('str', 'box', choices=('box', 'sphere', 'cylinder', 'cone', 'torus'), help='Primitive shape'),
            'size': Param('vec3', [1.0, 1.0, 1.0], help='Dimensions [w, d, h] (m)'),
            'role': Param('str', 'load', choices=('tension', 'compression', 'uplift', 'restraint', 'load'), help='Color role'),
            'material': Param('str', 'role', choices=('role', 'concrete', 'slab', 'plinth', 'wood', 'glass', 'acrylic', 'water', 'steel', 'frame', 'neoprene', 'teal_steel'),
                              help='PBR surface material override (default role uses semantic role color)'),
        },
        anchors=_unit_anchors,
        bounds=_box_bounds_from_size,
        tags=('body',),
        channels=('visible', 'ghost', 'blink', 'loc', 'rot_z', 'scale'),
        summary='General geometric primitive (box, sphere, cylinder, cone, torus) with optional PBR material',
    ),
    'lathe': Block(
        name='lathe',
        params={
            'profile': Param('list', [[0.2, 0.0], [0.5, 0.4], [0.35, 1.0], [0.45, 1.4]], help='2D profile [[r, z], ...] (m)'),
            'segments': Param('int', 24, min=8, max=64, help='Radial segments'),
            'role': Param('str', 'tension', choices=('tension', 'compression', 'uplift', 'restraint', 'load'), help='Color role'),
        },
        anchors=lambda p: {'center': (0.0, 0.0, max((pt[1] for pt in p['profile']), default=1.0) / 2),
                           'top': (0.0, 0.0, max((pt[1] for pt in p['profile']), default=1.0))},
        bounds=lambda p: (
            (-max((pt[0] for pt in p['profile']), default=0.5), -max((pt[0] for pt in p['profile']), default=0.5), 0.0),
            (max((pt[0] for pt in p['profile']), default=0.5), max((pt[0] for pt in p['profile']), default=0.5), max((pt[1] for pt in p['profile']), default=1.0)),
        ),
        tags=('body',),
        channels=('visible', 'ghost', 'blink', 'loc', 'rot_z', 'scale'),
        summary='Revolved solid (lathe) from a 2D [radius, height] profile',
    ),
    'tube_path': Block(
        name='tube_path',
        params={
            'points': Param('list', [[0.0, 0.0, 0.2], [1.2, 0.4, 0.8], [2.4, 0.0, 1.4]], help='3D polyline points'),
            'radius': Param('float', 0.06, min=0.01, max=0.5, unit='m', help='Tube radius'),
            'role': Param('str', 'tension', choices=('tension', 'compression', 'uplift', 'restraint', 'load'), help='Color role'),
            'head': Param('bool', False, help='Arrow head at the last point (curved arrow)'),
        },
        anchors=lambda p: {'start': tuple(p['points'][0]), 'end': tuple(p['points'][-1])},
        bounds=lambda p: (
            (min(q[0] for q in p['points']) - p['radius'], min(q[1] for q in p['points']) - p['radius'], min(q[2] for q in p['points']) - p['radius']),
            (max(q[0] for q in p['points']) + p['radius'], max(q[1] for q in p['points']) + p['radius'], max(q[2] for q in p['points']) + p['radius']),
        ),
        tags=('tube',),
        channels=('visible', 'ghost', 'blink', 'grow', 'loc'),
        summary='Smooth 3D tube along a polyline path',
    ),
    'instances': Block(
        name='instances',
        params={
            'layout': Param('str', 'grid', choices=('grid', 'circle', 'line'), help='Instance layout'),
            'count': Param('int', 6, min=1, max=64, help='Number of instances'),
            'spacing': Param('float', 0.8, min=0.1, max=10.0, unit='m', help='Spacing or circle radius'),
            'size': Param('vec3', [0.25, 0.25, 0.5], help='Single instance size [w, d, h] (m)'),
        },
        anchors=lambda p: {'center': (0.0, 0.0, p['size'][2] / 2)},
        bounds=lambda p: ((-p['spacing'] * 2, -p['spacing'] * 2, 0.0), (p['spacing'] * 2, p['spacing'] * 2, p['size'][2])),
        tags=('items',),
        channels=('visible', 'ghost', 'blink', 'loc', 'rot_z', 'scale'),
        summary='Repeated instances arranged on a grid, circle, or line',
    ),
    'particles': Block(
        name='particles',
        params={
            'count': Param('int', 24, min=4, max=200, help='Particle count'),
            'seed': Param('int', 42, min=0, max=99999, help='Deterministic random seed'),
            'spread': Param('vec3', [2.0, 2.0, 2.0], help='Distribution box [w, d, h] (m)'),
            'radius': Param('float', 0.05, min=0.01, max=0.5, unit='m', help='Particle sphere radius'),
            'role': Param('str', 'load', choices=('tension', 'compression', 'uplift', 'restraint', 'load'), help='Color role'),
        },
        anchors=lambda p: {'center': (0.0, 0.0, p['spread'][2] / 2)},
        bounds=lambda p: ((-p['spread'][0] / 2, -p['spread'][1] / 2, 0.0), (p['spread'][0] / 2, p['spread'][1] / 2, p['spread'][2])),
        tags=('dots',),
        channels=('visible', 'ghost', 'blink', 'loc', 'scale'),
        summary='Deterministic seeded 3D particle cloud',
    ),
    'device_mockup': Block(
        name='device_mockup',
        params={
            'kind': Param('str', 'phone', choices=('phone', 'laptop'), help='Device form factor'),
            'size': Param('vec3', [0.75, 0.08, 1.55], help='Device dimensions [w, thickness, h] (m)'),
        },
        anchors=_unit_anchors,
        bounds=_box_bounds_from_size,
        tags=('body', 'screen'),
        channels=('visible', 'ghost', 'blink', 'loc', 'rot_z', 'scale'),
        summary='3D phone or laptop mockup with framed display screen',
    ),
    'chart3d': Block(
        name='chart3d',
        params={
            'values': Param('list', [1.2, 2.4, 1.8, 3.1], help='Bar values'),
            'kind': Param('str', 'bar', choices=('bar', 'line'), help='Chart type'),
            'width': Param('float', 3.2, min=0.5, max=12.0, unit='m', help='Total chart width'),
            'role': Param('str', 'tension', choices=('tension', 'compression', 'uplift', 'restraint', 'load'), help='Color role'),
        },
        anchors=lambda p: {'center': (0.0, 0.0, max((float(v) for v in p['values']), default=1.0) / 2),
                           'top': (0.0, 0.0, max((float(v) for v in p['values']), default=1.0))},
        bounds=lambda p: ((-p['width'] / 2, -0.4, 0.0), (p['width'] / 2, 0.4, max((float(v) for v in p['values']), default=1.0))),
        tags=('bars', 'base'),
        channels=('visible', 'ghost', 'blink', 'loc', 'scale', 'grow'),
        summary='3D bar or line chart driven by numeric values',
    ),
    'acrylic_pool': Block(
        name='acrylic_pool',
        params={
            'size': Param('vec3', [10.0, 3.2, 2.8], help='Outer pool dimensions [span_x, width_y, depth_z] (m)'),
            'wall_thick': Param('float', 0.20, min=0.05, max=0.6, unit='m', help='Side acrylic wall thickness'),
            'bottom_thick': Param('float', 0.30, min=0.08, max=0.8, unit='m', help='Bottom acrylic slab thickness'),
            'water_level': Param('float', 0.82, min=0.1, max=0.96, help='Fill ratio of water height inside pool'),
            'steps': Param('bool', False, help='Include submerged entry steps at the pool ends (default off so pool stays clear)'),
            'steps_end': Param('str', 'both', choices=('both', 'w', 'e'), help='Which end(s) get the steps (w=-x, e=+x)'),
            'end_cradles': Param('bool', False, help='Concrete U-cradle saddles at both ends wrapping bottom + front/back lateral cheeks'),
            'cutaway': Param('bool', False, help='Open front U-channel section cutaway to show wall/floor thickness'),
            'highlight_edges': Param('bool', False, help='Glowing cyan outline along U-channel acrylic cross-section'),
            'caustics_drop': Param('float', -1.0, min=-1.0, max=60.0, unit='m', help='Water light on the surface below: -1 = automatic (highest plinth under it), 0 = off, else metres below the pool bottom'),
            'coping': Param('bool', True, help='Stone edge around the part of the pool that is sunk into a roof deck'),
        },
        anchors=lambda p: {
            'center': (0.0, 0.0, p['size'][2] / 2),
            'surface': (0.0, 0.0, p['size'][2] * p['water_level']),
            'left_end': (-p['size'][0] / 2, 0.0, p['size'][2] / 2),
            'right_end': (p['size'][0] / 2, 0.0, p['size'][2] / 2),
            'soffit': (0.0, 0.0, 0.0),
        },
        bounds=lambda p: ((-p['size'][0] / 2, -p['size'][1] / 2, 0.0), (p['size'][0] / 2, p['size'][1] / 2, p['size'][2])),
        tags=('walls', 'bottom', 'water', 'steps', 'rim'),
        channels=('visible', 'ghost', 'blink', 'loc', 'rot_z', 'scale'),
        summary='Transparent cast-acrylic sky-pool bridge with rippled water, steps, optional cutaway and projected caustics',
    ),
    'foundation_piles': Block(
        name='foundation_piles',
        params={
            'size': Param('vec2', [18.0, 14.0], unit='m', help='Mat raft slab [W, D]'),
            'mat_thick': Param('float', 1.6, min=0.4, max=5.0, unit='m', help='Concrete mat slab thickness'),
            'pile_depth': Param('float', 14.0, min=2.0, max=60.0, unit='m', help='Deep pile shaft length below mat'),
            'pile_radius': Param('float', 0.48, min=0.15, max=2.0, unit='m', help='Cylindrical pile radius'),
            'pile_grid': Param('vec2', [4, 3], help='[nx, ny] pile array counts'),
            'soil_cutaway': Param('bool', True, help='Show translucent layered soil & bedrock cutaway around piles'),
        },
        anchors=_foundation_piles_anchors,
        bounds=_foundation_piles_bounds,
        tags=('mat', 'piles', 'soil', 'bedrock'),
        channels=('visible', 'ghost', 'blink', 'loc', 'grow'),
    ),
    'tuned_mass_damper': Block(
        name='tuned_mass_damper',
        params={
            'size': Param('vec3', [8.0, 8.0, 9.0], unit='m', help='Structural frame [W, D, H]'),
            'mass_radius': Param('float', 2.4, min=0.5, max=6.0, unit='m', help='Suspended pendulum sphere radius'),
            'finish': Param('str', 'brass', choices=('brass', 'steel', 'orange'), help='Pendulum sphere finish'),
        },
        anchors=_tmd_anchors,
        bounds=_tmd_bounds,
        tags=('frame', 'cables', 'mass', 'pistons'),
        channels=('visible', 'ghost', 'blink', 'loc', 'grow'),
    ),
    'fracture_tower': Block(
        name='fracture_tower',
        params={
            'footprint': Param('vec2', [10.0, 10.0], unit='m', help='Tower footprint [W, D]'),
            'storeys': Param('int', 8, min=2, max=24, help='Number of storeys (each split into 2x2 fracture chunks)'),
            'storey_h': Param('float', 3.1, min=2.2, max=6.0, unit='m', help='Height per storey'),
        },
        anchors=lambda p: {
            'base': (0.0, 0.0, 0.0),
            'mid': (0.0, 0.0, p['storeys'] * p['storey_h'] * 0.5),
            'top': (0.0, 0.0, p['storeys'] * p['storey_h']),
        },
        bounds=lambda p: (
            (-p['footprint'][0] / 2, -p['footprint'][1] / 2, 0.0),
            (p['footprint'][0] / 2, p['footprint'][1] / 2, p['storeys'] * p['storey_h']),
        ),
        tags=('core', 'shards', 'rubble', 'columns', 'dust'),
        channels=('visible', 'ghost', 'blink', 'loc', 'rot_x', 'rot_y', 'rot_z'),
    ),
    'mep_risers': Block(
        name='mep_risers',
        params={
            'height': Param('float', 40.0, min=6.0, max=250.0, unit='m', help='Total vertical riser/shaft height'),
            'width': Param('float', 6.0, min=2.0, max=20.0, unit='m', help='Horizontal span across risers and shaft'),
            'zones': Param('int', 3, min=1, max=5, help='Number of water pressure zones with transfer tanks'),
            'elevator': Param('bool', True, help='Include steel elevator shaft frame and illuminated cab'),
        },
        anchors=_mep_risers_anchors,
        bounds=_mep_risers_bounds,
        tags=('risers', 'tanks', 'shaft', 'cab'),
        channels=('visible', 'ghost', 'blink', 'loc', 'grow'),
    ),
    'bridge_bearing': Block(
        name='bridge_bearing',
        params={
            'size': Param('vec3', [1.2, 1.2, 0.7], help='Bearing assembly footprint & height [w, d, h] (m)'),
            'role': Param('str', 'restraint', choices=('tension', 'compression', 'uplift', 'restraint', 'load'), help='Accent coat color role'),
            'slide_axis': Param('str', 'x', choices=('x', 'y'), help='Primary sliding / thermal expansion axis'),
            'style': Param('str', 'rocker', choices=('rocker', 'pot'), help='Bearing style: rocker clevis or cylindrical brushed-steel pot bearing'),
            'recess': Param('bool', False, help='Wrap bearing in a recessed concrete pocket/corbel seat'),
        },
        anchors=lambda p: {
            'base': (0.0, 0.0, 0.0),
            'center': (0.0, 0.0, p['size'][2] / 2),
            'top': (0.0, 0.0, p['size'][2]),
        },
        bounds=_box_bounds_from_size,
        tags=('base_plate', 'bolts', 'pad', 'slider', 'top_plate'),
        channels=('visible', 'ghost', 'blink', 'loc', 'rot_z', 'scale', 'grow'),
        summary='Detailed mechanical sliding bridge bearing with anchor plates, bolts, elastomer pad, and rocker pin',
    ),
})


def resolve_params(kind: str, raw: dict | None = None) -> dict:
    """Fill defaults for a block type; does not mutate raw."""
    spec = REGISTRY[kind]
    out = {k: p.default for k, p in spec.params.items()}
    if raw:
        out.update(raw)
    return out


FACE_STYLES = ('balcony', 'window', 'louver', 'tall', 'narrow', 'small', 'wall')


def _bad_faces(value, styled):
    """The first offending item of a face list such as "s,w" or "e:narrow", else None."""
    if not isinstance(value, str):
        return repr(value)
    seen = set()
    for item in filter(None, (v.strip() for v in value.split(','))):
        face, sep, style = (v.strip() for v in item.partition(':'))
        if face not in ('n', 's', 'e', 'w') or face in seen or bool(sep) != styled \
                or (styled and not all(v.strip() in FACE_STYLES for v in style.split('|'))):
            return repr(item)
        seen.add(face)
    return None


def validate_blocks(film: dict) -> list[dict]:
    """Validate world.blocks entries, returning schema-style problem dicts."""
    import difflib
    problems = []
    seen = set()
    for i, entry in enumerate(film.get('world', {}).get('blocks', []) or []):
        where = f'world.blocks[{i}]'
        if not isinstance(entry, dict):
            problems.append({'where': where, 'message': 'block must be an object',
                             'fix': 'use {"id": "...", "type": "...", "params": {...}}'})
            continue
        bid = entry.get('id')
        kind = entry.get('type')
        if not isinstance(bid, str) or not bid:
            problems.append({'where': f'{where}.id', 'message': 'block id is missing',
                             'fix': 'set a unique block id like "tower"'})
        elif bid in seen:
            problems.append({'where': f'{where}.id', 'message': f'duplicate block id "{bid}"',
                             'fix': 'give every block a unique id'})
        else:
            seen.add(bid)
        if kind not in REGISTRY:
            near = difflib.get_close_matches(str(kind), list(REGISTRY), 1, 0.0)
            hint = f'use "{near[0]}"' if near else f'choose from {", ".join(sorted(REGISTRY))}'
            problems.append({'where': f'{where}.type', 'message': f'unknown block type {kind!r}', 'fix': hint})
            continue
        spec = REGISTRY[kind]
        only = entry.get('shots')
        ids = [s.get('id') for s in film.get('shots', []) if isinstance(s, dict)]
        if only is not None and not (isinstance(only, list) and only and all(s in ids for s in only)):
            problems.append({'where': f'{where}.shots', 'message': f'shots must list shot ids, got {only!r}',
                             'fix': f'use ids from {", ".join(map(str, ids))} or delete "shots"'})
        at = entry.get('at', [0.0, 0.0, 0.0])
        if not (isinstance(at, (list, tuple)) and len(at) == 3 and all(isinstance(v, (int, float)) for v in at)):
            problems.append({'where': f'{where}.at', 'message': 'at must be [x, y, z]',
                             'fix': 'set at to a 3-number list in metres'})
        for k, v in (entry.get('params') or {}).items():
            if k not in spec.params:
                near = difflib.get_close_matches(k, list(spec.params), 1, 0.0)
                hint = f'rename to "{near[0]}" or delete it' if near else 'delete unknown parameter'
                problems.append({'where': f'{where}.params.{k}',
                                 'message': f'unknown param "{k}" for {kind}', 'fix': hint})
                continue
            ps = spec.params[k]
            if ps.type in ('int', 'float'):
                if isinstance(v, bool) or not isinstance(v, (int, float)):
                    problems.append({'where': f'{where}.params.{k}', 'message': f'{k} must be a number',
                                     'fix': f'use default {ps.default}'})
                else:
                    if ps.min is not None and v < ps.min:
                        problems.append({'where': f'{where}.params.{k}',
                                         'message': f'{k}={v} below min {ps.min}', 'fix': f'set {k} >= {ps.min}'})
                    if ps.max is not None and v > ps.max:
                        problems.append({'where': f'{where}.params.{k}',
                                         'message': f'{k}={v} above max {ps.max}', 'fix': f'set {k} <= {ps.max}'})
            elif ps.type == 'bool' and not isinstance(v, bool):
                problems.append({'where': f'{where}.params.{k}', 'message': f'{k} must be true or false',
                                 'fix': f'set {k} to {str(ps.default).lower()}'})
            elif k == 'bands':
                storeys = resolve_params(kind, {'storeys': (entry.get('params') or {}).get('storeys', 5)})['storeys']
                if not isinstance(v, str) or _bad_bands(v, int(storeys)):
                    problems.append({'where': f'{where}.params.bands', 'message': f'invalid bands: {v!r}',
                                     'fix': f'list floor groups bottom-up summing to storeys={storeys}, e.g. "1,{int(storeys) - 1}"'})
            elif k == 'face_styles' or k == 'balcony_faces':
                bad = _bad_faces(v, styled=k == 'face_styles')
                if bad is not None:
                    problems.append({'where': f'{where}.params.{k}', 'message': f'invalid {k}: {bad}',
                                     'fix': 'use "e:narrow,s:balcony|tall" (balcony, window, tall, narrow, wall)'
                                     if k == 'face_styles' else 'use faces from n,s,e,w, e.g. "s,w"'})
            elif ps.type == 'str':
                if not isinstance(v, str) or (ps.choices and v not in ps.choices):
                    problems.append({'where': f'{where}.params.{k}', 'message': f'invalid {k}={v!r}',
                                     'fix': f'use one of {", ".join(ps.choices)}'})
            elif ps.type == 'vec2' and not (isinstance(v, (list, tuple)) and len(v) == 2
                                            and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in v)):
                problems.append({'where': f'{where}.params.{k}', 'message': f'{k} must be [x, y] numbers',
                                 'fix': f'use {ps.default}'})
            elif ps.type == 'vec3' and not (isinstance(v, (list, tuple)) and len(v) == 3
                                            and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in v)):
                problems.append({'where': f'{where}.params.{k}', 'message': f'{k} must be [x, y, z] numbers',
                                 'fix': f'use {ps.default}'})
            elif ps.type == 'list':
                if not isinstance(v, (list, tuple)):
                    problems.append({'where': f'{where}.params.{k}', 'message': f'{k} must be a list',
                                     'fix': f'use {ps.default}'})
                elif k in ('grid_x', 'grid_y'):
                    if len(v) < 2 or not all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in v):
                        problems.append({'where': f'{where}.params.{k}',
                                         'message': f'{k} must be a list of at least 2 numbers',
                                         'fix': f'use {ps.default}'})
                elif k == 'opening':
                    if len(v) != 4 or not all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in v):
                        problems.append({'where': f'{where}.params.{k}',
                                         'message': f'{k} must be [x, z, w, h] numbers',
                                         'fix': f'use {ps.default}'})
                elif k in ('path', 'bay'):
                    want_dim = 3 if k == 'path' else 2
                    min_len = 2
                    ok = (len(v) >= min_len and all(
                        isinstance(pt, (list, tuple)) and len(pt) == want_dim
                        and all(isinstance(c, (int, float)) and not isinstance(c, bool) for c in pt)
                        for pt in v))
                    if not ok:
                        problems.append({'where': f'{where}.params.{k}',
                                         'message': f'{k} must be at least {min_len} points of {want_dim} numbers',
                                         'fix': f'use {ps.default}'})
    return problems


def storey_stack(kind: str, p: dict):
    """(storeys, storey height, (W, D), extra ground-floor height) of a block that storey cues act on, else None."""
    if kind == 'rc_building':
        gx, gy = p['grid_x'], p['grid_y']
        return (int(p['storeys']), float(p['storey_h']), (max(gx) - min(gx) + 0.5, max(gy) - min(gy) + 0.5),
                max(0.0, float(p.get('ground_h') or p['storey_h']) - float(p['storey_h'])))
    if kind == 'fracture_tower':
        return int(p['storeys']), float(p['storey_h']), (float(p['footprint'][0]), float(p['footprint'][1])), 0.0
    return None


# physical things that can stand on a roof (arrows, pins and labels are annotations and stay put)
# drawn between their own coordinates: nothing to stand on, so they turn and scale about their middle
PLACED_BY_POINTS = ('force_arrow', 'arc_ribbon', 'moment_ring', 'tube_path')

ROOF_RIDERS = ('penthouse', 'acrylic_pool', 'primitive', 'glb_model', 'lathe', 'instances')


def roof_riders(blocks_: list) -> dict:
    """{rc_building id: [ids of blocks standing on its roof]} - they travel with the top storey."""
    riders = {}
    for b in blocks_:
        if b['type'] != 'rc_building':
            continue
        roof = b['at'][2] + rc_height(b['params'])
        (x0, y0, _), (x1, y1, _) = b['bounds']
        for o in blocks_:
            if o['type'] not in ROOF_RIDERS:
                continue
            (ax, ay, az), (bx, by, _) = o['bounds']
            if roof - 0.3 <= az <= roof + 0.6 and x0 <= (ax + bx) / 2 <= x1 and y0 <= (ay + by) / 2 <= y1:
                riders.setdefault(b['id'], []).append(o['id'])
    return riders


def solid_box(kind: str, p: dict) -> Box:
    """The visible volume of a block (local metres): what corner names such as front_left_top refer to.

    front = -y, back = +y, left = -x, right = +x, i.e. as seen from az = 0.  `bounds` is padded for camera
    framing; this follows the geometry the engines build.
    """
    if kind == 'rc_building':
        gx, gy = p['grid_x'], p['grid_y']
        h = rc_height(p) + (0.38 if p['roof'] else 0.0)        # parapet top
        return ((min(gx) - 0.25, min(gy) - 0.25, 0.0), (max(gx) + 0.25, max(gy) + 0.25, h))
    if kind == 'penthouse':
        w, d, h = p['size']
        return ((-w / 2 - 0.08, -d / 2 - 0.08, 0.0), (w / 2 + 0.08, d / 2 + 0.08, h + 0.15))
    if kind == 'plinth':
        w, d = p['size']
        return ((-w / 2, -d / 2, -p['height']), (w / 2, d / 2, 0.0))
    if kind in ('acrylic_pool', 'primitive'):
        w, d, h = p['size']
        return ((-w / 2, -d / 2, 0.0), (w / 2, d / 2, h))
    return REGISTRY[kind].bounds(p)

SIZEABLE = ('rc_building', 'penthouse', 'plinth', 'acrylic_pool', 'primitive')

def place_box(kind: str, p: dict, box: Box) -> tuple[list[float], dict]:
    """Inverse of solid_box: (at, changed params) that make the block fill the world `box`."""
    lo, hi = box
    cx, cy = (lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2
    w, d, h = (hi[i] - lo[i] for i in range(3))
    r = lambda v: round(float(v), 2)
    if kind == 'rc_building':
        changes, centre = {}, []
        for key, span in (('grid_x', w - 0.5), ('grid_y', d - 0.5)):
            grid = p[key]
            mid, old = (min(grid) + max(grid)) / 2, max(grid) - min(grid)
            k = max(span, 0.5) / old if old > 1e-6 else 1.0
            changes[key] = [r(mid + (g - mid) * k) for g in grid]
            centre.append(mid)
        # keep the ground-floor / upper-floor proportion
        k = (h - (0.38 if p['roof'] else 0.0)) / rc_height(p)
        changes['storey_h'] = r(min(4.0, max(1.2, p['storey_h'] * k)))
        if p.get('ground_h'):
            changes['ground_h'] = r(min(6.0, max(1.2, p['ground_h'] * k)))
        return [r(cx - centre[0]), r(cy - centre[1]), r(lo[2])], changes
    if kind == 'penthouse':
        return [r(cx), r(cy), r(lo[2])], {'size': [r(w - 0.16), r(d - 0.16), r(h - 0.15)]}
    if kind == 'plinth':
        return [r(cx), r(cy), r(hi[2])], {'size': [r(w), r(d)], 'height': r(h)}
    if kind in ('acrylic_pool', 'primitive'):
        return [r(cx), r(cy), r(lo[2])], {'size': [r(w), r(d), r(h)]}
    raise ValueError(f'block type {kind} has no solvable size')

def expand_world_blocks(film: dict) -> tuple[dict, list[dict]]:
    """Compute world-space bounds and anchors for all world.blocks.

    Returns (derived_targets, resolved_blocks).
    Each block produces target `<id>` (boxes=[bounds]) and `<id>.<anchor>` (points=[anchor_xyz]).
    """
    derived: dict[str, dict] = {}
    resolved: list[dict] = []
    for entry in film.get('world', {}).get('blocks', []) or []:
        bid, kind = entry['id'], entry['type']
        spec = REGISTRY[kind]
        at = tuple(float(v) for v in entry.get('at', (0.0, 0.0, 0.0)))
        params = resolve_params(kind, entry.get('params'))
        lo, hi = spec.bounds(params)
        wbox = [list(_vadd(lo, at)), list(_vadd(hi, at))]
        wanchors = {aname: list(_vadd(pt, at)) for aname, pt in spec.anchors(params).items()}
        derived[bid] = {'boxes': [wbox]}
        for aname, pt in wanchors.items():
            derived[f'{bid}.{aname}'] = {'points': [pt]}
        resolved.append({
            'id': bid,
            'type': kind,
            'at': list(at),
            'params': params,
            'bounds': wbox,
            'anchors': wanchors,
            'tags': list(spec.tags),
        })
    return derived, resolved


def markdown_table() -> str:
    """Generate the Markdown block table for SKILLS/02-blocks.md directly from REGISTRY."""
    rows = ['| Block | Key params (default) | Tags | Anchors |', '|---|---|---|---|']
    for name, b in REGISTRY.items():
        p_str = ', '.join(f'`{k}`={p.default}' for k, p in list(b.params.items())[:4])
        t_str = ' '.join(f'`{t}`' for t in b.tags[:5]) + (' …' if len(b.tags) > 5 else '')
        sample_anchors = list(b.anchors(resolve_params(name)).keys())
        a_str = ' '.join(f'`{a}`' for a in sample_anchors)
        rows.append(f'| `{name}` | {p_str} | {t_str} | {a_str} |')
    return '\n'.join(rows)


def valid_cue_nodes(film: dict) -> set[str]:
    """Return all valid cue node identifiers (<id>, <id>.<tag>, <id>.s<k>, <id>.<k>) for world.blocks."""
    valid: set[str] = set()
    for entry in film.get('world', {}).get('blocks', []) or []:
        bid = entry.get('id')
        kind = entry.get('type')
        if not bid or kind not in REGISTRY:
            continue
        spec = REGISTRY[kind]
        valid.add(bid)
        for tag in spec.tags:
            valid.add(f'{bid}.{tag}')
        if kind == 'rc_building':
            params = resolve_params(kind, entry.get('params'))
            for s in range(int(params['storeys'])):
                valid.add(f'{bid}.s{s}')
                valid.add(f'{bid}.{s}')
    return valid
