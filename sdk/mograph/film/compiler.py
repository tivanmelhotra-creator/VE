"""film.json -> build/film.compiled.json (+ build/plates when Pillow is present)."""
import hashlib
import json
from pathlib import Path

from . import blocks, camera, cues, layout, physics, plates, schema, timing

VERSION = 1
HERE = Path(__file__).resolve().parent

class CompileError(ValueError):
    def __init__(self, problems):
        self.problems = problems
        super().__init__('; '.join(f"{p['where']}: {p['message']} ({p['fix']})" for p in problems[:6]))

def read(project):
    return json.loads((Path(project) / 'film.json').read_text(encoding='utf-8'))

def is_film(film):
    """A compiled-pipeline film (as opposed to a meta-only project whose scene.py does everything)."""
    return bool(film.get('shots'))

def source_key(project):
    digest = hashlib.sha256(str(VERSION).encode())
    for path in [Path(project) / 'film.json', Path(project) / 'timing.json',
                 *(HERE / n for n in ('blocks.py', 'camera.py', 'cues.py', 'layout.py', 'timing.py', 'plates.py', 'compiler.py', 'physics.py'))]:
        if path.is_file():
            digest.update(path.read_bytes().replace(b'\r\n', b'\n'))
    return digest.hexdigest()[:16]

