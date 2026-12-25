"""ve_doctor: the only quality authority.  L1 data, L2 built geometry (bpy), L3 draft pixels.

A check that cannot run is listed under "skipped" and is never counted as passed.
Exit codes: 0 pass, 1 errors, 2 could not run."""
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from . import blocks, camera, compiler, layout, plates, schema, timing

HERE = Path(__file__).resolve().parent
SDK = HERE.parents[1]
FLOOR_Z = -0.46
LIMITS = {
    'shot_min_s': 2.0,
    'shot_max_s': 6.7,
    'shot_avg_max_s': 4.5,
    'wide_max_pct': 35,
    'jump_cut_min_deg': 20,
    'subject_min_area_pct': 17,
    'cam_turn_min_deg': 2.5,
    'cam_turn_max_deg_s': 6.0,
    'cam_floor_min_m': 0.3,
    'dead_air_max_s': 2.5,
    'pulse_max_hz': 3.0,
    'sub_max_cps': 23,
    'sub_min_s': 0.8,
}
CHECKS = {
    1: ('K01', 'K02', 'T01', 'T02', 'T03', 'T04', 'C01', 'C02', 'C03', 'C04', 'C05', 'C06', 'C07', 'C08', 'C09', 'C10',
        'O01', 'O02', 'O03', 'O04', 'O05', 'A01', 'A02'),
    2: ('G01', 'G02', 'G03', 'G04', 'G05', 'G06', 'G07', 'G08', 'M01', 'M02', 'P01'),
    3: ('R01', 'R02', 'R03', 'R04'),
}
FLICKER_PIXELS, FLICKER_DELTA = 0.005, 12

class CouldNotRun(RuntimeError):
    pass

class Report:
    def __init__(self):
        self.findings, self.skipped, self.ran = [], [], set()

    def add(self, check, where, message, fix, measured=None, limit=None, level='error'):
        self.findings.append({'id': check, 'level': level, 'where': where, 'measured': measured, 'limit': limit,
                              'message': message, 'fix': fix})

    def skip(self, check, reason):
        self.skipped.append({'id': check, 'reason': reason})

    def ids(self, level='error'):
        return {f['id'] for f in self.findings if f['level'] == level}

def view(shot, u):
    az, el, _ = camera.shot_view(shot, u)
    return camera.direction(az, min(el, camera.MAX_ELEVATION))

def screen_box(pose, points):
    pts = [camera.project(pose, p) for p in points]
    return (min(p[0] for p in pts) / 1080, min(p[1] for p in pts) / 1920,
            max(p[0] for p in pts) / 1080, max(p[1] for p in pts) / 1920)

# ------------------------------------------------------------------ level 1
def check_timing(rep, solved):
    fps, total, shots = solved.fps, solved.total, solved.shots
    expected = 0
    for s in shots:
        if abs(s['f0'] - expected) >= 1:
            rep.add('T01', s['id'], f"{'gap' if s['f0'] > expected else 'overlap'} before {s['id']}",
                    'make t0 equal the previous t1', s['f0'] - expected, '0 frames')
        expected = s['f1']
    if shots and abs(expected - total) >= 1:
        rep.add('T01', shots[-1]['id'], 'shots do not end with the film', 'set the last t1 to meta.duration',
                expected - total, '0 frames')
    beats = solved.film['beats']
    edges = [(solved.frame(b['t0']), solved.frame(b['t1'])) for b in beats]
    for i, t in enumerate(solved.titles()):
        span = (solved.frame(t['t0']), solved.frame(t['t1']))
        off = min((max(abs(span[0] - a), abs(span[1] - b)) for a, b in edges), default=total)
        if off > 2:
            rep.add('T02', f'titles[{i}]', f"title \"{t['text']}\" does not match a beat",
                    'use the beat boundaries (or delete "titles" and use beats[].title)', off, '<= 2 frames')
    for i, s in enumerate(solved.film.get('subs', [])):
        seconds = (solved.frame(s['t1']) - solved.frame(s['t0'])) / fps
        speed = len(s['text']) / max(seconds, 1e-6)
        if speed > 23 or seconds < 0.8 - 1e-9:
            rep.add('T03', f'subs[{i}]', 'subtitle too fast or too short to read', 'lengthen it or split the text',
                    f'{speed:.1f} chars/s, {seconds:.2f} s', '<= 23 chars/s, >= 0.8 s')

