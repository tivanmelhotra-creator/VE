"""Camera and block sizes from points marked on a reference image.

Whoever reads the reference (a person or a small model) only has to say "this spot of the picture is that
corner of that block"; the geometry is solved here.  Recipe: SKILLS/05-review.md.

<refs>/points.json:
    {"S01": [{"at": "tower.front_left_top", "ref": [0.21, 0.33]},     # ref: fractions of the image
             {"at": [0.0, -2.0, 0.0], "px": [512, 1400]}]}            # px: pixels of the image
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path

from . import blocks, camera, compiler, doctor

POINTS_FILE = 'points.json'
MIN_POINTS = 5
GOOD_RMS = 12.0          # px on a 1080 px wide frame
SOUND_POINTS = 8         # below this a solve that misses or has an odd lens is not trusted
SOUND_LENS = (16.0, 250.0)
FLOOR_Z = doctor.FLOOR_Z

CORNERS = {f'{fb}_{lr}_{tb}': (ix, iy, iz)
           for iy, fb in enumerate(('front', 'back')) for ix, lr in enumerate(('left', 'right'))
           for iz, tb in enumerate(('base', 'top'))}
CORNERS.update({'top_center': (.5, .5, 1), 'base_center': (.5, .5, 0)})
FACES = ('front', 'back', 'left', 'right', 'top')

# ------------------------------------------------------------------ input
def load_points(path: Path) -> dict:
    """{shot id: [point, ...]}; missing file -> {}. Keys starting with "_" are comments."""
    try:
        data = json.loads(Path(path).read_text(encoding='utf-8'))
    except FileNotFoundError:
        return {}
    except json.JSONDecodeError as exc:
        raise ValueError(f'{path} is not valid JSON: {exc}') from None
    data = data.get('shots', data) if isinstance(data, dict) else None
    if not isinstance(data, dict):
        raise ValueError(f'{path}: expected {{"S01": [{{"at": "block.corner", "ref": [u, v]}}, ...]}}')
    return {k: v for k, v in data.items() if not k.startswith('_')}

def letterbox(image_size, frame_size):
    """(scale, dx, dy) that place a reference of any shape on the render frame (as match-refs does)."""
    (ow, oh), (w, h) = image_size, frame_size
    k = min(w / ow, h / oh)
    return k, (w - ow * k) / 2, (h - oh * k) / 2

def resolve_points(entries, resolved_blocks, image_size, frame_size, shot_id) -> list[dict]:
    """Validated points with world position and frame-pixel target. Errors say what to write instead."""
    by_id = {b['id']: b for b in resolved_blocks}
    k, dx, dy = letterbox(image_size, frame_size)
    out = []
    if not isinstance(entries, list):
        raise ValueError(f'points {shot_id}: expected a list of points')
    for i, e in enumerate(entries):
        where = f'points {shot_id}[{i}]'
        if not isinstance(e, dict) or 'at' not in e or ('ref' in e) == ('px' in e):
            raise ValueError(f'{where}: need "at" and exactly one of "ref" [0..1, 0..1] or "px" [x, y]')
        xy = e.get('ref', e.get('px'))
        if not (isinstance(xy, list) and len(xy) == 2 and all(isinstance(v, (int, float)) for v in xy)):
            raise ValueError(f'{where}: "ref"/"px" must be two numbers, got {xy!r}')
        if 'ref' in e:
            if not all(-0.5 <= v <= 1.5 for v in xy):
                raise ValueError(f'{where}: "ref" is a fraction of the image (0..1), got {xy}; use "px" for pixels')
            xy = [xy[0] * image_size[0], xy[1] * image_size[1]]
        point = {'target': (xy[0] * k + dx, xy[1] * k + dy), 'block': None, 'corner': None}
        at = e['at']
        if isinstance(at, list) and len(at) == 3:
            point.update(name=f'({", ".join(f"{v:g}" for v in at)})', world=tuple(float(v) for v in at))
        else:
            bid, _, key = str(at).rpartition('.')
            block = by_id.get(bid)
            if block is None:
                raise ValueError(f'{where}: no block {bid!r} in "{at}" (blocks: {", ".join(by_id) or "none"}; '
                                 'write "<block id>.<corner>")')
            down = re.fullmatch(r'(front|back)_(left|right)_down(\d+)', key)
            if down and block['type'] == 'rc_building':       # floor lines: what a close-up can still show
                par, floor = block['params'], int(down[3])
                if floor >= par['storeys']:
                    raise ValueError(f'{where}: "{at}" - {bid} has {par["storeys"]} storeys, use down0..down{par["storeys"] - 1}')
                lo, hi = blocks.solid_box(block['type'], par)
                part = (blocks.rc_height(par) - floor * par['storey_h']) / (hi[2] - lo[2])
                corner = (int(down[2] == 'right'), int(down[1] == 'back'), part)
                world = tuple(block['at'][a] + lo[a] + (hi[a] - lo[a]) * corner[a] for a in range(3))
                point.update(block=bid, corner=corner)
            elif key in CORNERS:
                lo, hi = blocks.solid_box(block['type'], block['params'])
                world = tuple(block['at'][a] + lo[a] + (hi[a] - lo[a]) * CORNERS[key][a] for a in range(3))
                point.update(block=bid, corner=CORNERS[key])
            elif key in block['anchors']:
                world = tuple(block['anchors'][key])
            else:
                raise ValueError(f'{where}: unknown corner {key!r}; use one of {", ".join(CORNERS)}'
                                 f' or an anchor: {", ".join(block["anchors"]) or "none"}')
            point.update(name=str(at), world=world)
        out.append(point)
    if len(out) < MIN_POINTS:
        raise ValueError(f'points {shot_id}: {len(out)} points, need at least {MIN_POINTS} (8+ is better)')
    return out

# ------------------------------------------------------------------ picture point -> world point
_PLANES = {'left': (0, 0), 'right': (0, 1), 'front': (1, 0), 'back': (1, 1), 'bottom': (2, 0), 'top': (2, 1)}
MARK_GAP = 0.15            # m: a mark placed on a block face sits this far outside it

def _plane(text, resolved_blocks) -> tuple[int, float]:
    """(axis, value) of "z=14" or "<block>.<face>"."""
    m = re.fullmatch(r'([xyz])=(-?\d+(?:\.\d+)?)', text or '')
    if m:
        return 'xyz'.index(m[1]), float(m[2])
    bid, _, face = (text or '').rpartition('.')
    block = next((b for b in resolved_blocks if b['id'] == bid), None)
    if block is None or face not in _PLANES:
        raise ValueError(f'--on {text!r}: write <block>.<face> or x=/y=/z=<metres> (blocks: '
                         f'{", ".join(b["id"] for b in resolved_blocks)}; faces: {", ".join(_PLANES)})')
    axis, side = _PLANES[face]
    return axis, _solid(block)[side][axis] + (MARK_GAP if side else -MARK_GAP)

def unproject(pose, xy, frame_size, axis, value) -> list[float]:
    """World point of frame pixel `xy` on the plane {axis = value}, seen by camera.Pose `pose`."""
    w, h = frame_size
    f = h * pose.lens / camera.SENSOR_H
    a, b = (xy[0] - w / 2) / f, (h * (0.5 + camera.SHIFT_Y) - xy[1]) / f
    ray = [pose.fwd[i] + a * pose.right[i] + b * pose.up[i] for i in range(3)]
    t = (value - pose.loc[axis]) / ray[axis] if abs(ray[axis]) > 0.02 else -1.0
    if t <= 0:
        raise ValueError(f'this camera does not see the plane {"xyz"[axis]}={value:g} there; choose another face')
    return [round(pose.loc[i] + t * ray[i], 2) for i in range(3)]

SNAP_DEG = 10.0            # a drawn arrow or bar this close to a world axis runs along that axis

def _screen(pose, p, frame_size) -> tuple[float, float]:
    w, h = frame_size
    f = h * pose.lens / camera.SENSOR_H
    d = camera.sub(p, pose.loc)
    z = max(camera.dot(d, pose.fwd), 1e-3)
    return w / 2 + f * camera.dot(d, pose.right) / z, h * (0.5 + camera.SHIFT_Y) - f * camera.dot(d, pose.up) / z

def snap_to_axis(pose, tail, xy_head, frame_size) -> tuple[str, float, list[float]] | None:
    """(axis, degrees off, head) when the mark tail -> xy_head is drawn along a world axis, else None.

    Arrows and struts are parallel to an axis far more often than they lie flat on a block face, and a head
    solved on a face that is parallel to the wrong axis runs metres into the picture.
    """
    x0, y0 = _screen(pose, tail, frame_size)
    drawn = math.atan2(xy_head[1] - y0, xy_head[0] - x0)
    best = None
    for axis in range(3):
        step = [tail[i] + (i == axis) for i in range(3)]
        x1, y1 = _screen(pose, step, frame_size)
        if math.hypot(x1 - x0, y1 - y0) < 1.0:
            continue
        off = math.degrees(math.atan2(y1 - y0, x1 - x0) - drawn) % 180.0
        off = min(off, 180.0 - off)
        if best is None or off < best[0]:
            best = (off, axis)
    if best is None or best[0] > SNAP_DEG:
        return None
    off, axis = best
    w, h = frame_size
    f = h * pose.lens / camera.SENSOR_H
    a, b = (xy_head[0] - w / 2) / f, (h * (0.5 + camera.SHIFT_Y) - xy_head[1]) / f
    ray = [pose.fwd[i] + a * pose.right[i] + b * pose.up[i] for i in range(3)]
    gap = camera.sub(tail, pose.loc)
    rr, er = camera.dot(ray, ray), ray[axis]
    if rr - er * er < 1e-6:
        return None
    t = (er * camera.dot(ray, gap) - rr * gap[axis]) / (rr - er * er)
    head = [round(tail[i] + t * (i == axis), 2) for i in range(3)]
    return 'xyz'[axis], off, head

def locate(project: Path, shot_id: str, plane: str, spots: list[str], refs_dir: Path | None = None) -> list[str]:
    """`ref-points --locate`: where marks drawn on a reference (arrows, bars, cracks) go in the world."""
    from PIL import Image
    from . import ref_diff

    project = Path(project).resolve()
    refs_dir = Path(refs_dir).resolve() if refs_dir else project / 'assets' / 'refs'
    compiled = compiler.compile_project(project, with_plates=False)
    pairs, _ = ref_diff._resolve_pairs(compiled['render']['shots'], refs_dir, {})
    ref = next((r for s, r in pairs if s['id'] == shot_id), None)
    if ref is None:
        raise ValueError(f'--locate {shot_id}: no reference image for that shot in {refs_dir}')
    shots = compiler.Film(compiler.read(project), compiler.timing.load_words(project)).shots
    shot = next(s for s in shots if s['id'] == shot_id)
    pose = camera.shot_pose(shot, ref_diff._ref_frame(shot)[0])
    frame_size = tuple(compiled['meta']['size'])
    with Image.open(ref) as image:
        iw, ih = image.size
    k, dx, dy = letterbox((iw, ih), frame_size)
    axis, value = _plane(plane, compiled['render']['blocks'])
    world, pixels = [], []
    for spot in spots or []:
        try:
            u, v = (float(x) for x in spot.split(','))
        except ValueError:
            raise ValueError(f'--at {spot!r}: write u,v as fractions of the reference image, e.g. 0.31,0.46') from None
        pixels.append((u * iw * k + dx, v * ih * k + dy))
        world.append(unproject(pose, pixels[-1], frame_size, axis, value))
    if len(world) < 2:
        raise ValueError('--at: give at least two spots (arrow: tail head; bar or crack: its points in order)')
    note = []
    if len(world) == 2:
        snapped = snap_to_axis(pose, world[0], pixels[1], frame_size)
        if snapped:
            world[1] = snapped[2]
            note = [f'  runs along the {snapped[0]} axis (drawn {snapped[1]:.0f} deg off it); the head was put on that axis']
        else:
            note = [f'  parallel to no world axis: kept flat on {plane}']
    if abs(camera.dot(camera.sub(world[0], pose.loc), [i == axis for i in range(3)])) < 0.25 * math.dist(world[0], pose.loc):
        note.append(f'  warning: {plane} is seen almost edge-on here, so depth on it is unreliable; '
                    'z=<height> or a face turned to the camera is safer')
    name = f'mark_{shot_id}_{sum(1 for _ in compiled["render"]["blocks"])}'
    block = {'id': name, 'type': 'force_arrow', 'shots': [shot_id],
             'params': {'a': world[0], 'b': world[1], 'role': 'load', 'thickness': 1.5}}
    if len(world) > 2:
        block = {'id': name, 'type': 'tube_path', 'shots': [shot_id],
                 'params': {'points': world, 'role': 'compression', 'radius': 0.06}}     # head: curved arrow
    lines = [f'{shot_id} on {plane} ({"xyz"[axis]} = {value:g}):']
    lines += [f'  {s} -> {p}' for s, p in zip(spots, world)] + note
    lines += ['add to world.blocks in film.json (screen position is exact for this shot):', f'  {json.dumps(block)}',
              '"role" sets the colour: tension blue, compression red, load orange, restraint teal.',
              'hidden behind a block in the render? run again with --on a nearer face.']
    if len(world) > 2:
        lines.append('a curved arrow: add "head": true and a bigger "radius" (0.2); a crack: radius 0.06')
    if len(world) == 2:
        lines.append('a bar or strut instead of an arrow: "type": "tube_path", "params": '
                     f'{{"points": {json.dumps(world)}, "role": "restraint", "radius": 0.08}}')
    return lines

# ------------------------------------------------------------------ solver
def project(pose: dict, world, frame_size):
    """(N, 2) frame pixels and (N,) depths of world points for pose {az, el, lens, loc}."""
    import numpy as np
    w, h = frame_size
    right, up, fwd = (np.array(v) for v in camera.basis(pose['az'], pose['el']))
    d = np.asarray(world, dtype=float) - np.asarray(pose['loc'])
    z = d @ fwd
    f = h * pose['lens'] / camera.SENSOR_H
    safe = np.maximum(z, 1e-3)
    xy = np.stack([w / 2 + f * (d @ right) / safe, h * (0.5 + camera.SHIFT_Y) - f * (d @ up) / safe], 1)
    return xy, z

def _lm(fn, x, iterations):
    import numpy as np
    r = fn(x)
    cost, lam = r @ r, 1e-3
    for _ in range(iterations):
        jac = np.empty((len(r), len(x)))
        for j in range(len(x)):
            step = np.zeros(len(x))
            step[j] = 1e-5
            jac[:, j] = (fn(x + step) - r) / 1e-5
        a, g = jac.T @ jac, jac.T @ r
        while lam < 1e9:
            move = np.linalg.solve(a + lam * np.diag(np.diag(a) + 1e-9), -g)
            r2 = fn(x + move)
            c2 = r2 @ r2
            if c2 < cost:
                done = cost - c2 < 1e-9 * (cost + 1e-12)
                x, r, cost, lam = x + move, r2, c2, max(lam / 8, 1e-7)
                if done:
                    return x, cost
                break
            lam *= 8
        else:
            break
    return x, cost

def _solid(b):
    """World box of the visible volume of a resolved block."""
    lo, hi = blocks.solid_box(b['type'], b['params'])
    return [b['at'][i] + lo[i] for i in range(3)], [b['at'][i] + hi[i] for i in range(3)]

def _supporter(b, resolved_blocks):
    """The block this one stands on (its base is on that top), else None."""
    lo, hi = _solid(b)
    cx, cy = (lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2
    for other in resolved_blocks:
        a, c = _solid(other)
        if other['id'] != b['id'] and abs(c[2] - lo[2]) < 0.75 and a[0] <= cx <= c[0] and a[1] <= cy <= c[1]:
            return other['id']
    return None

def _size_variables(points, resolved_blocks, heights=None):
    """(unknowns per marked block, scale block, warnings, blocks whose marks cannot be used).

    Only what the picture can determine is solved.  Width needs a left and a right mark, depth a front and a
    back mark.  Height needs a base and a top mark; with one level only, that level's height must be known
    (ground, the top of a plinth, or the block it stands on), else the block could be at any depth: it is
    left untouched and the warning says which mark to add.  A picture has no size of its own, so one block
    (the first of `heights`, else the best marked one) keeps its position and height and sets the scale.
    """
    heights = heights or {}
    by_id = {b['id']: b for b in resolved_blocks}
    seen = {}
    for p in points:
        if p['block'] and by_id[p['block']]['type'] in blocks.SIZEABLE:
            s = seen.setdefault(p['block'], (set(), set(), set(), []))
            for axis in range(3):
                s[axis].add(p['corner'][axis])
            s[3].append(p)
    for bid in heights:
        if bid not in seen:
            raise ValueError(f'--height {bid}: mark corners of that block first (marked: {", ".join(seen) or "none"})')
    if not seen:
        return {}, None, [], set()
    keep = next(iter(heights)) if heights else max(seen, key=lambda b: ({0, 1} <= seen[b][2], len(seen[b][3])))
    out, warnings, unused = {}, [], set()
    for bid in sorted(seen, key=lambda b: _solid(by_id[b])[0][2]):           # supports before what they carry
        ix, iy, iz, _ = seen[bid]
        b = by_id[bid]
        lo, hi = _solid(b)
        value = [(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, lo[2], hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]]
        if bid in heights:
            value[5] = float(heights[bid])
        support = _supporter(b, resolved_blocks)
        mode = 'hang' if hi[2] <= 0.01 else 'ground' if lo[2] <= 0.01 else 'stacked' if support else 'free'
        if mode == 'stacked' and support in unused:
            mode = 'free'
        both = {0, 1} <= iz
        if bid != keep and not both and bid not in heights:
            if not ((mode == 'ground' and 0 in iz) or (mode == 'hang' and 1 in iz) or mode == 'stacked'):
                unused.add(bid)
                warnings.append(f'{bid}: NOT solved and its marks ignored - from one level alone it could be at any '
                                f'depth. Also mark a {"base" if 1 in iz else "top"} corner of it, or add '
                                f'--height {bid}=<metres>')
                continue
            warnings.append(f'{bid}: height kept at {value[5]:.1f} m (mark a base and a top corner to solve it)')
        free = [True, True, mode == 'free', True, True, both and bid not in heights]
        for axis, sides, label, ask in ((3, ix, 'width', 'a left and a right corner'),
                                        (4, iy, 'depth', 'a front and a back corner')):
            if not {0, 1} <= sides:
                free[axis] = False
                warnings.append(f'{bid}: {label} kept as it is (to solve it mark {ask} of {bid})')
        if bid == keep:
            free[0] = free[1] = free[2] = free[5] = False
        sigma = [3.0, 3.0, 1.0] + [0.35 * v + 0.5 for v in value[3:]]
        out[bid] = {'value': value, 'sigma': sigma, 'free': free, 'mode': mode, 'support': support,
                    'top': hi[2], 'gap': lo[2] - _solid(by_id[support])[1][2] if support else 0.0}
    return out, keep, warnings, unused

def solve(points: list[dict], frame_size, resolved_blocks=(), sizes=False, start=None, heights=None) -> dict:
    """Best {az, el, lens, loc, rms, errors, boxes} for the marked points.

    With sizes=True the marked blocks' position and size are unknowns too (see _size_variables).
    """
    import numpy as np
    w, h = frame_size
    variables, keep, notes, unused = (_size_variables(points, resolved_blocks, heights) if sizes
                                      else ({}, None, [], set()))
    points = [p for p in points if p['block'] not in unused]
    if len(points) < MIN_POINTS:
        raise ValueError('not enough usable marks: ' + '; '.join(notes))
    target = np.array([p['target'] for p in points])
    tops = {b['id']: _solid(b)[1][2] for b in resolved_blocks}
    free = [(bid, i) for bid, v in variables.items() for i in range(6) if v['free'][i]]
    base_world = np.array([p['world'] for p in points], dtype=float)

    def boxes_of(extra):
        boxes = {bid: list(v['value']) for bid, v in variables.items()}
        for (bid, i), value in zip(free, extra):
            boxes[bid][i] = value
        done = set()

        def settle(bid):                       # base height: fixed, hanging below its top, or on the supporter
            if bid in done:
                return
            done.add(bid)
            v, box = variables[bid], boxes[bid]
            if v['mode'] == 'hang':
                box[2] = v['top'] - box[5]
            elif v['mode'] == 'stacked':
                under = v['support']
                if under in boxes:
                    settle(under)
                    box[2] = boxes[under][2] + boxes[under][5] + v['gap']
                else:
                    box[2] = tops[under] + v['gap']

        for bid in boxes:
            settle(bid)
        return boxes

    def world_of(extra):
        if not variables:
            return base_world
        boxes, world = boxes_of(extra), base_world.copy()
        for n, p in enumerate(points):
            if p['block'] in boxes:
                cx, cy, z0, bw, bd, bh = boxes[p['block']]
                ix, iy, iz = p['corner']
                world[n] = (cx + (ix - .5) * bw, cy + (iy - .5) * bd, z0 + iz * bh)
        return world

    def pose_of(x):
        return {'az': x[0], 'el': max(-45.0, min(camera.MAX_ELEVATION, x[1])),
                'lens': math.exp(max(2.7, min(6.2, x[2]))), 'loc': x[3:6]}

    def residual(x):
        xy, depth = project(pose_of(x), world_of(x[6:]), frame_size)
        prior = [(x[6 + n] - variables[bid]['value'][i]) / variables[bid]['sigma'][i] * 3.0
                 for n, (bid, i) in enumerate(free)]
        weak = [(x[2] - math.log(90)) * 6.0, max(0.0, x[1] - camera.MAX_ELEVATION) * 50,
                max(0.0, -45.0 - x[1]) * 50]
        return np.concatenate([(xy - target).ravel(), np.maximum(0.5 - depth, 0) * 1000, prior, weak])

    initial = [variables[bid]['value'][i] for bid, i in free]

    def guess(az, el, lens):
        """Camera that puts the points' centre and spread where the picture has them."""
        right, up, fwd = (np.array(v) for v in camera.basis(az, el))
        centre = base_world.mean(0)
        rel = base_world - centre
        spread = math.hypot((rel @ right).std(), (rel @ up).std())
        f = h * lens / camera.SENSOR_H
        dist = f * spread / max(math.hypot(*target.std(0)), 1.0)
        mx, my = target.mean(0)
        loc = centre - fwd * dist - right * (mx - w / 2) * dist / f - up * (h * (.5 + camera.SHIFT_Y) - my) * dist / f
        return np.array([az, el, math.log(lens), *loc, *initial])

    if start is None:
        tries = [_lm(residual, guess(az, el, lens), 20)
                 for az in range(-180, 180, 30) for el in (8, 30, 60) for lens in (60, 120)]
    else:
        tries = [(np.array([start['az'], start['el'], math.log(start['lens']), *start['loc'], *initial]), 0)]
        tries[0] = _lm(residual, tries[0][0], 40)
    tries.sort(key=lambda t: t[1])
    x, _ = _lm(residual, tries[0][0], 120)
    pose = pose_of(x)
    world = world_of(x[6:])
    xy, _ = project(pose, world, frame_size)
    errors = xy - target
    scale = 1080 / w
    out = {'az': float((pose['az'] + 180) % 360 - 180), 'el': float(pose['el']), 'lens': float(pose['lens']),
           'loc': [float(v) for v in pose['loc']],
           'rms': float(math.sqrt((errors ** 2).sum(1).mean())) * scale,
           'errors': [{'name': p['name'], 'px': float(math.hypot(*e)) * scale, 'dx': float(e[0]) * scale,
                       'dy': float(e[1]) * scale} for p, e in zip(points, errors)],
           'world': [[float(v) for v in row] for row in world],
           'boxes': {}, 'warnings': notes, 'scale_block': keep, 'points': points}
    solved = boxes_of(x[6:])
    anchor = max(solved, key=lambda b: solved[b][3] * solved[b][4], default=None)     # plinth, else largest
    shift = [variables[anchor]['value'][i] - solved[anchor][i] for i in (0, 1)] if anchor else [0.0, 0.0]
    out['loc'] = [out['loc'][0] + shift[0], out['loc'][1] + shift[1], out['loc'][2]]
    out['world'] = [[p[0] + shift[0], p[1] + shift[1], p[2]] for p in out['world']]
    for bid, v in solved.items():
        cx, cy, z0, bw, bd, bh = v
        cx, cy = cx + shift[0], cy + shift[1]
        out['boxes'][bid] = ((cx - bw / 2, cy - bd / 2, z0), (cx + bw / 2, cy + bd / 2, z0 + bh))
    sv = np.linalg.svd(base_world - base_world.mean(0), compute_uv=False)
    if sv[-1] < 0.03 * sv[0]:
        out['warnings'].append('all points lie on one flat plane: add corners at another depth (a side or back '
                               'corner), otherwise the lens is only a guess')
    return out

