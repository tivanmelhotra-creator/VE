"""Cue verbs -> per-node baked channels.  A node "a.b" also obeys cues addressed to "a"."""
import math

from . import physics, timing

CHANNELS = ('visible', 'ghost', 'blink', 'loc', 'rot_x', 'rot_y', 'rot_z', 'scale', 'grow', 'sag')
DEFAULTS = {'visible': 1, 'ghost': 0.0, 'blink': 0.0, 'loc': (0.0, 0.0, 0.0), 'rot_x': 0.0, 'rot_y': 0.0, 'rot_z': 0.0, 'scale': 1.0,
            'grow': 1.0, 'sag': 0.0}
COMMON = ('at', 'verb', 'node', 'dur', 'ease')
# verb: (extra keys, default duration)
VERBS = {
    'show': ((), 0.0), 'hide': ((), 0.0), 'ghost': (('to',), 0.5), 'pulse': (('hz', 'lo', 'hi'), 1.0),
    'extract': (('by',), 1.3), 'assemble': (('offset', 'stagger', 'count', 'start'), 0.7), 'draw': ((), 1.0),
    'deflect': (('to',), 1.0), 'twist': (('amp', 'bias', 'omega', 'cr', 'count'), 1.0), 'creep': (('by',), 1.0),
    'move': (('by', 'to'), 1.0), 'rotate': (('deg', 'by', 'axis'), 1.0), 'scale_to': (('to',), 0.6),
    'follow_path': (('points',), 1.5), 'explode': (('radius', 'count'), 1.0),
    'implode': (('radius', 'count'), 1.0), 'count_up': ((), 1.0),
    'material_to': (('ghost', 'blink'), 0.6), 'flow': (('hz', 'cycles'), 1.5),
    'play_clip': ((), 1.0),
    'sway_tmd': (('building', 'storeys', 'amp', 'freq', 'mass_ratio', 'damping', 'pendulum_len', 'gust_dur', 'axis', 'max_angle_deg'), 3.2),
    'collapse': (('count', 'start', 'storey_h', 'footprint', 'base_z', 'lean_dir', 'fail_storey', 'impulse'), 2.4),
    'collapse_fracture': (('count', 'storey_h', 'footprint', 'base_z', 'lean_dir', 'fail_storey'), 3.6),
}

def _clamp01(u):
    return max(0.0, min(1.0, float(u)))

EASES = {
    'linear': lambda u: _clamp01(u),
    'smooth': lambda u: (lambda x: x * x * (3.0 - 2.0 * x))(_clamp01(u)),
    'out_cubic': lambda u: 1.0 - (1.0 - _clamp01(u)) ** 3,
    'in_out_cubic': lambda u: (lambda x: 4 * x * x * x if x < 0.5 else 1 - ((-2 * x + 2) ** 3) / 2)(_clamp01(u)),
    'out_expo': lambda u: 1.0 if _clamp01(u) >= 1.0 else (0.0 if _clamp01(u) <= 0.0 else 1.0 - 2.0 ** (-10.0 * _clamp01(u))),
    'out_back': lambda u: (lambda x: 1.0 + 2.70158 * (x - 1.0) ** 3 + 1.70158 * (x - 1.0) ** 2)(_clamp01(u)),
    'spring': lambda u: 0.0 if _clamp01(u) <= 0.0 else (1.0 if _clamp01(u) >= 1.0 else 1.0 - math.exp(-6.0 * _clamp01(u)) * math.cos(12.0 * _clamp01(u))),
}

# verbs that read "ease"; on any other verb it would change nothing, so the schema refuses it
EASED = ('ghost', 'assemble', 'draw', 'deflect', 'creep', 'move', 'rotate', 'scale_to', 'follow_path',
         'explode', 'implode', 'count_up', 'material_to')