def check_cinematography(rep, solved):
    fps, shots, poses = solved.fps, solved.shots, solved.poses
    lengths = [(s['f1'] - s['f0']) / fps for s in shots]
    duration = solved.total / fps
    for s, n in zip(shots, lengths):
        if not LIMITS['shot_min_s'] - 0.5 / fps <= n <= LIMITS['shot_max_s'] + 0.5 / fps:
            rep.add('C01', s['id'], f"{s['id']} lasts {n:.2f} s", 'split or merge shots', round(n, 2), '2.0 - 6.7 s')
    average = sum(lengths) / len(lengths)
    if average > LIMITS['shot_avg_max_s']:
        rep.add('C02', 'shots', 'average shot is too long', 'cut more often', round(average, 2), '<= 4.5 s')
    for i, s in enumerate(shots):
        if i >= 2 and s['class'] == shots[i - 1]['class'] == shots[i - 2]['class']:
            rep.add('C03', s['id'], f"third {s['class']} shot in a row", 'use another class', 3, '<= 2')
        if i and s['grammar'] == shots[i - 1]['grammar']:
            rep.add('C03', s['id'], f"two {s['grammar']} shots in a row", 'use another grammar')
    wide = sum(n for s, n in zip(shots, lengths) if s['class'] == 'wide') / duration
    if wide > LIMITS['wide_max_pct'] / 100:
        rep.add('C04', 'shots', 'too much of the film is wide', 'replace wide shots by mid or close ones',
                f'{wide:.1%}', '<= 35%')
    for i in range(1, len(shots)):
        a, b = shots[i - 1], shots[i]
        turn = camera.angle_between(view(a, 1), view(b, 0))
        if a['class'] == b['class'] and turn < 20:
            rep.add('C05', f'shots[{i}]', f"{a['id']}->{b['id']} is a jump cut: both '{a['class']}', view turns only "
                    f'{turn:.0f} deg', f"change shots[{i}].az or use a grammar of another class",
                    round(turn, 1), '>= 20')
    if duration > 40:
        classes = {s['class'] for s in shots}
        azimuths = [v for s in shots for v in s['az']]
        span = max(azimuths) - min(azimuths)
        if len(classes) < 4 or span < 60:
            rep.add('C06', 'shots', 'poor coverage', 'add close/macro/plan shots and vary the azimuth',
                    f'{len(classes)} classes, {span:.0f} deg', '>= 4 classes, >= 60 deg')
    for s in shots:
        frames = [s['f0'] + round((s['f1'] - 1 - s['f0']) * k / 4) for k in range(5)]
        boxes = []
        for f in frames:
            u = (f - s['f0']) / max(1, s['f1'] - 1 - s['f0'])
            boxes.append(screen_box(poses[f], camera.shot_view(s, u)[2]))
        bad = [b for b in boxes if b[0] < 0.03 or b[2] > 0.97 or b[1] < 0.155 or b[3] > 0.795]
        if bad:
            # A shot with `frame` copies a reference composition, so a crop is deliberate: report, do not block.
            rep.add('C07', s['id'], f"{s['id']}: target leaves the safe frame", 'check the target and lens',
                    [round(v, 3) for v in bad[0]], 'x 0.03-0.97, y 0.155-0.795',
                    level='warn' if s.get('frame') else 'error')
        area = min(max(0, b[2] - b[0]) * max(0, b[3] - b[1]) for b in boxes)
        if area < LIMITS['subject_min_area_pct'] / 100:
            rep.add('C08', s['id'], f"{s['id']}: subject is tiny", 'tighten the target or change the angle',
                    f'{area:.1%}', '>= 17%')
        seconds = (s['f1'] - s['f0']) / fps
        turn = camera.angle_between(view(s, 0), view(s, 1))
        if (turn < 2.5 - 1e-6 and not s['slide']) or turn / seconds > 6 + 1e-6:
            rep.add('C09', s['id'], f"{s['id']}: camera {'barely moves' if turn < 2.5 else 'swings too fast'}",
                    'change the az/el range', f'{turn:.1f} deg, {turn / seconds:.1f} deg/s',
                    '>= 2.5 deg and <= 6 deg/s')
        low = min(poses[f].loc[2] for f in range(s['f0'], s['f1'])) - FLOOR_Z
        if low < 0.3:
            rep.add('C10', s['id'], f"{s['id']}: camera is at floor level", 'raise el', round(low, 2), '>= 0.3 m')

def overlaps(a, b):
    return a['f0'] < b['f1'] and b['f0'] < a['f1']

def check_text(rep, solved):
    try:
        plates.require_raqm()
    except plates.ShapingError as exc:
        for check in ('T04', 'O01', 'O02', 'O03', 'O04', 'O05'):
            rep.skip(check, str(exc))
        return
    for i, s in enumerate(solved.film.get('subs', [])):
        lines = plates.measure('sub', s['text'])[0]
        if len(lines) > 2:
            rep.add('T04', f'subs[{i}]', 'subtitle needs more than two lines', 'split it', len(lines), '<= 2')
    items, findings = solved.texts()
    chips = solved.film.get('chips', [])
    for f in findings:
        rep.add('O03', f"chips[{f['chip']}] {f['shot']}", f['message'], 'move the anchor or shorten the text')
    shown = {t['index'] for t in items if t['kind'] == 'chip'}
    for i, chip in enumerate(chips):
        if i not in shown:
            rep.add('O03', f'chips[{i}]', f"chip \"{chip['text']}\" is never on screen: its anchor is out of frame",
                    'choose an anchor that the shots show')
    seen = set()
    for i, a in enumerate(items):
        name = f"{a['kind']}s[{a['index']}]" + (f" {a['shot']}" if 'shot' in a else '')
        r = a['rect']
        if r[0] < 40 or r[2] > 1040 or r[1] < 90 or r[3] > 1890:
            rep.add('O04', name, 'text leaves the safe area', 'shorten or move it', [round(v) for v in r],
                    'x 40-1040, y 90-1890')
        for b in items[i + 1:]:
            if overlaps(a, b) and layout.rect_gap(r, b['rect']) < 16:
                other = f"{b['kind']}s[{b['index']}]"
                rep.add('O01', name, f'text collides with {other}', 'move or retime one of them',
                        round(layout.rect_gap(r, b['rect']), 1), '>= 16 px')
        for f in sorted({*range(a['f0'], a['f1'], 3), a['f1'] - 1}):
            notes = layout.note_capsules(solved.film, solved.channels, solved.poses[f], f, solved.fps)
            for node, capsule in notes:
                gap = layout.capsule_gap(r, capsule)
                key = (a['kind'], a['index'], a.get('shot'), node)
                if gap < 24 and key not in seen:
                    seen.add(key)
                    rep.add('O02', f'{name} f{f}', f"\"{a['text']}\" crowds the annotation {node}",
                            'move the chip anchor or retime the annotation', round(gap, 1), '>= 24 px')
        if a['kind'] == 'chip':
            chip = chips[a['index']]
            anchor = chip.get('anchor')
            if anchor and not chip.get('pos'):
                world = layout.anchor_point(solved.film, anchor)
                reach = max(layout.point_rect(camera.project(solved.poses[f], world), r)
                            for f in range(a['f0'], a['f1'], 3))
                if reach > layout.MAX_REACH + 1:
                    rep.add('O03', name, 'chip is far from its anchor', 'check the anchor', round(reach),
                            '<= 260 px')
    for i, chip in enumerate(chips):
        f0, f1 = solved.frame(chip['t0']), solved.frame(chip['t1'])
        cuts = [s['id'] for s in solved.shots if f0 < s['f0'] < f1]
        if cuts and chip.get('pos'):
            rep.add('O05', f'chips[{i}]', f'one fixed position for a chip that spans cuts at {", ".join(cuts)}',
                    'use "anchor" so every shot gets its own layout')