def suspect(points, fit, frame_size) -> str | None:
    """The one point whose removal explains most of the error (a wrong click or a wrong name), if any."""
    if fit['rms'] <= GOOD_RMS or len(points) <= MIN_POINTS + 1:
        return None
    placed = [dict(p, world=tuple(w)) for p, w in zip(points, fit['world'])]
    best = min(((solve(placed[:i] + placed[i + 1:], frame_size, start=fit)['rms'], p['name'])
                for i, p in enumerate(placed)))
    return best[1] if best[0] < 0.4 * fit['rms'] else None

def unsound(fit: dict) -> str | None:
    """Why this camera must not be written, else None.

    An implausible lens is always a wrong solve (marks on one plane, or a swapped corner). A large miss is
    only blamed on the camera when there are too few marks to tell it from a wrong model.
    """
    n = len(fit['errors'])
    if not SOUND_LENS[0] <= fit['lens'] <= SOUND_LENS[1]:
        return (f'lens {fit["lens"]:.0f} mm is implausible ({n} points) - mark spots on two different sides '
                'of a block, at two depths, and check the corner names')
    if n < SOUND_POINTS and fit['rms'] > GOOD_RMS:
        return f'error {fit["rms"]:.0f} px with only {n} points - mark {SOUND_POINTS}+ spots'
    return None