class Film:
    """Everything solved in memory; used by the compiler and the doctor."""

    def __init__(self, film, words=None):
        problems = schema.validate(film)
        if problems:
            raise CompileError(problems)
        self.film, problems = schema.times(film, words)
        if problems:
            raise CompileError(problems)
        derived, self.blocks = blocks.expand_world_blocks(self.film)
        if derived:
            self.film = dict(self.film, targets={**derived, **self.film.get('targets', {})})
        meta = self.film['meta']
        self.fps = meta['fps']
        self.total = timing.frame_count(meta['duration'], self.fps)
        self.shots = camera.resolve_shots(self.film)
        for entry in self.film.get('world', {}).get('blocks', []) or []:     # block "shots": shown only there
            if entry.get('shots'):
                for shot in self.shots:
                    if shot['id'] not in entry['shots']:
                        shot['hide'].append(entry['id'])
        self.poses = camera.bake(self.film, self.shots)
        blk_by_id = {b['id']: b for b in self.blocks}
        resolved = []
        self.pivots = {}
        for c in self.film['cues']:
            rc = dict(c, f0=self.frame(c['at']))
            if rc.get('verb') == 'twist':
                blk = blk_by_id.get(rc.get('node'))
                if blk and blk.get('type') == 'rc_building':
                    rc.setdefault('count', int(blk['params']['storeys']))
                    if 'cr' not in rc and 'cr' in blk.get('anchors', {}):
                        rc['cr'] = list(blk['anchors']['cr'][:2])
                if 'cr' in rc:
                    cr2 = [float(rc['cr'][0]), float(rc['cr'][1])]
                    for i in range(int(rc.get('count', 1))):
                        self.pivots[f"{rc['node']}.{i}"] = cr2 + self.pivots.get(f"{rc['node']}.{i}", [])[2:]   # keep a 3D pivot's z
                        self.pivots[f"{rc['node']}.s{i}"] = cr2 + self.pivots.get(f"{rc['node']}.s{i}", [])[2:]   # keep a 3D pivot's z
            self._fit_storeys(rc, blk_by_id)
            self._body_pivot(rc, blk_by_id)
            resolved.append(rc)
        channels = cues.bake(resolved, self.fps, self.total)
        self._carry_riders(channels)
        self._park_debris(channels, resolved)
        self.channels = cues.hide_in_shots(channels, self.shots, self.total)

    def _fit_storeys(self, rc, blk_by_id):
        """Storey cues take count / height / footprint from their block unless the cue says otherwise."""
        verb = rc.get('verb')
        if verb == 'sway_tmd':
            blk = blk_by_id.get(rc.get('building'))
            stack = blk and blocks.storey_stack(blk['type'], blk['params'])
            if stack:
                rc.setdefault('storeys', stack[0])
                rc['roof_on_top'] = blk['type'] == 'rc_building'     # its roof already follows the top storey
            tmd = blk_by_id.get(rc.get('node'))
            if tmd and tmd['type'] == 'tuned_mass_damper' and 'freq' not in rc:
                rc.setdefault('pendulum_len', blocks.tmd_pendulum_len(tmd['params']))   # swing as long as drawn
            return
        if verb not in ('collapse', 'collapse_fracture', 'assemble'):
            return
        blk = blk_by_id.get(rc.get('node'))
        stack = blk and blocks.storey_stack(blk['type'], blk['params'])
        if not stack:
            return
        storeys, storey_h, footprint, lift = stack
        start = int(rc.get('start', 0) or 0)
        if verb == 'assemble':
            if 'count' not in rc and rc.get('stagger'):
                rc['count'] = storeys - start                        # staggered = storey by storey
            return
        rc.setdefault('count', storeys - start)
        rc.setdefault('storey_h', storey_h)
        rc.setdefault('footprint', list(footprint))
        rc.setdefault('base_z', blk['at'][2] + start * rc['storey_h'] + lift)
        if verb == 'collapse':                                      # each storey turns as one rigid body
            count = int(rc['count'])
            fail = max(0, min(count - 1, int(rc.get('fail_storey', 1))))
            centre = [(blk['bounds'][0][k] + blk['bounds'][1][k]) / 2 for k in (0, 1)]
            for i in range(count):
                z = physics.collapse_pivot_z(i, fail, rc['storey_h'], rc['base_z'])
                for name in (f"{rc['node']}.{start + i}", f"{rc['node']}.s{start + i}"):
                    old = self.pivots.get(name, centre)
                    self.pivots[name] = [*old[:2], z, *old[3:]]

    def _body_pivot(self, rc, blk_by_id):
        """rotate / scale_to / extract on a whole block (or one storey) moves it as one body.  The pivot is the
        centre of its footprint at the level it stands on, so a shrinking building stays on the ground.
        A 4th pivot element tells the engines that scale pulls the parts' positions in too."""
        verb = rc.get('verb')
        bid, _, part = str(rc.get('node', '')).partition('.')
        blk = blk_by_id.get(bid)
        if verb not in ('rotate', 'scale_to', 'extract') or not blk:
            return
        centre = [(blk['bounds'][0][k] + blk['bounds'][1][k]) / 2 for k in range(3)]
        if blk['type'] not in blocks.PLACED_BY_POINTS:
            centre[2] = min(max(blk['at'][2], blk['bounds'][0][2]), blk['bounds'][1][2])
        names = [bid]
        if part:                                                    # a tag like <id>.col stays part by part
            stack = blocks.storey_stack(blk['type'], blk['params'])
            index = part.removeprefix('s')
            if not (stack and index.isdigit()):
                return
            centre[2] = blk['at'][2] + stack[3] + (int(index) + 0.5) * stack[1]
            names = [f'{bid}.{index}', f'{bid}.s{index}']
        for name in names:
            old = self.pivots.get(name, [])
            scales = verb != 'rotate' or len(old) == 4
            z = old[2] if len(old) > 2 else centre[2]                # a collapse already chose this height
            self.pivots[name] = [*(old[:2] or centre[:2]), z, *([1] if scales else [])]

    def _park_debris(self, channels, resolved):
        """A fracture_tower carries its rubble and dust from the start; only collapse_fracture may show them."""
        breaking = {str(c.get('node', '')).split('.')[0] for c in resolved if c.get('verb') == 'collapse_fracture'}
        for b in self.blocks:
            if b['type'] != 'fracture_tower' or b['id'] in breaking:
                continue
            for node in (f"{b['id']}.rubble", f"{b['id']}.dust"):
                channels.setdefault(node, {}).setdefault('visible', [0] * self.total)

    def _carry_riders(self, channels):
        """Penthouses, rooftop pools... follow the top storey of the building they stand on."""
        by_id = {b['id']: b for b in self.blocks}
        for bid, riders in blocks.roof_riders(self.blocks).items():
            top = int(by_id[bid]['params']['storeys']) - 1
            sources = [channels[n] for n in (f'{bid}.{top}', f'{bid}.s{top}') if n in channels]
            if bid in channels:                                      # whole-building moves carry them too
                sources.append({ch: d for ch, d in channels[bid].items()
                                if ch in ('loc', 'rot_x', 'rot_y', 'rot_z', 'scale')})
            if not any(sources):
                continue
            for rider in riders:
                own = channels.setdefault(rider, {})
                for src in sources:
                    for ch, data in src.items():
                        own[ch] = cues.combine(ch, own[ch], data) if ch in own else list(data)
                pivot = self.pivots.get(f'{bid}.{top}')
                if not pivot and {'rot_x', 'rot_y', 'rot_z', 'scale'} & set(channels.get(bid, {})):
                    pivot = self.pivots.get(bid)
                if pivot:
                    self.pivots[rider] = pivot

    def frame(self, t):
        if t >= self.film['meta']['duration'] - 1e-6:      # the film's end is ceil(duration * fps), not rounded
            return self.total
        return max(0, min(self.total, timing.frame_of(t, self.fps)))

    def titles(self):
        if 'titles' in self.film:
            return self.film['titles']
        return [{'t0': b['t0'], 't1': b['t1'], 'text': b['title'], 'tone': b.get('tone', 'ink')}
                for b in self.film['beats'] if b.get('title')]

    def texts(self):
        """Laid-out text: (items with rects and frames, chip findings).  Needs Pillow + libraqm."""
        hud_style = self.film['meta'].get('hud_style', 'classic')
        items = []
        for kind, source in (('title', self.titles()), ('sub', self.film.get('subs', []))):
            for i, t in enumerate(source):
                items.append({'kind': kind, 'index': i, 'text': t['text'], 'tone': t.get('tone', 'ink'),
                              'eyebrow': t.get('eyebrow'), 'style': hud_style,
                              'f0': self.frame(t['t0']), 'f1': self.frame(t['t1']),
                              'rect': plates.rect(kind, t['text'])})
        note = self.film['meta'].get('disclaimer')
        if note:
            items.append({'kind': 'note', 'index': 0, 'text': note, 'tone': 'ink', 'style': hud_style,
                          'f0': 0, 'f1': self.total, 'rect': plates.rect('note', note)})
        chips = []
        for i, c in enumerate(self.film.get('chips', [])):
            _, w, h = plates.measure('chip', c['text'])
            chips.append({'i': i, 'f0': self.frame(c['t0']), 'f1': self.frame(c['t1']), 'w': w, 'h': h,
                          'anchor': c.get('anchor'), 'pos': c.get('pos')})
        fixed = [(t['f0'], t['f1'], t['rect']) for t in items]
        placed, findings = layout.place(self.film, self.shots, self.poses, self.channels, chips, fixed)
        for p in placed:
            chip = self.film['chips'][p['chip']]
            r = p['rect']
            items.append({'kind': 'chip', 'index': p['chip'], 'text': chip['text'], 'tone': chip.get('tone', 'ink'),
                          'style': hud_style, 'anchor_xy': p.get('anchor_xy'),
                          'f0': p['f0'], 'f1': p['f1'], 'rect': r, 'shot': p['shot'],
                          'centre': ((r[0] + r[2]) / 2, (r[1] + r[3]) / 2)})
        return items, findings

    def data(self, key=''):
        """The engine-facing document."""
        shots, centres = [], []
        for s in self.shots:
            centre, radius = camera.sphere(s['points'])
            centres.append((centre, radius))
            shots.append({'id': s['id'], 'grammar': s['grammar'], 'class': s['class'], 'f0': s['f0'], 'f1': s['f1'],
                          'points': [list(p) for p in s['points']], 'centre': list(centre), 'radius': radius})
        rows, rows_yup = [], []
        for f, pose in enumerate(self.poses):
            shot = next((i for i, s in enumerate(self.shots) if s['f0'] <= f < s['f1']), len(self.shots) - 1)
            centre, radius = centres[shot]
            near, far = camera.clip(pose, max(radius, 8.0 if abs(centre[0]) < 30 else 3.5), centre)
            rows.append([round(v, 6) for v in (*pose.loc, *pose.quat, pose.lens, near, far)])
            loc_y, quat_y = camera.pose_yup(pose)
            rows_yup.append([round(v, 6) for v in (*loc_y, *quat_y, pose.lens, near, far)])
        tracks = {node: {ch: cues.sparse(d) for ch, d in chans.items()} for node, chans in self.channels.items()}
        meta = self.film['meta']
        look = {k: v for k, v in (self.film.get('style') or {}).items() if k in ('light', 'backdrop', 'mood', 'grade')}
        return {'version': VERSION, 'source': key, 'meta': meta,
                'beats': [[b['id'], b['t0'], b['t1']] for b in self.film['beats']],
                'render': {'frames': self.total, 'fps': self.fps, 'shift_y': camera.SHIFT_Y, 'camera': rows, 'camera_yup': rows_yup, 'blocks': self.blocks,
                           'channels': tracks, 'pivots': self.pivots, 'shots': shots, **({'style': look} if look else {}), **({'fx': self.film.get('world', {}).get('fx')} if self.film.get('world', {}).get('fx') else {}),
                           'module': self.film.get('world', {}).get('module',
                                                                                                    'scene.py')}}