VERB_CHANNELS = {
    'show': 'visible', 'hide': 'visible', 'ghost': 'ghost', 'pulse': 'blink',
    'extract': 'loc', 'assemble': 'loc', 'draw': 'grow', 'deflect': 'sag',
    'twist': 'rot_z', 'creep': 'loc', 'count_up': 'grow', 'flow': 'grow',
}

def check_activity(rep, solved):
    fps, total = solved.fps, solved.total
    blk_by_id = {b['id']: b for b in getattr(solved, 'blocks', []) or []}
    block_only = bool(blk_by_id) and not solved.film.get('world', {}).get('module')
    valid_nodes = blocks.valid_cue_nodes(solved.film) if block_only else None
    spans = []
    for c in solved.film['cues']:
        verb = c['verb']
        if verb == 'pulse' and c.get('hz', 1.0) > 3:
            rep.add('A02', f"cues @{c['at']:.2f}", 'pulse faster than 3 Hz can trigger seizures', 'set hz <= 3',
                    c['hz'], '<= 3 Hz')
        if block_only:
            node = str(c.get('node', ''))
            parts = node.split('.')
            root = parts[0]
            node_ok = (node in valid_nodes) or (len(parts) >= 2 and parts[-1].isdigit() and '.'.join(parts[:-1]) in valid_nodes)
            if not node_ok or root not in blk_by_id:
                continue
            spec_name = blk_by_id[root]['type']
            spec = blocks.REGISTRY.get(spec_name)
            need_ch = VERB_CHANNELS.get(verb)
            if spec and need_ch and need_ch not in spec.channels:
                if need_ch in ('grow', 'sag'):
                    rep.add('A01', f"cues @{c['at']:.2f}", f'{verb} has no part to animate on a {spec_name}',
                            f'target a block that supports "{need_ch}" (SKILLS/04-motion.md) or pick another verb',
                            level='warn')
                continue
        f0 = solved.frame(c['at'])
        dur = c.get('dur', compiler.cues.VERBS[verb][1])
        if verb == 'assemble':                    # the last part starts (count-1)*stagger later
            dur += c.get('stagger', 0.0) * (c.get('count', 1) - 1)
        spans.append((f0, f0 + max(1, timing.frame_of(dur, fps))))
    end = 0
    for f0, f1 in sorted(spans) + [(total, total)]:
        if f0 - end > 2.5 * fps:
            rep.add('A01', f'{end / fps:.1f}-{f0 / fps:.1f} s', 'dead air: no cue is running', 'add a cue here',
                    round((f0 - end) / fps, 2), '<= 2.5 s')
        end = max(end, f1)

TEMPLATE_TITLE = 'مهاربند کنسول'
_TEMPLATE_COPY_CACHE = None


def _template_texts():
    global _TEMPLATE_COPY_CACHE
    if _TEMPLATE_COPY_CACHE is not None:
        return _TEMPLATE_COPY_CACHE
    tpl_path = SDK.parent / 'projects' / '_template' / 'film.json'
    texts = {'beats': set(), 'subs': set(), 'chips': set()}
    if tpl_path.is_file():
        try:
            tpl = json.loads(tpl_path.read_text(encoding='utf-8'))
            texts['beats'] = {b.get('title', '').strip() for b in tpl.get('beats', []) if b.get('title')}
            texts['subs'] = {s.get('text', '').strip() for s in tpl.get('subs', []) if s.get('text')}
            texts['chips'] = {c.get('text', '').strip() for c in tpl.get('chips', []) if c.get('text')}
        except Exception:
            pass
    _TEMPLATE_COPY_CACHE = texts
    return texts


