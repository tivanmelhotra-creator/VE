"""Pure-Python multi-aspect camera solver (16:9, 9:16, 1:1, custom; no bpy, no NumPy).

World: Z up, metres, street side at -Y.  Azimuth 0 looks at the -Y face, positive turns towards +X."""
import math
from dataclasses import dataclass

from . import timing

SAFE = dict(left=.035, right=.965, top=.165, bottom=.785)   # from the top-left; titles above, subtitles below
SENSOR_H = 36.0                                              # vertical sensor fit
ASPECT = 9 / 16
WIDTH, HEIGHT = 1080, 1920
MAX_ELEVATION = 82.0
FRAME_LIMITS = ((0.3, 8.0), (-2.0, 2.0), (-2.0, 2.0))       # shot.frame: zoom, x, y
SHIFT_Y = (SAFE['top'] + SAFE['bottom']) / 2 - 0.5           # Blender camera shift_y (fraction of height)

# name: (class, azimuth, elevation, lens)
GRAMMAR = {
    'hero_low': ('wide', (42, 36), (12, 10), 80), 'orbit_wide': ('wide', (36, 20), (22, 17), 80),
    'quake_low': ('wide', (24, 30), (12, 12), 80), 'torsion_3q': ('wide', (27, 34), (30, 33), 80),
    'brace_reveal': ('wide', (8, 16), (12, 14), 80), 'pull_out': ('wide', (38, 52), (16, 22), 80),
    'column_push': ('mid', (40, 30), (10, 8), 85), 'low_hero': ('mid', (54, 46), (3, 5), 70),
    'cutaway_frame': ('mid', (26, 36), (24, 20), 80), 'free_corner': ('mid', (60, 54), (14, 10), 75),
    'load_path': ('mid', (43, 47), (34, 28), 80), 'sag_closeup': ('close', (47, 41), (7, 5), 100),
    'beam_torsion': ('close', (14, 22), (9, 7), 90), 'plan_top': ('plan', (16, 22), (74, 80), 85),
    'rebar_sweep': ('close', (16, 30), (8, 10), 100), 'anchor_detail': ('close', (14, 24), (26, 20), 90),
    'bolt_macro': ('macro', (24, 34), (10, 6), 110), 'slip_macro': ('macro', (34, 24), (6, 8), 100),
    'corner_stress': ('mid', (48, 42), (8, 10), 85), 'cage_overview': ('mid', (42, 46), (44, 38), 80),
    'jacket_pair': ('mid', (40, 46), (17, 15), 80), 'gusset_macro': ('close', (-12, 2), (6, 9), 100),
    'ab_pair': ('mid', (16, 12), (12, 10), 80), 'creep_head': ('close', (26, 14), (4, 8), 90),
    'crack': ('close', (-10, 2), (3, 4), 85), 'fix_detail': ('mid', (6, 16), (8, 10), 80),
}

@dataclass
class Pose:
    loc: tuple
    quat: tuple          # w, x, y, z
    lens: float
    right: tuple
    up: tuple
    fwd: tuple

def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]

def add(a, b, s=1.0):
    return (a[0] + b[0] * s, a[1] + b[1] * s, a[2] + b[2] * s)

def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])

def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])

def direction(az, el):
    """Unit vector from the subject towards the camera."""
    a, e = math.radians(az), math.radians(el)
    return (math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e))

def angle_between(a, b):
    return math.degrees(math.acos(max(-1.0, min(1.0, dot(a, b)))))

def basis(az, el):
    back = direction(az, el)
    fwd = (-back[0], -back[1], -back[2])
    right = cross(fwd, (0, 0, 1))
    n = math.sqrt(dot(right, right))
    right = (right[0] / n, right[1] / n, right[2] / n)
    return right, cross(right, fwd), fwd

def quaternion(right, up, fwd):
    """Rotation whose columns are camera X (right), Y (up), Z (-forward)."""
    m = ((right[0], up[0], -fwd[0]), (right[1], up[1], -fwd[1]), (right[2], up[2], -fwd[2]))
    tr = m[0][0] + m[1][1] + m[2][2]
    if tr > 0:
        s = math.sqrt(tr + 1) * 2
        q = (s / 4, (m[2][1] - m[1][2]) / s, (m[0][2] - m[2][0]) / s, (m[1][0] - m[0][1]) / s)
    else:
        i = max(range(3), key=lambda k: m[k][k])
        j, k = (i + 1) % 3, (i + 2) % 3
        s = math.sqrt(1 + m[i][i] - m[j][j] - m[k][k]) * 2
        v = [0.0, 0.0, 0.0]
        v[i], v[j], v[k] = s / 4, (m[j][i] + m[i][j]) / s, (m[k][i] + m[i][k]) / s
        q = ((m[k][j] - m[j][k]) / s, *v)
    return q

