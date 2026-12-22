"""Cue verbs -> per-node baked channels.  A node "a.b" also obeys cues addressed to "a"."""
import math

from . import timing

CHANNELS = ('visible', 'ghost', 'blink', 'loc', 'rot_z', 'scale', 'grow', 'sag')
DEFAULTS = {'visible': 1, 'ghost': 0.0, 'blink': 0.0, 'loc': (0.0, 0.0, 0.0), 'rot_z': 0.0, 'scale': 1.0,
            'grow': 1.0, 'sag': 0.0}
COMMON = ('at', 'verb', 'node', 'dur')
# verb: (extra keys, default duration)
VERBS = {'show': ((), 0.0), 'hide': ((), 0.0), 'ghost': (('to',), 0.5), 'pulse': (('hz', 'lo', 'hi'), 1.0),
         'extract': (('by',), 1.3), 'assemble': (('offset', 'stagger', 'count'), 0.7), 'draw': ((), 1.0),
         'deflect': (('to',), 1.0), 'twist': (('amp', 'bias', 'omega', 'cr', 'count'), 1.0), 'creep': (('by',), 1.0)}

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
            put(node, 'ghost', f0, f1, lambda u, p, to=to: to if u >= 1 else p + (to - p) * u)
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
            names = [f'{node}.{i}' for i in range(count)] if count else [node]
            for i, name in enumerate(names):
                a = f0 + timing.frame_of(i * cue.get('stagger', 0.0), fps)
                fresh = 'visible' not in out.get(name, {})
                data = track(name, 'visible')
                if fresh:
                    data[:max(0, a)] = [0] * min(total, max(0, a))
                data[max(0, a):] = [1] * (total - max(0, a))
                put(name, 'loc', a, a + (f1 - f0), lambda u, p, o=offset: tuple(v * (1 - smooth(0, 1, u)) for v in o))
        elif verb == 'draw':
            grow = track(node, 'grow')
            visible = track(node, 'visible')
            for f in range(0, min(total, f0)):
                grow[f] = 0.0
            put(node, 'grow', f0, f1, lambda u, p: u)
            visible[max(0, f0):] = [1] * (total - max(0, f0))
        elif verb == 'deflect':
            to = cue.get('to', 1.0)
            put(node, 'sag', f0, f1, lambda u, p, to=to: p + (to - p) * smooth(0, 1, u) if u < 1 else to)
        elif verb == 'twist':
            amp, bias = math.radians(cue.get('amp', 5.2)), math.radians(cue.get('bias', 3.0))
            omega, count = cue.get('omega', 4.6), cue.get('count', 1)
            for i in range(count):
                data = track(f'{node}.{i}', 'rot_z')
                r = (i + 1) / count
                for f in range(max(0, f0), min(total, f1)):
                    t = (f - f0) / fps
                    data[f] = r * (bias * smooth(8.4, 11.0, t) + amp * smooth(0.2, 2.0, t) * math.sin(t * omega))
        elif verb == 'creep':
            by = cue.get('by', 0.05)
            put(node, 'loc', f0, f1, lambda u, p, by=by: (p[0], p[1], p[2] - by * u))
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

def merged(channels, nodes, total):
    """Combined channels of an object registered under `nodes` (only those that ever leave the default)."""
    sources = []
    for node in nodes:
        for name in chain(node):
            for key in (name, f'!{name}'):
                if key in channels and channels[key] not in sources:
                    sources.append(channels[key])
    rules = {'visible': min, 'ghost': max, 'blink': max, 'grow': min, 'sag': max,
             'scale': math.prod, 'rot_z': sum, 'loc': lambda v: tuple(map(sum, zip(*v)))}
    out = {}
    for channel in CHANNELS:
        tracks = [s[channel] for s in sources if channel in s]
        if not tracks:
            continue
        data = tracks[0] if len(tracks) == 1 else [rules[channel]([t[f] for t in tracks]) for f in range(total)]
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