def check_template_guard(rep, film, project=None):
    rep.ran.add('K02')
    meta = film.get('meta') or {}
    is_tpl_dir = project is not None and Path(project).name == '_template'
    if is_tpl_dir:
        return
    if meta.get('template') is True:
        rep.add('K02', 'meta.template', 'project still carries template: true',
                'remove "template": true from meta in film.json')
    title = str(meta.get('title') or '')
    if title == TEMPLATE_TITLE:
        rep.add('K02', 'meta.title', 'project still uses the template title',
                'replace meta.title with your own film title')
    if 'TODO' in title:
        rep.add('K02', 'meta.title', 'meta.title still contains a TODO placeholder',
                'replace TODO in meta.title with your real film title')
    tpl = _template_texts()
    for i, b in enumerate(film.get('beats', [])):
        t = str(b.get('title') or '').strip()
        c = str(b.get('claim') or '').strip()
        if 'TODO' in t or 'TODO' in c:
            rep.add('K02', f'beats[{i}]', 'beat still contains a TODO placeholder',
                    f'replace TODO in beats[{i}] with your own beat title/claim')
        elif t and t in tpl['beats']:
            rep.add('K02', f'beats[{i}].title', 'beat title is copied verbatim from projects/_template',
                    f'write an original title for beats[{i}]')
    for i, s in enumerate(film.get('subs', [])):
        t = str(s.get('text') or '').strip()
        if 'TODO' in t:
            rep.add('K02', f'subs[{i}]', 'subtitle still contains a TODO placeholder',
                    f'replace TODO in subs[{i}].text with your narration subtitle')
        elif t and t in tpl['subs']:
            rep.add('K02', f'subs[{i}].text', 'subtitle is copied verbatim from projects/_template',
                    f'write original subtitle text for subs[{i}]')
    for i, c in enumerate(film.get('chips', [])):
        t = str(c.get('text') or '').strip()
        if 'TODO' in t:
            rep.add('K02', f'chips[{i}]', 'chip still contains a TODO placeholder',
                    f'replace TODO in chips[{i}].text with your own label')
        elif t and t in tpl['chips']:
            rep.add('K02', f'chips[{i}].text', 'chip text is copied verbatim from projects/_template',
                    f'write an original label for chips[{i}]')
    for i, t_item in enumerate(film.get('titles') or []):
        if 'TODO' in str(t_item.get('text') or ''):
            rep.add('K02', f'titles[{i}]', 'title still contains a TODO placeholder',
                    f'replace TODO in titles[{i}].text with your own title')


def _block_world_box(entry):
    kind = entry.get('type')
    if kind not in blocks.REGISTRY:
        return None
    params = blocks.resolve_params(kind, entry.get('params'))
    (x0, y0, z0), (x1, y1, z1) = blocks.REGISTRY[kind].bounds(params)
    ax, ay, az = entry.get('at', [0.0, 0.0, 0.0])
    return (ax + x0, ax + x1, ay + y0, ay + y1, az + z0, az + z1)


def _xy_overlap(a, b, tol=0.0):
    return (a[0] - tol <= b[1] and a[1] + tol >= b[0] and
            a[2] - tol <= b[3] and a[3] + tol >= b[2])