def corners(box):
    lo, hi = box
    return [(x, y, z) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]

def solve(points, az, el, lens, aspect=None):
    """Closest camera at (az, el) that keeps every point inside SAFE (vertical lens shift applied)."""
    el = min(el, MAX_ELEVATION)
    right, up, fwd = basis(az, el)
    tan_v = SENSOR_H / 2 / lens
    asp = ASPECT if aspect is None else float(aspect)
    kx = tan_v * asp * (SAFE['right'] - SAFE['left'])
    ky = tan_v * (SAFE['bottom'] - SAFE['top'])
    centre = tuple(sum(p[i] for p in points) / len(points) for i in range(3))
    # coordinates in the camera basis, relative to the first centroid; only the centre offset changes
    rel = [(dot(d, right), dot(d, up), dot(d, fwd)) for d in (sub(p, centre) for p in points)]
    cx = cy = 0.0
    for _ in range(40):
        dist = max(max(abs(x - cx) / kx, abs(y - cy) / ky) - z for x, y, z in rel)
        ys = [(y - cy) / (dist + z) for _, y, z in rel]
        xs = [(x - cx) / (dist + z) for x, _, z in rel]
        dy, dx = (max(ys) + min(ys)) / 2 * dist, (max(xs) + min(xs)) / 2 * dist
        cx, cy = cx + dx, cy + dy
        if abs(dx) + abs(dy) < 1e-7:
            break
    dist = max(max(abs(x - cx) / kx, abs(y - cy) / ky) - z for x, y, z in rel)
    loc = add(add(add(centre, right, cx), up, cy), fwd, -dist)
    return Pose(loc, quaternion(right, up, fwd), float(lens), right, up, fwd)

def reframe(pose, points, frame, aspect=None):
    """Deliberate composition on top of the solved framing, e.g. to copy a reference image.

    frame = [zoom, x, y].  zoom crops like a longer lens (the viewpoint does not move); x / y shift
    the subject on screen by that fraction of the frame width / height (+x right, +y down) by trucking
    the camera.  Projection, chips and both engines follow because only the pose changes."""
    zoom, x, y = frame
    centre, _ = sphere(points)
    depth = dot(sub(centre, pose.loc), pose.fwd)
    lens = pose.lens * zoom
    height = depth * SENSOR_H / lens
    asp = ASPECT if aspect is None else float(aspect)
    loc = add(add(pose.loc, pose.right, -x * height * asp), pose.up, y * height)
    return Pose(loc, pose.quat, lens, pose.right, pose.up, pose.fwd)

def project(pose, p, size=None):
    """(x, y, depth) in 1080x1920 pixels from the top-left; matches world_to_camera_view."""
    d = sub(p, pose.loc)
    depth = dot(d, pose.fwd)
    tan_v = SENSOR_H / 2 / pose.lens
    z = depth if abs(depth) > 1e-9 else 1e-9
    w, h = (WIDTH, HEIGHT) if size is None else (int(size[0]), int(size[1]))
    asp = w / h
    nx = 0.5 + dot(d, pose.right) / z / (2 * tan_v * asp)
    ny = 0.5 + dot(d, pose.up) / z / (2 * tan_v) - SHIFT_Y     # from the bottom
    return (nx * w, (1 - ny) * h, depth)

def focal_px(lens):
    return HEIGHT * lens / SENSOR_H

def clip(pose, scene_radius, centre):
    dist = math.sqrt(dot(sub(centre, pose.loc), sub(centre, pose.loc)))
    return (max(0.05, 0.5 * (dist - scene_radius)), dist + 1000.0)

def smoothstep(u):
    u = max(0.0, min(1.0, u))
    return u * u * (3 - 2 * u)