def advice(error: dict) -> str:
    """Where the model's point lands relative to the marked spot, in words."""
    sides = [f'{abs(error[k]):.0f} px {a if error[k] > 0 else b}'
             for k, a, b in (('dx', 'right', 'left'), ('dy', 'low', 'high')) if abs(error[k]) >= 3]
    return f'{error["name"]}: model is {" and ".join(sides) or "on the spot"}'

# ------------------------------------------------------------------ engine camera
def to_shot(shot_points, fit: dict) -> dict:
    """{az, el, lens, frame} whose solved-and-reframed camera is exactly the fitted one."""
    points = [tuple(p) for p in shot_points]
    az, el = round(fit['az'], 2), round(fit['el'], 2)
    right, up, fwd = camera.basis(az, el)
    centre, _ = camera.sphere(points)
    want = camera.dot(camera.sub(centre, fit['loc']), fwd)
    lo, hi = 1.0, 20000.0
    for _ in range(60):        # the solved camera moves back as its lens grows: find the one at this depth
        mid = math.sqrt(lo * hi)
        if camera.dot(camera.sub(centre, camera.solve(points, az, el, mid).loc), fwd) < want:
            lo = mid
        else:
            hi = mid
    lens = round(lo, 2)
    base = camera.solve(points, az, el, lens)
    delta = camera.sub(fit['loc'], base.loc)
    height = camera.dot(camera.sub(centre, base.loc), fwd) * camera.SENSOR_H / fit['lens']
    raw = (fit['lens'] / lens, -camera.dot(delta, right) / (height * camera.ASPECT), camera.dot(delta, up) / height)
    frame = [round(max(a, min(b, v)), 4) for v, (a, b) in zip(raw, camera.FRAME_LIMITS)]
    return {'az': az, 'el': el, 'lens': lens, 'frame': frame, 'exact': True,
            'clipped': any(abs(v - f) > 1e-3 for v, f in zip(raw, frame))}