def check_architecture(rep, film):
    """Architectural & structural-physics sanity checks (ARCH01..ARCH05)."""
    raw_blocks = film.get('world', {}).get('blocks') or []
    if not raw_blocks:
        return
    resolved = []
    for entry in raw_blocks:
        box = _block_world_box(entry)
        if box is not None:
            resolved.append((entry, blocks.resolve_params(entry['type'], entry.get('params')), box))

    SUPPORT_TYPES = {'rc_building', 'plinth', 'slab', 'bridge_bearing', 'column', 'pier', 'primitive', 'wall_opening', 'shear_wall'}

    for entry, p, box in resolved:
        bid = entry.get('id', '?')
        kind = entry.get('type')
        x0, x1, y0, y1, z0, z1 = box

        if kind == 'rc_building':
            sh = float(p.get('storey_h', 3.2))
            if sh < 1.2 or sh > 6.0:
                rep.add('ARCH03', f'world.blocks.{bid}',
                        f'storey_h={sh:.2f} is outside valid floor-to-floor range [1.2, 6.0]',
                        'set storey_h between 1.6 (maquette scale) and 4.2 (full scale)', measured=sh, limit=6.0)
            if z0 > 0.25:
                def _support_z(o_entry, o_p, o_box):
                    zs = [o_box[5]]
                    if o_entry.get('type') == 'rc_building':
                        zs.append(o_entry['at'][2] + blocks.rc_height(o_p))
                    return zs
                has_base = any(
                    o_entry.get('id') != bid and o_entry.get('type') in SUPPORT_TYPES
                    and _xy_overlap(box, o_box, tol=0.1)
                    and any(abs(sz - z0) <= 0.45 for sz in _support_z(o_entry, o_p, o_box))
                    for o_entry, o_p, o_box in resolved
                )
                if not has_base:
                    rep.add('ARCH02', f'world.blocks.{bid}',
                            f'rc_building "{bid}" floats at z={z0:.2f}m with no plinth or structural support beneath it',
                            'lower at[2] to 0.0 or place a plinth/slab directly beneath its footprint', measured=z0, limit=0.25)

        elif kind == 'acrylic_pool':
            L_span, W_pool, H_pool = p['size']
            bt = float(p.get('bottom_thick', 0.30))
            if H_pool > 0 and (L_span / H_pool) > 12.0:
                rep.add('ARCH03', f'world.blocks.{bid}',
                        f'acrylic_pool span/depth ratio {L_span / H_pool:.1f} exceeds structural acrylic limit 12.0',
                        'increase pool height or shorten span', measured=round(L_span / H_pool, 2), limit=12.0)
            if L_span > 4.0 and bt < 0.12:
                rep.add('ARCH03', f'world.blocks.{bid}',
                        f'acrylic_pool bottom_thick={bt:.2f}m is too thin for a {L_span:.1f}m span (min 0.12m)',
                        'set bottom_thick >= 0.20m for realistic cast-acrylic structural slab', measured=bt, limit=0.12)

            if z0 > 0.5:
                end_w = (x0 - 0.5, x0 + 0.8, y0, y1, z0 - 0.6, z1)
                end_e = (x1 - 0.8, x1 + 0.5, y0, y1, z0 - 0.6, z1)
                sup_w = any(
                    o_entry.get('id') != bid and o_entry.get('type') in SUPPORT_TYPES
                    and _xy_overlap(end_w, o_box, tol=0.25)
                    and o_box[5] >= z0 - 0.6 and o_box[4] <= z1
                    for o_entry, _, o_box in resolved
                )
                sup_e = any(
                    o_entry.get('id') != bid and o_entry.get('type') in SUPPORT_TYPES
                    and _xy_overlap(end_e, o_box, tol=0.25)
                    and o_box[5] >= z0 - 0.6 and o_box[4] <= z1
                    for o_entry, _, o_box in resolved
                )
                if not (sup_w and sup_e):
                    missing = []
                    if not sup_w:
                        missing.append('west (-x)')
                    if not sup_e:
                        missing.append('east (+x)')
                    rep.add('ARCH02', f'world.blocks.{bid}',
                            f'elevated acrylic_pool "{bid}" has no structural support on {" and ".join(missing)} end(s)',
                            'seat both ends of the pool onto towers, corbels, or bridge_bearing supports')

            if L_span > 2.5:
                mid_box = (x0 + 1.0, x1 - 1.0, y0 + 0.25, y1 - 0.25, z0 + 0.35, z1 - 0.1)
                for o_entry, _, o_box in resolved:
                    if o_entry.get('id') == bid or o_entry.get('type') not in ('rc_building', 'wall_opening', 'shear_wall', 'penthouse'):
                        continue
                    top = o_box[5]
                    if o_entry.get('type') == 'rc_building':
                        # bounds include railing headroom, and railings/parapets auto-clip at pools:
                        # only the structure up to the parapet can really intrude into the water.
                        op = blocks.resolve_params('rc_building', o_entry.get('params'))
                        top = o_box[4] + blocks.rc_height(op) + (0.38 if op.get('roof') else 0.0)
                        # one END of a roof-level pool may sit in a recess of the roof (the builder notches it)
                        seated = min(x1, o_box[1]) - max(x0, o_box[0])
                        if (top - 0.6 <= z1 <= top + 1.5 and seated <= 0.3 * L_span
                                and not o_box[0] < (x0 + x1) / 2 < o_box[1]):
                            continue
                    if _xy_overlap(mid_box, o_box, tol=-0.05) and top > mid_box[4] and o_box[4] < mid_box[5]:
                        rep.add('ARCH01', f'world.blocks.{bid}',
                                f'block "{o_entry.get("id")}" penetrates the clear interior water channel of acrylic_pool "{bid}"',
                                'adjust block spacing or pool span so buildings only engage the pool ends')

        elif kind == 'penthouse':
            if not p.get('door', True):
                rep.add('ARCH05', f'world.blocks.{bid}',
                        f'rooftop penthouse "{bid}" has door=False (no stair/elevator access door)',
                        'set door=True and door_side facing the roof deck')

        elif kind == 'bridge_bearing':
            has_below = z0 <= 0.25 or any(
                o_entry.get('id') != bid and o_entry.get('type') in SUPPORT_TYPES
                and _xy_overlap(box, o_box, tol=0.35)
                and o_box[5] >= z0 - 0.45 and o_box[4] < z0 + 0.1
                for o_entry, _, o_box in resolved
            )
            has_above = any(
                o_entry.get('id') != bid and o_entry.get('type') in ('acrylic_pool', 'slab', 'rc_building', 'primitive')
                and _xy_overlap(box, o_box, tol=0.45)
                and o_box[4] <= z1 + 0.45 and o_box[5] > z1 - 0.1
                for o_entry, _, o_box in resolved
            )
            if not has_below:
                rep.add('ARCH04', f'world.blocks.{bid}',
                        f'bridge_bearing "{bid}" at z={z0:.2f}m has no supporting tower/corbel beneath it',
                        'seat bridge_bearing directly onto a tower ledge, corbel, or plinth')
            if not has_above:
                rep.add('ARCH04', f'world.blocks.{bid}',
                        f'bridge_bearing "{bid}" carries no span or pool directly above its top plate (z={z1:.2f}m)',
                        'align acrylic_pool or bridge soffit onto bridge_bearing top anchor')