def shot_view(shot, u):
    """(az, el, points) at eased progress u of a resolved shot."""
    e = smoothstep(u)
    az = shot['az'][0] + (shot['az'][1] - shot['az'][0]) * e
    el = shot['el'][0] + (shot['el'][1] - shot['el'][0]) * e
    if shot.get('slide'):
        a, b = shot['slide']['from'], shot['slide']['to']
        box = [[a[i][k] + (b[i][k] - a[i][k]) * e for k in range(3)] for i in range(2)]
        return az, el, corners(box)
    return az, el, shot['points']

def shot_pose(shot, frame, aspect=None):
    u = (frame - shot['f0']) / max(1, shot['f1'] - 1 - shot['f0'])
    az, el, points = shot_view(shot, u)
    asp = shot.get('aspect', ASPECT) if aspect is None else float(aspect)
    pose = solve(points, az, el, shot['lens'], aspect=asp)
    return reframe(pose, points, shot['frame'], aspect=asp) if shot.get('frame') else pose

def resolve_shots(film):
    """Shots with grammar defaults, frames and the points to frame."""
    fps, total = film['meta']['fps'], timing.frame_count(film['meta']['duration'], film['meta']['fps'])
    sz = film['meta'].get('size') or [WIDTH, HEIGHT]
    film_aspect = float(sz[0]) / float(sz[1])
    targets = film.get('targets', {})
    out = []
    for raw in film['shots']:
        cls, az, el, lens = GRAMMAR[raw['grammar']]
        shot = {'id': raw['id'], 't0': float(raw['t0']), 't1': float(raw['t1']), 'grammar': raw['grammar'],
                'class': cls, 'az': list(raw.get('az', az)), 'el': list(raw.get('el', el)),
                'lens': raw.get('lens', lens), 'hide': list(raw.get('hide', [])), 'slide': raw.get('slide'),
                'frame': raw.get('frame'), 'ref_at': raw.get('ref_at', 0.5), 'aspect': film_aspect,
                'f0': timing.frame_of(raw['t0'], fps), 'f1': total if raw['t1'] >= film['meta']['duration'] - 1e-6   # ceil, not rounded
                else min(total, timing.frame_of(raw['t1'], fps))}
        points = []
        if 'target' in raw:
            names = raw['target'] if isinstance(raw['target'], list) else [raw['target']]
            for name in names:
                points += target_points(targets[name])
        elif 'boxes' in raw:
            points = [p for box in raw['boxes'] for p in corners(box)]
        else:
            points = corners(raw['slide']['from']) + corners(raw['slide']['to'])
        shot['points'] = points
        out.append(shot)
    return out

def target_points(target):
    return [p for box in target.get('boxes', []) for p in corners(box)] + \
        [tuple(p) for p in target.get('points', [])]

def sphere(points):
    """(centre, radius) of the points' bounding box."""
    lo = [min(p[i] for p in points) for i in range(3)]
    hi = [max(p[i] for p in points) for i in range(3)]
    centre = tuple((a + b) / 2 for a, b in zip(lo, hi))
    return centre, math.sqrt(sum((b - a) ** 2 for a, b in zip(lo, hi))) / 2

def bake(film, shots=None):
    """One pose per frame, smoothstep inside each shot, hard cuts; quaternions are sign-continuous."""
    shots = shots or resolve_shots(film)
    total = timing.frame_count(film['meta']['duration'], film['meta']['fps'])
    poses = [None] * total
    previous = None
    for shot in shots:
        for f in range(max(0, shot['f0']), shot['f1']):
            pose = shot_pose(shot, f)
            if previous and sum(a * b for a, b in zip(pose.quat, previous)) < 0:
                pose.quat = tuple(-v for v in pose.quat)
            previous = pose.quat
            poses[f] = pose
    for f in range(total):                                   # gaps are reported by T01
        if poses[f] is None:
            poses[f] = poses[f - 1] if f else shot_pose(shots[0], shots[0]['f0'])
    return poses

def z2y(v):
    """Rotate a Blender Z-up vector by -90 deg around X into Three.js Y-up: (x, y, z) -> (x, z, -y)."""
    return (v[0], v[2], -v[1])

def pose_yup(pose):
    """Numerical Z-up -> Three.js Y-up camera pose: (loc_y, quat_wxyz_y)."""
    return z2y(pose.loc), quaternion(z2y(pose.right), z2y(pose.up), z2y(pose.fwd))