def place_shot(shot_points, fit: dict) -> tuple[dict, list | None]:
    """(shot camera, target box to use instead or None).

    A close-up cannot be framed around a large target (shot.frame has limits); the box of the marked
    points can, so no agent has to invent a small target by hand.
    """
    cam = to_shot(shot_points, fit)
    if not cam['clipped']:
        return cam, None
    world = fit['world']
    lo = [round(min(p[i] for p in world) - 0.25, 2) for i in range(3)]
    hi = [round(max(p[i] for p in world) + 0.25, 2) for i in range(3)]
    near = to_shot([(x, y, z) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])], fit)
    return (near, [[lo, hi]]) if not near['clipped'] else (cam, None)

def retarget(project: Path, boxes: dict) -> None:
    """Give these shots explicit target boxes in film.json."""
    path = project / 'film.json'
    film = json.loads(path.read_text(encoding='utf-8'))
    for raw in film['shots']:
        if raw['id'] in boxes:
            raw.pop('target', None)
            raw['boxes'] = boxes[raw['id']]
    path.write_text(json.dumps(film, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')

def shot_fit(compiled: dict, shot_id: str, ref_path, entries) -> dict:
    """The camera of one marked reference, plus how well the model's geometry agrees with the marks."""
    from PIL import Image
    frame_size = tuple(compiled['meta']['size'])
    shot = next(s for s in compiled['render']['shots'] if s['id'] == shot_id)
    with Image.open(ref_path) as image:
        size = image.size
    points = resolve_points(entries, compiled['render']['blocks'], size, frame_size, shot_id)
    fit = solve(points, frame_size, compiled['render']['blocks'])
    misses = []
    if fit['rms'] > GOOD_RMS:
        wrong = suspect(points, fit, frame_size)
        misses = ([f're-check {wrong} (spot or corner name)'] if wrong else []) + \
            [advice(e) for e in sorted(fit['errors'], key=lambda e: -e['px'])[:3]]
    camera_of_shot, box = place_shot(shot['points'], fit)
    bad = unsound(fit) or ('this framing is outside the engine limits' if camera_of_shot['clipped'] else None)
    if bad:
        misses.insert(0, bad)
    camera_of_shot.pop('clipped')
    return {**camera_of_shot, 'method': 'points', 'rms_px': round(fit['rms'], 1), 'misses': misses,
            'usable': not bad, 'boxes': box}

# ------------------------------------------------------------------ pictures the agent reads
def canvas(ref_path, frame_size):
    """The reference on the render frame."""
    from PIL import Image
    from . import ref_diff
    return ref_diff._fit(Image.open(ref_path).convert('RGB'), tuple(frame_size))

def grid_image(ref_path):
    """The reference with a labelled 0.1 grid, to read "ref" coordinates from."""
    from PIL import Image, ImageDraw
    im = Image.open(ref_path).convert('RGB')
    k = 1400 / max(im.size)
    im = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
    draw = ImageDraw.Draw(im, 'RGBA')
    for i in range(1, 20):
        t = i / 20
        major = i % 2 == 0
        colour = (255, 0, 160, 170 if major else 70)
        draw.line([(t * im.width, 0), (t * im.width, im.height)], fill=colour)
        draw.line([(0, t * im.height), (im.width, t * im.height)], fill=colour)
        if major:
            for xy in ((t * im.width + 2, 2), (2, t * im.height + 1)):
                draw.rectangle([xy, (xy[0] + 20, xy[1] + 11)], fill=(255, 255, 255, 220))
                draw.text(xy, f'{t:.1f}', fill=(150, 0, 90))
    return im

def overlay_image(ref_path, fit, points, resolved_blocks, frame_size):
    """Model boxes (coloured wires) and marked vs model points drawn over the reference."""
    from PIL import ImageDraw
    im = canvas(ref_path, frame_size)
    draw = ImageDraw.Draw(im)
    colours = ((0, 190, 255), (255, 140, 0), (0, 200, 90), (220, 0, 220), (250, 210, 0))
    for n, b in enumerate(resolved_blocks):
        if b['id'] in fit['boxes']:
            lo, hi = fit['boxes'][b['id']]
        else:
            lo, hi = blocks.solid_box(b['type'], b['params'])
            lo, hi = [b['at'][i] + lo[i] for i in range(3)], [b['at'][i] + hi[i] for i in range(3)]
        corner = [(x, y, z) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
        xy, depth = project(fit, corner, frame_size)
        if (depth <= 0).any():
            continue
        colour = colours[n % len(colours)]
        for i in range(8):
            for bit in (1, 2, 4):
                if i < i ^ bit:
                    draw.line([tuple(xy[i]), tuple(xy[i ^ bit])], fill=colour, width=3)
        draw.text(tuple(xy[1] + (4, -14)), b['id'], fill=colour)
    model, _ = project(fit, fit['world'], frame_size)
    for p, (x, y) in zip(points, model):
        tx, ty = p['target']
        draw.ellipse([tx - 7, ty - 7, tx + 7, ty + 7], outline=(255, 255, 255), width=3)
        draw.line([(tx, ty), (x, y)], fill=(255, 0, 0), width=3)
        draw.line([(x - 6, y - 6), (x + 6, y + 6)], fill=(255, 0, 0), width=3)
        draw.line([(x - 6, y + 6), (x + 6, y - 6)], fill=(255, 0, 0), width=3)
    return im

def unwrap_image(ref_path, fit, block, face, frame_size, px_per_m=60):
    """One face of a block, cut out of the reference and flattened: floors and bays can be counted and
    measured in metres.  Black lines = metres; red lines = the model's current storey lines."""
    import numpy as np
    from PIL import Image, ImageDraw
    if face not in FACES:
        raise ValueError(f'unknown face {face!r}: use one of {", ".join(FACES)}')
    if block['id'] in fit['boxes']:
        lo, hi = fit['boxes'][block['id']]
    else:
        lo, hi = blocks.solid_box(block['type'], block['params'])
        lo, hi = [block['at'][i] + lo[i] for i in range(3)], [block['at'][i] + hi[i] for i in range(3)]
    x0, y0, z0, x1, y1, z1 = *lo, *hi
    tl, tr, bl, normal = {                      # as seen from outside that face
        'front': ((x0, y0, z1), (x1, y0, z1), (x0, y0, z0), (0, -1, 0)),
        'back': ((x1, y1, z1), (x0, y1, z1), (x1, y1, z0), (0, 1, 0)),
        'right': ((x1, y0, z1), (x1, y1, z1), (x1, y0, z0), (1, 0, 0)),
        'left': ((x0, y1, z1), (x0, y0, z1), (x0, y1, z0), (-1, 0, 0)),
        'top': ((x0, y1, z1), (x1, y1, z1), (x0, y0, z1), (0, 0, 1)),
    }[face]
    br = tuple(tr[i] + bl[i] - tl[i] for i in range(3))
    if sum(normal[i] * (fit['loc'][i] - (tl[i] + br[i]) / 2) for i in range(3)) <= 0:
        raise ValueError(f'the {face} face of {block["id"]} is not visible in this reference')
    wm, hm = math.dist(tl, tr), math.dist(tl, bl)
    px_per_m = min(px_per_m, 1400 / max(wm, hm))
    size = (max(2, round(wm * px_per_m)), max(2, round(hm * px_per_m)))
    source, _ = project(fit, [tl, tr, br, bl], frame_size)
    rows, rhs = [], []
    for (u, v), (x, y) in zip(((0, 0), (size[0], 0), size, (0, size[1])), source):
        rows += [[u, v, 1, 0, 0, 0, -x * u, -x * v], [0, 0, 0, u, v, 1, -y * u, -y * v]]
        rhs += [x, y]
    coefficients = np.linalg.solve(np.array(rows, float), np.array(rhs, float))
    im = canvas(ref_path, frame_size).transform(size, Image.PERSPECTIVE, tuple(coefficients), Image.BICUBIC,
                                               fillcolor=(255, 0, 255))
    pad = 34
    out = Image.new('RGB', (size[0] + pad * 2, size[1] + pad * 2), 'white')
    out.paste(im, (pad, pad))
    draw = ImageDraw.Draw(out)
    step = 1 if max(wm, hm) <= 24 else 2
    for m in range(0, int(wm) + 1, step):
        x = pad + m * px_per_m
        draw.line([(x, pad - 8), (x, pad + 6)], fill=(0, 0, 0), width=2)
        draw.line([(x, pad + size[1] - 6), (x, pad + size[1] + 8)], fill=(0, 0, 0), width=2)
        draw.text((x - 3, pad - 22), str(m), fill=(0, 0, 0))
    for m in range(0, int(hm) + 1, step):
        y = pad + size[1] - m * px_per_m
        draw.line([(pad - 8, y), (pad + 6, y)], fill=(0, 0, 0), width=2)
        draw.text((6, y - 6), str(m), fill=(0, 0, 0))
    if block['type'] == 'rc_building' and face != 'top':
        sh = block['params']['storey_h'] if block['id'] not in fit['boxes'] else (
            (hm - (0.38 if block['params']['roof'] else 0)) / block['params']['storeys'])
        for s in range(1, int(block['params']['storeys']) + 1):
            y = pad + size[1] - s * sh * px_per_m
            draw.line([(pad, y), (pad + size[0], y)], fill=(230, 30, 30), width=1)
            draw.text((pad + size[0] + 3, y - 6), f's{s}', fill=(200, 0, 0))
    return out

# ------------------------------------------------------------------ the command
# ------------------------------------------------------------------ look (light and backdrop from the picture)
_FACE_NORMALS = {'front': (0.0, 0), 'right': (90.0, 1), 'back': (180.0, 2), 'left': (-90.0, 3)}

def _wrap(deg: float) -> float:
    return (deg + 180) % 360 - 180

def _face_corners(lo, hi, face):
    x0, y0, z0 = lo
    x1, y1, z1 = hi
    a, b = {'front': ((x0, y0), (x1, y0)), 'right': ((x1, y0), (x1, y1)),
            'back': ((x1, y1), (x0, y1)), 'left': ((x0, y1), (x0, y0))}[face]
    return [(a[0], a[1], z0), (b[0], b[1], z0), (b[0], b[1], z1), (a[0], a[1], z1)]

def read_backdrop(ref_path) -> dict:
    """Plain backdrop colour of the top and bottom edge of the reference; an edge covered by the model is skipped."""
    import numpy as np
    from PIL import Image
    with Image.open(ref_path) as image:
        px = np.asarray(image.convert('RGB'), dtype=float)
    band = max(4, px.shape[0] // 30)
    out = {}
    for key, part in (('top', px[:band]), ('bottom', px[-band:])):
        part = part.reshape(-1, 3)
        mid = np.median(part, axis=0)
        calm = (np.abs(part - mid).max(axis=1) < 16).mean()
        if calm > 0.75 and mid.mean() > 120:
            out[key] = '#%02x%02x%02x' % tuple(int(round(v)) for v in mid)
    return out

def read_light(ref_path, fit, resolved_blocks, frame_size) -> tuple[dict | None, str]:
    """Light direction from the brightness of two visible faces of the largest plain box (plinth first)."""
    import numpy as np
    from PIL import Image, ImageDraw
    pixels = np.asarray(canvas(ref_path, frame_size).convert('L'), dtype=float)
    w, h = frame_size
    kinds = ('plinth', 'primitive', 'penthouse', 'rc_building')
    for block in sorted((b for b in resolved_blocks if b['type'] in kinds),
                        key=lambda b: (kinds.index(b['type']), b['id'])):
        lo, hi = _solid(block)
        seen = []
        for face, (normal, _) in _FACE_NORMALS.items():
            if abs(_wrap(fit['az'] - normal)) >= 84:
                continue
            xy, depth = project(fit, _face_corners(lo, hi, face), frame_size)
            if depth.min() <= 0:
                continue
            centre = xy.mean(axis=0)
            poly = [tuple(centre + (p - centre) * 0.86) for p in xy]
            mask = Image.new('1', (w, h), 0)
            ImageDraw.Draw(mask).polygon(poly, fill=1)
            values = pixels[np.asarray(mask)]
            if values.size >= w * h * 0.0015:
                seen.append((float(np.percentile(values, 70)), normal, face))
        if len(seen) < 2:
            continue
        seen.sort(reverse=True)
        (bright, b_normal, b_face), (dim, d_normal, d_face) = seen[0], seen[-1]
        if bright < dim * 1.07:
            continue
        azimuth = _wrap(b_normal - _wrap(d_normal - b_normal) * 0.5)
        offset = max(-80.0, min(80.0, _wrap(azimuth - fit['az'])))      # a studio key light is never behind
        azimuth = _wrap(fit['az'] + offset)
        why = f'{block["id"]}: {b_face} face is {bright / max(dim, 1):.2f}x brighter than {d_face} face'
        return {'azimuth': round(azimuth), 'elevation': 45}, why
    return None, 'no box shows two faces of clearly different brightness'

def apply_look(project: Path, ref_path, fit, resolved_blocks, frame_size) -> list[str]:
    """Write style.light / style.backdrop read from the reference. Values already in film.json are kept."""
    film = json.loads((project / 'film.json').read_text(encoding='utf-8'))
    style = film.get('style') or {}
    lines = []
    if 'backdrop' not in style:
        backdrop = read_backdrop(ref_path)
        if backdrop:
            style['backdrop'] = backdrop
            lines.append(f'  backdrop colours {backdrop} -> style.backdrop')
    if 'light' not in style:
        light, why = read_light(ref_path, fit, resolved_blocks, frame_size)
        if light:
            style['light'] = light
            lines.append(f'  light azimuth {light["azimuth"]} -> style.light ({why})')
        else:
            lines.append(f'  light direction not read: {why}')
    if lines:
        film['style'] = style
        (project / 'film.json').write_text(json.dumps(film, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    return lines

def _template(resolved_blocks, shot_ids) -> dict:
    ids = [b['id'] for b in resolved_blocks] or ['BLOCK']
    return {'_how': f'For every shot list 8+ spots you can see: "at" = "<block>.<corner>" and "ref" = [u, v] '
                    f'read from grid_<shot>.jpg. Blocks: {", ".join(ids)}. Corners: {", ".join(CORNERS)} '
                    '(front = the side facing az 0, left = its left). Use both top and base corners and two '
                    'different depths. Close-up where no block corner is in view: "<building>.front_right_down2" '
                    '= that corner at the floor line 2 storeys below the roof deck (down0 = the deck).',
            **{sid: [] for sid in shot_ids}}

def _size_changes(film: dict, boxes: dict, resolved_blocks) -> list[str]:
    """Write solved boxes into `film` (in place); blocks standing on a resized one move with it."""
    by_id = {b['id']: b for b in resolved_blocks}
    entries = {e['id']: e for e in film['world']['blocks']}
    changes = []
    for bid, box in boxes.items():
        block = by_id[bid]
        at, params = blocks.place_box(block['type'], block['params'], box)
        if max(abs(a - b) for a, b in zip(at, block['at'])) > 0.03:
            changes.append(f'{bid}: at {[round(v, 2) for v in block["at"]]} -> {at}')
            entries[bid]['at'] = at
        for key, value in params.items():
            old = block['params'][key]
            diff = max(abs(a - b) for a, b in zip(value, old)) if isinstance(value, list) else abs(value - old)
            if diff > 0.03:
                changes.append(f'{bid}: {key} {old} -> {value}')
                entries[bid].setdefault('params', {})[key] = value
    for block in resolved_blocks:
        under = _supporter(block, resolved_blocks)
        if block['id'] in boxes or under not in boxes:
            continue
        lo, hi = _solid(by_id[under])
        new_lo, new_hi = boxes[under]
        move = [(new_lo[i] + new_hi[i] - lo[i] - hi[i]) / 2 for i in (0, 1)] + [new_hi[2] - hi[2]]
        if max(map(abs, move)) > 0.03:
            entries[block['id']]['at'] = [round(a + m, 2) for a, m in zip(block['at'], move)]
            changes.append(f'{block["id"]}: moved with {under} -> at {entries[block["id"]]["at"]}')
    # a solved plinth may reach below the studio floor (doctor G04): lift the whole world, shapes unchanged
    bottoms = [box[0][2] for box in boxes.values()]
    bottoms += [_solid(b)[0][2] for b in resolved_blocks if b['id'] not in boxes and b['type'] == 'plinth']
    lift = round(FLOOR_Z - min(bottoms, default=0.0), 2)
    if lift > 0.01:
        for block in resolved_blocks:
            if block['type'] != 'ground':
                at = list(entries[block['id']].get('at', block['at']))
                entries[block['id']]['at'] = [at[0], at[1], round(at[2] + lift, 2)]
        changes.append(f'all blocks lifted {lift} m so that nothing is below the studio floor')
    return changes

def run(project: Path, refs_dir: Path | None = None, out_dir: Path | None = None, sizes: str | None = None,
        apply: bool = False, unwrap: list[str] | None = None, height: str | None = None) -> dict:
    """The `ref-points` command. Returns {status: NEEDS_POINTS | FIT | CHECK, lines, files}."""
    from PIL import Image
    from . import ref_diff

    project = Path(project).resolve()
    refs_dir = Path(refs_dir).resolve() if refs_dir else project / 'assets' / 'refs'
    out = Path(out_dir).resolve() if out_dir else project / 'build' / 'ref_points'
    out.mkdir(parents=True, exist_ok=True)
    compiled = compiler.compile_project(project, with_plates=False)
    frame_size = tuple(compiled['meta']['size'])
    pairs, _ = ref_diff._resolve_pairs(compiled['render']['shots'], refs_dir, {})
    if not pairs:
        raise ValueError(f'no reference images in {refs_dir}: put them there, named S01.png, S02.png, ...')
    points_path = refs_dir / POINTS_FILE
    marked = load_points(points_path)
    lines, files = [], []
    unknown = [sid for sid in marked if sid not in [s['id'] for s in compiled['render']['shots']]]
    if unknown:
        raise ValueError(f'{points_path}: unknown shot id(s) {", ".join(unknown)}')
    todo = [(shot, ref) for shot, ref in pairs if not marked.get(shot['id'])]
    for shot, ref in todo:
        grid = out / f'grid_{shot["id"]}.jpg'
        grid_image(ref).save(grid, quality=90)
        files.append(str(grid))
    if not points_path.is_file():
        template = _template(compiled['render']['blocks'], [s['id'] for s, _ in pairs])
        points_path.write_text(json.dumps(template, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    ready = [(shot, ref) for shot, ref in pairs if marked.get(shot['id'])]
    if not ready:
        return {'status': 'NEEDS_POINTS', 'files': files, 'lines': [
            f'next: open each grid image, then fill {points_path} (its "_how" line says how) and run again']}

    def prepared(shot, ref, resolved_blocks):
        with Image.open(ref) as image:
            size = image.size
        return resolve_points(marked[shot['id']], resolved_blocks, size, frame_size, shot['id'])

    if height and not sizes:
        raise ValueError('--height only works together with --sizes <shot>')
    heights = {}
    for item in filter(None, (height or '').split(',')):
        bid, _, metres = item.strip().partition('=')
        try:
            heights[bid] = float(metres)
        except ValueError:
            raise ValueError(f'--height {item!r}: write <block id>=<metres>, e.g. tower=14') from None
    if sizes:
        pick = [(s, r) for s, r in ready if s['id'] == sizes]
        if not pick:
            raise ValueError(f'--sizes {sizes}: that shot has no marked points')
        points = prepared(*pick[0], compiled['render']['blocks'])
        fit = solve(points, frame_size, compiled['render']['blocks'], sizes=True, heights=heights)
        film = json.loads((project / 'film.json').read_text(encoding='utf-8'))
        changes = _size_changes(film, fit['boxes'], compiled['render']['blocks'])
        if apply:
            (project / 'film.json').write_text(json.dumps(film, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
            compiled = compiler.compile_project(project, with_plates=False)
        lines.append(f'block sizes from {sizes} ({"written to film.json" if apply else "suggested, add --apply"}):')
        lines += [f'  {c}' for c in changes] or ['  no change needed']
        lines += [f'  warning: {w}' for w in fit['warnings']]
        if fit['scale_block']:
            lo, hi = fit['boxes'][fit['scale_block']]
            lines.append(f'  scale: {fit["scale_block"]} is {hi[2] - lo[2]:.1f} m high (a picture has no size of '
                         f'its own; if you know better add --height {fit["scale_block"]}=<metres>)')

    fits, status = {}, 'FIT'
    resolved_blocks = compiled['render']['blocks']
    shots = {s['id']: s for s in compiled['render']['shots']}
    for shot, ref in ready:
        sid = shot['id']
        preview_sizes = bool(sizes) and sid == sizes and not apply
        points = prepared(shot, ref, resolved_blocks)
        fit = solve(points, frame_size, resolved_blocks, sizes=preview_sizes,
                    heights=heights if preview_sizes else None)
        lines.append(f'{sid}: {len(points)} points, error {fit["rms"]:.1f} px  '
                     f'(az {fit["az"]:.1f}, el {fit["el"]:.1f}, lens {fit["lens"]:.0f})')
        lines += [f'  warning: {w}' for w in fit['warnings']]
        if fit['rms'] > GOOD_RMS:
            status = 'CHECK'
            wrong = suspect(points, fit, frame_size)
            if wrong:
                lines.append(f'  most likely mistake: re-check the spot or the corner name of {wrong}')
            worst = sorted(fit['errors'], key=lambda e: -e['px'])[:3]
            lines += [f'  {advice(e)}' for e in worst]
            if len(points) >= SOUND_POINTS:
                lines.append('  if every mark is right, no camera can make this picture (common with AI references): '
                             'remove the marks on the impossible part (keep 8+), list it in checklist.json as '
                             '"ref_error" with the reason, and tell the user')
        image = out / f'overlay_{sid}.jpg'
        overlay_image(ref, fit, fit['points'], resolved_blocks, frame_size).save(image, quality=90)
        files.append(str(image))
        for item in unwrap or []:
            bid, _, face = item.rpartition('.')
            block = next((b for b in resolved_blocks if b['id'] == bid), None)
            if block is None:
                raise ValueError(f'--unwrap {item}: write <block id>.<face> (faces: {", ".join(FACES)})')
            try:
                flat = out / f'face_{sid}_{bid}_{face}.jpg'
                unwrap_image(ref, fit, block, face, frame_size).save(flat, quality=92)
                files.append(str(flat))
            except ValueError as exc:
                lines.append(f'  {sid}: {exc}')
        fits[sid] = fit

    unwritten = [sid for sid, f in fits.items() if unsound(f)]
    if apply:
        engine, boxes = {}, {}
        solved = compiler.Film(compiler.read(project), compiler.timing.load_words(project))
        resolved = {s['id']: s for s in solved.shots}
        for sid, fit in fits.items():
            if resolved[sid].get('slide'):
                lines.append(f'{sid}: sliding shot, camera not written')
                continue
            bad = unsound(fit)
            if bad:
                lines.append(f'{sid}: camera NOT written: {bad}')
                status = 'CHECK'
                continue
            cam, box = place_shot(shots[sid]['points'], fit)
            if cam['clipped']:
                lines.append(f'{sid}: camera NOT written: this framing is outside the engine limits')
                status = 'CHECK'
                unwritten.append(sid)
                continue
            engine[sid] = cam
            if box:
                boxes[sid] = box
                lines.append(f'{sid}: close-up, target replaced by the box of the marked points')
        retarget(project, boxes)
        ref_diff._apply_cameras(project, engine, resolved)
        lines.append(f'cameras written to film.json: {", ".join(engine)}')
        if engine:
            # the most accurately solved shot describes the studio best
            best = min(engine, key=lambda sid: fits[sid]['rms'])
            look = apply_look(project, dict((s['id'], r) for s, r in ready)[best], fits[best], resolved_blocks,
                              frame_size)
            if look:
                lines.append(f'studio look read from {best} (delete the value to read it again):')
                lines += look
    if todo:
        lines.append(f'no points yet for: {", ".join(s["id"] for s, _ in todo)} (grid images written)')
    lines.append('next: look at each overlay (coloured boxes = your model). ' + (
        'Fix the listed points or block sizes and run again.' if unwritten else
        'Fix the listed points or block sizes and run again; if they are right, run match-refs --fit-camera --apply.'
        if status == 'CHECK' else
        'Where a box edge leaves the picture\'s edge the model is wrong there. Then run match-refs --fit-camera --apply.'))
    report = {'status': status, 'unwritten': unwritten, 'lines': lines, 'files': files,
              'fits': {sid: {k: v for k, v in f.items() if k not in ('world', 'points')} for sid, f in fits.items()}}
    (out / 'ref_points_report.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    return report