def level1(rep, film, words=None, project=None):
    """Returns the solved film, or None when the data cannot be solved."""
    meta = film.get('meta') or {}
    if meta.get('engine') not in ('blender', 'three'):
        rep.add('K01', 'meta.engine', 'engine is missing', 'set meta.engine to "blender" or "three"',
                meta.get('engine'), 'blender | three')
        film = dict(film, meta=dict(meta, engine='blender'))
    try:
        solved = compiler.Film(film, words)
    except compiler.CompileError as exc:
        for p in exc.problems:
            rep.add('SCHEMA', p['where'], p['message'], p['fix'])
        return None
    rep.ran.update(CHECKS[1])
    check_template_guard(rep, film, project)
    check_timing(rep, solved)
    check_cinematography(rep, solved)
    check_text(rep, solved)
    check_activity(rep, solved)
    check_architecture(rep, film)
    return solved

# ------------------------------------------------------------------ level 2
def bpy_command(script, args):
    """Command that runs `script` inside Blender, or None when no Blender is available."""
    blender = os.environ.get('BLENDER_BIN')
    if blender:
        return [blender, '-b', '--factory-startup', '--python-exit-code', '1', '-P', str(script), '--', *args]
    for python in (os.environ.get('VE_BPY_PYTHON'), sys.executable):
        if python and subprocess.run([python, '-c', 'import bpy'], capture_output=True).returncode == 0:
            return [python, str(script), '--', *args]
    return None

def run_bpy(script, args, log):
    command = bpy_command(script, args)
    if command is None:
        raise CouldNotRun('no Blender: set BLENDER_BIN, or VE_BPY_PYTHON to a Python with bpy')
    with open(log, 'w', encoding='utf-8') as out:
        code = subprocess.run(command, stdout=out, stderr=subprocess.STDOUT).returncode
    if code:
        tail = Path(log).read_text(encoding='utf-8', errors='replace')[-1500:]
        raise CouldNotRun(f'{Path(script).name} exited {code}:\n{tail}')

def lint_versions(rep, project, film):
    """M02: version branches live in compat.py only; world.module stays a world module."""
    rep.ran.add('M02')
    for path in sorted([*(SDK / 'mograph/blender').glob('*.py'), *HERE.glob('*.py')]):
        if path.name == 'compat.py':
            continue
        for number, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
            code = line.split('#')[0]
            if re.search(r'bpy\.app\.version\b', code) and not re.search(r"""['"]bpy\.app\.version['"]""", code) \
                    and not code.lstrip().startswith(('r\'', 'if re.search')):
                rep.add('M02', f'{path.name}:{number}', 'version branch outside compat.py', 'move it to compat.py')
    module = Path(project) / film.get('world', {}).get('module', 'scene.py')
    if module.is_file():
        for p in schema.lint_world(module.read_text(encoding='utf-8')):
            rep.add('M02', p['where'], p['message'], p['fix'])

def level2(rep, project, work, film):
    lint_versions(rep, project, film)
    out = Path(work) / 'l2.json'
    if film.get('meta', {}).get('engine') == 'three':
        compiled = compiler.compile_project(project, with_plates=False)
        comp_path = Path(work) / 'compiled_l2.json'
        comp_path.write_text(json.dumps(compiled), encoding='utf-8')
        script = SDK / 'mograph/three_scene/doctor_three.mjs'
        res = subprocess.run(['node', str(script), str(comp_path), str(out)],
                             cwd=str(script.parent), capture_output=True, text=True)
        if res.returncode != 0 or not out.exists():
            for check in CHECKS[2]:
                if check != 'M02':
                    rep.skip(check, res.stderr.strip() or f'doctor_three exit {res.returncode}')
            return {}
    else:
        try:
            run_bpy(SDK / 'mograph/blender/doctor_bpy.py', [str(project), str(out)], Path(work) / 'l2.log')
        except CouldNotRun as exc:
            for check in CHECKS[2]:
                if check != 'M02':
                    rep.skip(check, str(exc))
            return {}
    data = json.loads(out.read_text(encoding='utf-8'))
    rep.ran.update(CHECKS[2])
    rep.findings += data.pop('findings')
    for check in data.pop('unimplemented', []):
        rep.skip(check, f"not implemented for engine={film.get('meta', {}).get('engine')}")
    return data

# ------------------------------------------------------------------ level 3
def load_grey(path):
    from PIL import Image
    return Image.open(path).convert('L').resize((270, 480), Image.BILINEAR)

def mean_diff(a, b):
    from PIL import ImageChops, ImageStat
    return ImageStat.Stat(ImageChops.difference(a, b)).mean[0]

def alternating(a, b, c):
    """Share of pixels where the middle frame jumps away from both neighbours, which agree with each other."""
    from PIL import ImageChops
    lut = [255 if v > FLICKER_DELTA else 0 for v in range(256)]
    up = ImageChops.darker(ImageChops.subtract(b, a).point(lut), ImageChops.subtract(b, c).point(lut))
    down = ImageChops.darker(ImageChops.subtract(a, b).point(lut), ImageChops.subtract(c, b).point(lut))
    steady = ImageChops.difference(a, c).point([0 if v > FLICKER_DELTA else 255 for v in range(256)])
    hit = ImageChops.darker(ImageChops.lighter(up, down), steady)
    return hit.histogram()[255] / (hit.width * hit.height)