def _sample_polyline(points, u):
    if not points:
        return (0.0, 0.0, 0.0)
    if len(points) == 1 or u <= 0.0:
        return tuple(float(c) for c in points[0])
    if u >= 1.0:
        return tuple(float(c) for c in points[-1])
    segs = []
    total_len = 0.0
    for a, b in zip(points, points[1:]):
        d = math.dist(a, b)
        segs.append((a, b, d))
        total_len += d
    if total_len <= 1e-9:
        return tuple(float(c) for c in points[0])
    target = u * total_len
    acc = 0.0
    for a, b, d in segs:
        if acc + d >= target or d <= 1e-9:
            t = (target - acc) / d if d > 1e-9 else 0.0
            return tuple(a[k] + (b[k] - a[k]) * t for k in range(3))
        acc += d
    return tuple(float(c) for c in points[-1])

def smooth(a, b, t):
    u = max(0.0, min(1.0, (t - a) / (b - a)))
    return u * u * (3 - 2 * u)

def vadd(a, b, s=1.0):
    return tuple(x + y * s for x, y in zip(a, b))

def bake(cues, fps, total):
    """cues carry a resolved 'f0' (frame).  Returns {node: {channel: [value per frame]}}."""
    out = {}

    def track(node, channel):
        channels = out.setdefault(node, {})
        if channel not in channels:
            channels[channel] = [DEFAULTS[channel]] * total
        return channels[channel]

    def put(node, channel, f0, f1, fn):
        """fn(u, previous) with u 0..1 over [f0, f1]; the final value persists to the end."""
        data = track(node, channel)
        previous = data[min(max(f0, 0), total - 1)]
        for f in range(max(f0, 0), total):
            u = 1.0 if f1 <= f0 else min(1.0, (f - f0) / (f1 - f0))
            data[f] = fn(u, previous)

    for cue in sorted(cues, key=lambda c: c['f0']):
        verb, node, f0 = cue['verb'], cue['node'], cue['f0']
        dur = cue.get('dur', VERBS[verb][1])
        f1 = f0 + timing.frame_of(dur, fps)
        if verb in ('show', 'hide'):
            put(node, 'visible', f0, f0, lambda u, p, v=int(verb == 'show'): v)
        elif verb == 'ghost':
            to = cue.get('to', 0.85)
            ef = EASES.get(cue.get('ease', 'linear'), EASES['linear'])
            put(node, 'ghost', f0, f1, lambda u, p, to=to, ef=ef: to if u >= 1 else _clamp01(p + (to - p) * ef(u)))
        elif verb == 'pulse':
            hz, lo, hi = cue.get('hz', 1.0), cue.get('lo', 0.05), cue.get('hi', 0.8)
            data = track(node, 'blink')
            for f in range(max(0, f0), min(total, f1)):
                wave = math.sin(2 * math.pi * hz * (f - f0) / fps)
                square = math.copysign(math.sqrt(abs(wave)), wave)          # square-eased
                data[f] = lo + (hi - lo) * (0.5 + 0.5 * square)
            if f1 < total:
                data[max(0, f1):] = [0.0] * (total - max(0, f1))
        elif verb == 'extract':
            by = cue.get('by', (1.0, -1.0, 0.0))
            move = max(1, int((f1 - f0) * 0.62))
            put(node, 'loc', f0, f0 + move, lambda u, p, by=by: vadd(p, by, smooth(0, 1, u)))
            put(node, 'scale', f0, f1, lambda u, p: 1 - 0.15 * smooth(0, 0.62, u) - 0.84 * smooth(0.62, 1, u))
            put(node, 'ghost', f0, f1, lambda u, p: max(p, smooth(0.45, 1, u)))
            put(node, 'visible', f1, f1, lambda u, p: 0)
        elif verb == 'assemble':
            offset, count = cue.get('offset', (0.0, 0.0, 0.0)), cue.get('count')
            start = int(cue.get('start', 0) or 0)
            names = [f'{node}.{i}' for i in range(start, start + count)] if count else [node]
            ef = EASES.get(cue.get('ease', 'smooth'), EASES['smooth'])
            for i, name in enumerate(names):
                a = f0 + timing.frame_of(i * cue.get('stagger', 0.0), fps)
                fresh = 'visible' not in out.get(name, {})
                data = track(name, 'visible')
                if fresh:
                    data[:max(0, a)] = [0] * min(total, max(0, a))
                data[max(0, a):] = [1] * (total - max(0, a))
                put(name, 'loc', a, a + (f1 - f0), lambda u, p, o=offset, ef=ef: tuple(v * (1 - ef(u)) for v in o))
        elif verb == 'draw':
            grow = track(node, 'grow')
            visible = track(node, 'visible')
            for f in range(0, min(total, f0)):
                grow[f] = 0.0
            ef = EASES.get(cue.get('ease', 'linear'), EASES['linear'])
            put(node, 'grow', f0, f1, lambda u, p, ef=ef: ef(u))
            visible[max(0, f0):] = [1] * (total - max(0, f0))
        elif verb == 'deflect':
            to = cue.get('to', 1.0)
            ef = EASES.get(cue.get('ease', 'smooth'), EASES['smooth'])
            put(node, 'sag', f0, f1, lambda u, p, to=to, ef=ef: p + (to - p) * ef(u) if u < 1 else to)
        elif verb == 'twist':
            amp, bias = math.radians(cue.get('amp', 3.5)), math.radians(cue.get('bias', 3.0))
            omega, count = cue.get('omega', 0.9), cue.get('count', 1)
            for i in range(count):
                data = track(f'{node}.{i}', 'rot_z')
                r = (i + 1) / count
                for f in range(max(0, f0), min(total, f1)):
                    t = (f - f0) / fps
                    data[f] = r * (bias * smooth(8.4, 11.0, t) + amp * smooth(0.2, 2.0, t) * math.sin(t * omega))
        elif verb == 'creep':
            by = cue.get('by', 0.05)
            ef = EASES.get(cue.get('ease', 'linear'), EASES['linear'])
            put(node, 'loc', f0, f1, lambda u, p, by=by, ef=ef: (p[0], p[1], p[2] - by * ef(u)))
        elif verb == 'move':
            ef = EASES.get(cue.get('ease', 'smooth'), EASES['smooth'])
            if 'to' in cue:
                to = tuple(cue['to'])
                put(node, 'loc', f0, f1, lambda u, p, to=to, ef=ef: tuple(p[k] + (to[k] - p[k]) * ef(u) for k in range(3)))
            else:
                by = tuple(cue.get('by', (0.0, 0.0, 1.0)))
                put(node, 'loc', f0, f1, lambda u, p, by=by, ef=ef: vadd(p, by, ef(u)))
        elif verb == 'rotate':
            ef = EASES.get(cue.get('ease', 'smooth'), EASES['smooth'])
            # authored in degrees; the rot_z channel is radians (same as twist)
            ang = math.radians(float(cue.get('deg', cue.get('by', 90.0))))
            axis = str(cue.get('axis', 'z')).lower()
            ch = f'rot_{axis}' if axis in ('x', 'y', 'z') else 'rot_z'
            put(node, ch, f0, f1, lambda u, p, ang=ang, ef=ef: p + ang * ef(u))
        elif verb == 'scale_to':
            ef = EASES.get(cue.get('ease', 'smooth'), EASES['smooth'])
            to = float(cue.get('to', 1.0))
            put(node, 'scale', f0, f1, lambda u, p, to=to, ef=ef: p + (to - p) * ef(u))
        elif verb == 'follow_path':
            ef = EASES.get(cue.get('ease', 'smooth'), EASES['smooth'])
            pts = cue.get('points') or [[0, 0, 0], [1, 0, 0]]
            put(node, 'loc', f0, f1, lambda u, p, pts=pts, ef=ef: _sample_polyline(pts, ef(u)))
        elif verb in ('explode', 'implode'):
            ef = EASES.get(cue.get('ease', 'out_cubic'), EASES['out_cubic'])
            rad = float(cue.get('radius', 1.5))
            count = int(cue.get('count', 1))
            if count > 1:
                for i in range(count):
                    ang = 2.0 * math.pi * i / count
                    vec = (rad * math.cos(ang), rad * math.sin(ang), rad * 0.35 * ((i % 3) - 1))
                    if verb == 'explode':
                        put(f'{node}.{i}', 'loc', f0, f1, lambda u, p, vec=vec, ef=ef: vadd(p, vec, ef(u)))
                    else:
                        put(f'{node}.{i}', 'loc', f0, f1, lambda u, p, ef=ef: tuple(p[k] * (1.0 - ef(u)) for k in range(3)))
            else:
                vec = (0.0, 0.0, rad)
                if verb == 'explode':
                    put(node, 'loc', f0, f1, lambda u, p, vec=vec, ef=ef: vadd(p, vec, ef(u)))
                else:
                    put(node, 'loc', f0, f1, lambda u, p, ef=ef: tuple(p[k] * (1.0 - ef(u)) for k in range(3)))
        elif verb == 'count_up':
            ef = EASES.get(cue.get('ease', 'out_cubic'), EASES['out_cubic'])
            fresh = 'grow' not in out.get(node, {})
            put(node, 'grow', f0, f1, lambda u, p, ef=ef: ef(u))
            if fresh:
                track(node, 'grow')[:max(0, f0)] = [0.0] * min(total, max(0, f0))
        elif verb == 'material_to':
            ef = EASES.get(cue.get('ease', 'smooth'), EASES['smooth'])
            if 'ghost' in cue:
                gt = float(cue['ghost'])
                put(node, 'ghost', f0, f1, lambda u, p, gt=gt, ef=ef: _clamp01(p + (gt - p) * ef(u)))
            if 'blink' in cue:
                bk = float(cue['blink'])
                put(node, 'blink', f0, f1, lambda u, p, bk=bk, ef=ef: _clamp01(p + (bk - p) * ef(u)))
        elif verb == 'flow':
            cycles = max(0.5, float(cue.get('cycles', cue.get('hz', 1.0))))
            put(node, 'grow', f0, f1, lambda u, p, c=cycles: (u * c) % 1.0 if u < 1.0 else 1.0)
        elif verb == 'play_clip':
            put(node, 'visible', f0, f0, lambda u, p: 1)
            put(node, 'grow', f0, f1, lambda u, p: _clamp01(u))
        elif verb == 'sway_tmd':
            axis = str(cue.get('axis', 'x')).lower()
            mu = float(cue.get('mass_ratio', 0.06))
            freq, length = physics.tmd_tuning(cue.get('freq'), cue.get('pendulum_len'), mu)
            # after the cue the structure keeps swinging and dies down over one period: no snap back to rest
            body, tail = max(2, f1 - f0), timing.frame_of(1.0 / max(0.15, freq), fps)
            n_frames = body + tail
            fade = [1.0] * body + [0.5 + 0.5 * math.cos(math.pi * (k + 1) / tail) for k in range(tail)]
            sol = physics.solve_tmd_system(
                n_frames,
                fps=fps,
                amp=float(cue.get('amp', 1.25)),
                freq=freq,
                mass_ratio=mu,
                damping=float(cue.get('damping', 0.14)),
                pendulum_len=length,
                gust_dur=float(cue.get('gust_dur', 1.4)),
                max_angle_deg=float(cue.get('max_angle_deg', 22.0)),
            )
            bdisp = [v * e for v, e in zip(sol['building_disp'], fade)]
            pang = [v * e for v, e in zip(sol['pendulum_angle'], fade)]
            # 1. TMD frame rides with the swaying top of the building
            tmd_loc = track(node, 'loc')
            for k in range(n_frames):
                f = f0 + k
                if 0 <= f < total:
                    p0 = tmd_loc[f]
                    d = bdisp[k]
                    tmd_loc[f] = (p0[0] + d, p0[1], p0[2]) if axis == 'x' else (p0[0], p0[1] + d, p0[2])
            # 2. TMD pendulum (cables + sphere) swings in real anti-phase on circular arc
            pend_ch = 'rot_y' if axis == 'x' else 'rot_x'
            sign = 1.0 if axis == 'x' else -1.0
            pend_rot = track(f'{node}.pendulum', pend_ch)
            for k in range(n_frames):
                f = f0 + k
                if 0 <= f < total:
                    pend_rot[f] += sign * pang[k]
            # 3. Optional coupled cantilever sway of the building storeys & roof
            bldg = cue.get('building')
            storeys = int(cue.get('storeys', 0) or 0)
            if bldg and storeys > 0:
                for i in range(storeys):
                    frac = ((i + 1) / float(storeys)) ** 1.55
                    sloc = track(f'{bldg}.{i}', 'loc')
                    for k in range(n_frames):
                        f = f0 + k
                        if 0 <= f < total:
                            p0 = sloc[f]
                            d = bdisp[k] * frac
                            sloc[f] = (p0[0] + d, p0[1], p0[2]) if axis == 'x' else (p0[0], p0[1] + d, p0[2])
                rloc = track(f'{bldg}.roof', 'loc')
                for k in range(0 if cue.get('roof_on_top') else n_frames):
                    f = f0 + k
                    if 0 <= f < total:
                        p0 = rloc[f]
                        d = bdisp[k]
                        rloc[f] = (p0[0] + d, p0[1], p0[2]) if axis == 'x' else (p0[0], p0[1] + d, p0[2])
        elif verb == 'collapse':
            n_frames = max(2, f1 - f0)
            count = max(1, int(cue.get('count', 8)))
            start = int(cue.get('start', 0) or 0)
            sol = physics.solve_collapse(
                n_frames,
                fps=fps,
                count=count,
                storey_h=float(cue.get('storey_h', 3.2)),
                footprint=tuple(cue.get('footprint', (10.0, 10.0))),
                base_z=float(cue.get('base_z', 0.0)),
                lean_dir=tuple(cue.get('lean_dir', (1.0, 0.25))),
                fail_storey=int(cue.get('fail_storey', 1)),
                impulse=float(cue.get('impulse', 1.2)),
            )
            for i in range(count):
                sname = f'{node}.{start + i}'
                sloc = track(sname, 'loc')
                srx = track(sname, 'rot_x')
                sry = track(sname, 'rot_y')
                srz = track(sname, 'rot_z')
                end_loc = sol[i]['loc'][-1]
                end_rx, end_ry, end_rz = sol[i]['rot_x'][-1], sol[i]['rot_y'][-1], sol[i]['rot_z'][-1]
                for f in range(max(0, f0), total):
                    k = min(n_frames - 1, f - f0)
                    dl = sol[i]['loc'][k] if f < f0 + n_frames else end_loc
                    p0 = sloc[f]
                    sloc[f] = (p0[0] + dl[0], p0[1] + dl[1], p0[2] + dl[2])
                    srx[f] += sol[i]['rot_x'][k] if f < f0 + n_frames else end_rx
                    sry[f] += sol[i]['rot_y'][k] if f < f0 + n_frames else end_ry
                    srz[f] += sol[i]['rot_z'][k] if f < f0 + n_frames else end_rz
        elif verb == 'collapse_fracture':
            n_frames = max(2, f1 - f0)
            count = max(2, int(cue.get('count', 8)))
            sol = physics.solve_fracture_collapse(
                n_frames,
                fps=fps,
                count=count,
                storey_h=float(cue.get('storey_h', 3.1)),
                footprint=tuple(cue.get('footprint', (10.0, 10.0))),
                base_z=float(cue.get('base_z', 0.0)),
                fail_storey=int(cue.get('fail_storey', 1)),
                lean_dir=tuple(cue.get('lean_dir', (1.0, 0.25))),
            )
            for sub_key, tr in sol.items():
                sname = f'{node}.{sub_key}'
                if 'scale' in tr:
                    # Dust plume: hidden (scale=0.001, ghost=0.0) before f0, then billows outward
                    sloc = track(sname, 'loc')
                    sscale = track(sname, 'scale')
                    sghost = track(sname, 'ghost')
                    for f in range(0, min(total, max(0, f0))):
                        sscale[f] = 0.001
                        sghost[f] = 0.0
                    end_loc = tr['loc'][-1]
                    end_sc = tr['scale'][-1]
                    end_gh = tr['ghost'][-1]
                    for f in range(max(0, f0), total):
                        k = min(n_frames - 1, f - f0)
                        dl = tr['loc'][k] if f < f0 + n_frames else end_loc
                        p0 = sloc[f]
                        sloc[f] = (p0[0] + dl[0], p0[1] + dl[1], p0[2] + dl[2])
                        sscale[f] = tr['scale'][k] if f < f0 + n_frames else end_sc
                        sghost[f] = tr['ghost'][k] if f < f0 + n_frames else end_gh
                else:
                    sloc = track(sname, 'loc')
                    srx = track(sname, 'rot_x')
                    sry = track(sname, 'rot_y')
                    srz = track(sname, 'rot_z')
                    has_vis = 'visible' in tr
                    svis = track(sname, 'visible') if has_vis else None
                    if has_vis:
                        init_v = int(tr['visible'][0])
                        for f in range(0, min(total, max(0, f0))):
                            svis[f] = init_v
                    end_loc = tr['loc'][-1]
                    end_rx, end_ry, end_rz = tr['rot_x'][-1], tr['rot_y'][-1], tr['rot_z'][-1]
                    end_vis = int(tr['visible'][-1]) if has_vis else 1
                    for f in range(max(0, f0), total):
                        k = min(n_frames - 1, f - f0)
                        dl = tr['loc'][k] if f < f0 + n_frames else end_loc
                        p0 = sloc[f]
                        sloc[f] = (p0[0] + dl[0], p0[1] + dl[1], p0[2] + dl[2])
                        srx[f] += tr['rot_x'][k] if f < f0 + n_frames else end_rx
                        sry[f] += tr['rot_y'][k] if f < f0 + n_frames else end_ry
                        srz[f] += tr['rot_z'][k] if f < f0 + n_frames else end_rz
                        if has_vis:
                            svis[f] = int(tr['visible'][k]) if f < f0 + n_frames else end_vis
    return out