def compile_project(project, with_plates=True):
    project = Path(project)
    solved = Film(read(project), timing.load_words(project))
    fast = [c for c in solved.film['cues'] if c['verb'] == 'pulse' and c.get('hz', 1.0) > 3]
    if fast:
        raise CompileError([{'where': 'cues', 'message': 'pulse above 3 Hz', 'fix': 'set hz to 3 or less'}])
    build = project / 'build'
    build.mkdir(exist_ok=True)
    key = source_key(project)
    data = solved.data(key)
    if with_plates:
        items, findings = solved.texts()
        if findings:
            raise CompileError([{'where': f"chips[{f['chip']}]", 'message': f['message'],
                                 'fix': 'move the anchor or shorten the chip text'} for f in findings])
        plates.render(items, build, solved.fps, solved.total)
        (build / 'plates' / 'source.txt').write_text(key)
    # round-trip through text so tuples and lists compare equal everywhere
    text = json.dumps(data, ensure_ascii=False, separators=(',', ':'))
    (build / 'film.compiled.json').write_text(text, encoding='utf-8')
    return json.loads(text)

def load(project):
    """The compiled film, recompiled (without text) when film.json or the compiler changed."""
    path = Path(project) / 'build' / 'film.compiled.json'
    if path.is_file():
        data = json.loads(path.read_text(encoding='utf-8'))
        if data.get('source') == source_key(project):
            return data
    return compile_project(project, with_plates=False)

def plates_current(project):
    stamp = Path(project) / 'build' / 'plates' / 'source.txt'
    return stamp.is_file() and stamp.read_text() == source_key(project)