def analyse(rep, frames, numbers, step, shots, fps, label=''):
    """frames: {timeline frame (1 based): path}.  Checks R01-R03 inside every shot."""
    from PIL import ImageStat
    worst_flicker = 0.0
    frozen = 0.0
    for shot in shots:
        inside = [n for n in numbers if shot['f0'] < n <= shot['f1']]
        images = [load_grey(frames[n]) for n in inside]
        still, run, triples = 0, 0, 0
        for i, image in enumerate(images):
            std = ImageStat.Stat(image).stddev[0]
            if std < 4:
                rep.add('R02', f"{shot['id']} f{inside[i] - 1}{label}", 'blank frame', 'check camera and visibility',
                        round(std, 2), '>= 4')
                break
        for i in range(1, len(images)):
            same = inside[i] - inside[i - 1] == step and mean_diff(images[i - 1], images[i]) < 0.15
            run = run + 1 if same else 0
            still = max(still, run)
        frozen = max(frozen, still * step / fps)
        if still * step / fps > 1.0:
            rep.add('R01', shot['id'] + label, 'picture is frozen', 'move the camera or add a cue',
                    f'{still * step / fps:.2f} s', '<= 1.0 s')
        for i in range(len(images) - 2):
            if inside[i + 2] - inside[i] != 2 * step:
                triples = 0
                continue
            share = alternating(images[i], images[i + 1], images[i + 2])
            worst_flicker = max(worst_flicker, share)
            triples = triples + 1 if share > FLICKER_PIXELS else 0
            if triples >= 3:
                rep.add('R03', f"{shot['id']} f{inside[i + 1] - 1}{label}", 'flicker (z-fighting?)',
                        'separate coplanar surfaces', f'{share:.2%} of pixels', '<= 0.5%')
                break
    return {'worst_alternating_share': round(worst_flicker, 5), 'longest_still_s': round(frozen, 3)}

def audio_length(path):
    if not shutil.which('ffprobe'):
        return None
    out = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', str(path)],
                         capture_output=True, text=True).stdout.strip()
    return float(out) if out else None

def level3(rep, project, solved, work, frames_out=None, eevee_shots=4):
    """Draft frames of the whole film plus EEVEE runs of 5 consecutive frames inside the first shots."""
    info = {}
    try:
        plates_ok = __import__('PIL') is not None
    except ImportError:
        plates_ok = False
    if not plates_ok:
        for check in CHECKS[3]:
            rep.skip(check, 'Pillow is needed to read the frames')
        return info
    out = Path(frames_out or Path(work) / 'out')
    pipeline = SDK / 'mograph/blender/pipeline.py'
    name = solved.film['meta']['id']
    engine = solved.film.get('meta', {}).get('engine', 'blender')
    base = ['--project', str(project), '--out', str(out), '--audio', 'none']
    try:
        if engine == 'three':
            from . import three_film
            three_film.render_project(project, mode='draft', out_root=out, size=(270, 480),
                                      audio_mode='none', stage='render', with_plates=False)
        else:
            run_bpy(pipeline, [*base, '--mode', 'draft', '--stage', 'render', '--fresh'], Path(work) / 'l3.log')
    except (CouldNotRun, RuntimeError, OSError) as exc:
        for check in CHECKS[3]:
            rep.skip(check, str(exc))
        return info
    folder = out / name / 'draft' / 'frames'
    numbers = list(range(1, solved.total + 1, 2))
    frames = {n: folder / f'f{n:05d}.png' for n in numbers}
    missing = [n for n, p in frames.items() if not p.is_file()]
    rep.ran.update(CHECKS[3])
    if missing:
        rep.add('R04', 'draft', 'frames are missing', 'render again', len(missing), 0)
        numbers = [n for n in numbers if n not in missing]
    info['draft'] = analyse(rep, frames, numbers, 2, solved.shots, solved.fps)
    info['draft']['frames'] = len(numbers)

    narration = Path(project) / solved.film['meta'].get('narration', 'assets/narration.mp3')
    if not narration.is_file():
        rep.skip('R04-audio', f'{narration.name} is not in the project: audio duration was not compared '
                              '(frame count was)')
    else:
        seconds = audio_length(narration)
        if seconds is None:
            rep.skip('R04-audio', 'ffprobe is not available')
        elif abs(seconds - solved.film['meta']['duration']) > 1.0:
            rep.add('R04', 'narration', 'audio and film lengths differ', 'fix meta.duration or the file',
                    round(seconds, 2), solved.film['meta']['duration'])

    if engine != 'three':
        stills = {}
        for shot in solved.shots[:eevee_shots]:
            mid = (shot['f0'] + shot['f1']) // 2
            try:
                run_bpy(pipeline, [*base, '--mode', 'turbo', '--stills',
                                   ','.join(f'{(mid + k) / solved.fps:.5f}' for k in range(-2, 3)),
                                   '--size', '270x480'], Path(work) / 'l3_eevee.log')
            except CouldNotRun as exc:
                rep.skip('R03-eevee', str(exc))
                break
            for k in range(-2, 3):
                stills[mid + k + 1] = out / name / 'turbo' / 'stills' / f'still_{(mid + k) / solved.fps:07.2f}.png'
        else:
            if stills:
                info['eevee'] = analyse(rep, stills, sorted(stills), 1, solved.shots[:eevee_shots], solved.fps,
                                        ' (EEVEE)')
                info['eevee']['frames'] = len(stills)
    return info