def chain(node):
    parts = node.split('.')
    return ['.'.join(parts[:i]) for i in range(1, len(parts) + 1)]

def hide_in_shots(channels, shots, total):
    """Per-shot "hide" lists win over every cue: stored as separate "!node" visibility tracks."""
    for shot in shots:
        for node in shot.get('hide', []):
            data = channels.setdefault(f'!{node}', {}).setdefault('visible', [1] * total)
            data[shot['f0']:shot['f1']] = [0] * (shot['f1'] - shot['f0'])
    return channels

RULES = {'visible': min, 'ghost': max, 'blink': max, 'grow': min, 'sag': max,
         'scale': math.prod, 'rot_x': sum, 'rot_y': sum, 'rot_z': sum, 'loc': lambda v: tuple(map(sum, zip(*v)))}

def combine(channel, a, b):
    """Two dense tracks of one channel applied to the same object."""
    return [RULES[channel]([x, y]) for x, y in zip(a, b)]

def merged(channels, nodes, total):
    """Combined channels of an object registered under `nodes` (only those that ever leave the default)."""
    sources = []
    for node in nodes:
        for name in chain(node):
            for key in (name, f'!{name}'):
                if key in channels and channels[key] not in sources:
                    sources.append(channels[key])
    out = {}
    for channel in CHANNELS:
        tracks = [s[channel] for s in sources if channel in s]
        if not tracks:
            continue
        data = tracks[0] if len(tracks) == 1 else [RULES[channel]([t[f] for t in tracks]) for f in range(total)]
        out[channel] = data
    return out

def visible_at(channels, node, f):
    """Is anything registered under `node` (or below it) on screen at frame f?"""
    total_hidden = any(channels.get(f'!{n}', {}).get('visible', {f: 1})[f] == 0 for n in chain(node))
    if total_hidden:
        return False
    own = [channels[n] for n in chain(node) if n in channels]
    return all(c.get('visible', {f: 1})[f] and c.get('grow', {f: 1})[f] > 0.02 for c in own)

def sparse(data):
    """[[frame, value]] keeping only the frames needed to reproduce the track with LINEAR keys."""
    keys = [[0, data[0]]]
    for f in range(1, len(data)):
        if data[f] != data[f - 1]:
            if keys[-1][0] != f - 1:
                keys.append([f - 1, data[f - 1]])
            keys.append([f, data[f]])
    return keys

def dense(keys, total):
    data = [keys[0][1]] * total
    for (a, va), (b, vb) in zip(keys, keys[1:]):
        for f in range(a, b + 1):
            data[f] = va if f < b else vb
    last = keys[-1]
    data[last[0]:] = [last[1]] * (total - last[0])
    return data