# ------------------------------------------------------------------ entry
def run(project, level=3, work=None, frames_out=None):
    """Returns the report dictionary (and raises CouldNotRun when film.json is unreadable)."""
    project = Path(project).resolve()
    try:
        film = compiler.read(project)
        words = timing.load_words(project)
    except (OSError, ValueError) as exc:
        raise CouldNotRun(f'cannot read {project / "film.json"}: {exc}') from exc
    if not compiler.is_film(film):
        raise CouldNotRun('film.json has no shots')
    rep, info = Report(), {}
    temp = None if work else tempfile.TemporaryDirectory(prefix='ve_doctor_')
    work = Path(work or temp.name)
    work.mkdir(parents=True, exist_ok=True)
    try:
        solved = level1(rep, film, words, project)
        for n in (2, 3):
            if n > level:
                for check in CHECKS[n]:
                    rep.skip(check, f'level {n} was not requested')
            elif solved is None:
                for check in CHECKS[n]:
                    rep.skip(check, 'film.json could not be solved')
            elif n == 2:
                info['l2'] = level2(rep, project, work, film)
            else:
                info['l3'] = level3(rep, project, solved, work, frames_out)
    finally:
        if temp:
            temp.cleanup()
    levels = {}
    for n, checks in CHECKS.items():
        ids = set(checks) | ({'SCHEMA'} if n == 1 else set())
        skipped = [s for s in rep.skipped if s['id'].split('-')[0] in checks]
        failed = any(f['id'] in ids and f['level'] == 'error' for f in rep.findings)
        levels[str(n)] = 'FAIL' if failed else 'SKIPPED' if not rep.ran & set(checks) else \
            'PASS (partly SKIPPED)' if skipped else 'PASS'
    errors = sum(f['level'] == 'error' for f in rep.findings)
    return {'film': film['meta'].get('id'), 'levels': levels,
            'summary': {'errors': errors, 'warnings': len(rep.findings) - errors, 'skipped': len(rep.skipped)},
            'checks': {c: ('FAIL' if c in rep.ids() else 'SKIPPED' if any(s['id'] == c for s in rep.skipped)
                           else 'WARN' if c in rep.ids('warning') else 'PASS') for n in CHECKS for c in CHECKS[n]},
            'findings': rep.findings, 'skipped': rep.skipped, 'measurements': info}

def text(report):
    lines = [f"ve_doctor {report['film']}: " + '  '.join(f'L{n} {v}' for n, v in report['levels'].items())]
    for f in report['findings']:
        lines.append(f"  [{f['level']}] {f['id']} {f['where']}: {f['message']} (measured {f['measured']}, "
                     f"limit {f['limit']}) -> {f['fix']}")
    for s in report['skipped']:
        lines.append(f"  [SKIPPED] {s['id']}: {s['reason'].splitlines()[0]}")
    s = report['summary']
    lines.append(f"{s['errors']} errors, {s['warnings']} warnings, {s['skipped']} skipped")
    return '\n'.join(lines)


def auto_fix(project):
    """Auto-fix unambiguous timing/pulse defects in film.json: shot gaps, blink hz > 3, fast subs."""
    fp = Path(project).resolve() / 'film.json'
    film = json.loads(fp.read_text(encoding='utf-8'))
    changes = []
    # 1. Close shot gaps / overlaps cleanly
    shots = film.get('shots') or []
    if shots:
        if abs(shots[0].get('t0', 0.0)) > 1e-4:
            shots[0]['t0'] = 0.0
            changes.append('snapped shot[0].t0 to 0.0')
        for i in range(1, len(shots)):
            prev_end = shots[i - 1]['t1']
            if abs(shots[i]['t0'] - prev_end) > 1e-4:
                shots[i]['t0'] = prev_end
                changes.append(f"snapped {shots[i].get('id', i)}.t0 to {prev_end}")
        dur = film.get('meta', {}).get('duration')
        if dur and abs(shots[-1]['t1'] - dur) > 1e-4:
            shots[-1]['t1'] = dur
            changes.append(f"aligned last shot t1 to meta.duration={dur}")
    # 2. Clamp blink hz <= 3.0
    for i, cue in enumerate(film.get('cues') or []):
        if cue.get('verb') in ('pulse', 'blink') and float(cue.get('hz', 1.0)) > LIMITS['pulse_max_hz']:
            old = cue['hz']
            cue['hz'] = LIMITS['pulse_max_hz']
            changes.append(f"clamped cue[{i}] {cue['verb']} hz {old} -> {cue['hz']}")
    # 3. Extend overly fast subtitles without overlapping next subtitle
    subs = film.get('subs') or []
    max_cps = LIMITS['sub_max_cps']
    for i, sub in enumerate(subs):
        if 't0' in sub and 't1' in sub and 'text' in sub:
            needed = len(sub['text'].strip()) / max_cps
            dur_s = sub['t1'] - sub['t0']
            if dur_s < needed:
                cap = subs[i + 1]['t0'] - 0.04 if i + 1 < len(subs) and 't0' in subs[i + 1] else film['meta']['duration']
                new_t1 = round(min(cap, sub['t0'] + needed + 0.05), 3)
                if new_t1 > sub['t1']:
                    sub['t1'] = new_t1
                    changes.append(f"extended sub[{i}].t1 to {new_t1}")
    if changes:
        fp.write_text(json.dumps(film, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return changes
