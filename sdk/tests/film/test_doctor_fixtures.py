"""One minimal broken film per ve_doctor check ID, its fixed twin, and the pre-P4 regression gate."""
import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import film_fixtures as F
from mograph.film import doctor

HAS_BPY = bool(os.environ.get('BLENDER_BIN')) or importlib.util.find_spec('bpy') is not None
os.environ.setdefault('VE_BPY_PYTHON', sys.executable)


def level1(data):
    rep = doctor.Report()
    doctor.level1(rep, data)
    return rep


def shots(*rows):
    """rows: (t0, t1, grammar, extra)."""
    return [dict({'id': f'S{i:02d}', 't0': a, 't1': b, 'grammar': g, 'target': 'pier'}, **extra)
            for i, (a, b, g, extra) in enumerate(rows, 1)]


def seconds(duration, *rows, **changes):
    meta = dict(F.BASE['meta'], duration=duration)
    cues = [{'at': 0, 'verb': 'pulse', 'node': 'n', 'dur': duration}]
    return F.film(**{'meta': meta, 'beats': [{'id': 'all', 't0': 0, 't1': duration}], 'shots': shots(*rows),
                     'cues': cues, **changes})


A = (0, 3, 'column_push', {})
B = (3, 6, 'sag_closeup', {'az': [10, 2]})
LONG = 'این یک زیرنویس بسیار طولانی است که '
SUB = [{'t0': 0, 't1': 3, 'text': 'سلام دنیا'}]

L1 = {
    'K01': (F.film(meta={k: v for k, v in F.BASE['meta'].items() if k != 'engine'}), F.film()),
    'K02': (F.film(meta={**F.BASE['meta'], 'template': True}), F.film()),
    'T01': (seconds(6, A, (3.5, 6, 'sag_closeup', {'az': [10, 2]})), seconds(6, A, B)),
    'T02': (F.film(titles=[{'t0': 0, 't1': 5, 'text': 'عنوان'}]), F.film(titles=[{'t0': 0, 't1': 6, 'text': 'عنوان'}])),
    'T03': (F.film(subs=[{'t0': 0, 't1': 0.5, 'text': 'سلام'}]), F.film(subs=SUB)),
    'T04': (F.film(subs=[{'t0': 0, 't1': 6, 'text': LONG * 3}]), F.film(subs=SUB)),
    'C01': (seconds(6, (0, 1.5, 'column_push', {}), (1.5, 6, 'sag_closeup', {'az': [10, 2]})), seconds(6, A, B)),
    'C02': (seconds(10, (0, 5, 'column_push', {}), (5, 10, 'sag_closeup', {'az': [10, 2]})),
            seconds(9, (0, 4.5, 'column_push', {}), (4.5, 9, 'sag_closeup', {'az': [10, 2]}))),
    'C03': (seconds(6, A, (3, 6, 'column_push', {'az': [-10, -20]})), seconds(6, A, B)),
    'C04': (seconds(6, (0, 3, 'orbit_wide', {}), B), seconds(9, (0, 3, 'orbit_wide', {}), B,
            (6, 9, 'low_hero', {}))),
    'C05': (seconds(6, A, (3, 6, 'free_corner', {'az': [31, 27], 'el': [8, 8]})),
            seconds(6, A, (3, 6, 'free_corner', {'az': [-20, -26], 'el': [8, 8]}))),
    'C07': (F.film(), F.film()),        # the solver frames every target: the broken side breaks the solver
    'C08': (F.film(targets={'pier': {'boxes': [[[-6, 0, 0], [6, 0.1, 0.2]]]}}), F.film()),
    'C09': (seconds(6, A, (3, 6, 'sag_closeup', {'az': [10, 10], 'el': [7, 7]})), seconds(6, A, B)),
    'C10': (seconds(6, A, (3, 6, 'sag_closeup', {'az': [10, 2], 'el': [-20, -20]})), seconds(6, A, B)),
    'O01': (F.film(subs=SUB * 2), F.film(subs=SUB)),
    'O02': (F.film(subs=SUB, annotations={'x': {'lines': [[[0, 0, -0.6], [0, 0, 0.2]]], 'radius': 2.5,
                                              't': [0, 6]}}), F.film(subs=SUB)),
    'O03': (F.film(chips=[{'t0': 0, 't1': 3, 'text': 'برچسب', 'anchor': 'far'}],
                   targets=dict(F.BASE['targets'], far={'points': [[40, 0, 2]]})),
            F.film(chips=[{'t0': 0, 't1': 3, 'text': 'برچسب', 'anchor': 'pier'}])),
    'O04': (F.film(chips=[{'t0': 0, 't1': 3, 'text': 'برچسب', 'pos': [0.01, 0.5]}]),
            F.film(chips=[{'t0': 0, 't1': 3, 'text': 'برچسب', 'pos': [0.5, 0.5]}])),
    'O05': (F.film(chips=[{'t0': 1, 't1': 5, 'text': 'برچسب', 'pos': [0.5, 0.5]}]),
            F.film(chips=[{'t0': 1, 't1': 3, 'text': 'برچسب', 'pos': [0.5, 0.5]}])),
    'A01': (F.film(cues=[{'at': 0, 'verb': 'show', 'node': 'n'}]), F.film()),
    'A02': (F.film(cues=[{'at': 0, 'verb': 'pulse', 'node': 'n', 'hz': 4, 'dur': 6}]), F.film()),
}
# C06 applies to films longer than 40 s
PLAN = [('column_push', 40), ('sag_closeup', 10), ('plan_top', 20), ('bolt_macro', -30)]


def coverage(cycle):
    rows = []
    for i in range(12):
        grammar, az = cycle[i % len(cycle)]
        rows.append((i * 3.5, (i + 1) * 3.5, grammar, {'az': [az, az - 6]}))
    return seconds(42, *rows)


L1['C06'] = (coverage(PLAN[:2]), coverage(PLAN))


class Level1(unittest.TestCase):
    def test_base_film_is_clean(self):
        self.assertEqual(level1(F.film()).ids(), set())

    def test_every_check_fires_and_its_fixed_twin_passes(self):
        self.assertEqual(set(L1), set(doctor.CHECKS[1]))
        for check, (broken, fixed) in L1.items():
            with self.subTest(check):
                broken = {**broken, 'shots': [{k: v for k, v in s.items() if v is not None} for s in broken['shots']]}
                if check == 'C07':
                    full = dict(left=0.0, right=1.0, top=0.0, bottom=1.0)
                    with mock.patch.dict(doctor.camera.SAFE, full):
                        report = level1(broken)
                else:
                    report = level1(broken)
                self.assertIn(check, report.ids(), report.findings)
                self.assertTrue(all(f['fix'] for f in report.findings))
                self.assertNotIn(check, level1(fixed).ids(), level1(fixed).findings)


def part(name, at, size, mat='b', flags=''):
    return f"box('{name}', {at}, {size}, {mat}{flags})"


NOTE, COLUMN = ', annotation=True', ', column=True'
MANY = '''for i in range(%d):     # unregistered, each with its own look: nothing can be batched
    at = (-0.6 + (i %% 40) * 0.03, -1.0 - (i // 40) * 0.03, -0.45)
    L.box(f'dot{i}', at, (0.01, 0.01, 0.01), a, bevel=0)['blink'] = i * 1e-4'''
SLOT = '''o = box('x', (0, -0.41, 1.0), (0.3, 0.1, 0.5), b)
o.material_slots[0].link = 'OBJECT'
o.material_slots[0].material = %s'''
L2 = {
    'G01': (part('face', (0.1, -0.35, 1.0), (0.4, 0.1, 0.6)), part('face', (0.1, -0.36, 1.0), (0.4, 0.1, 0.6))),
    'G02': (part('pane', (0.1, -0.35, 1.0), (0.4, 0.1, 0.6), 'glass'),
            part('pane', (0.1, -0.36, 1.0), (0.4, 0.1, 0.6), 'glass')),
    'G03': (part('face', (0.1, -0.352, 1.0), (0.4, 0.1, 0.6)), part('face', (0.1, -0.36, 1.0), (0.4, 0.1, 0.6))),
    'G04': (part('deep', (0, 0, -0.6), (0.9, 0.9, 0.4)), ''),
    'G05': (part('arrow', (0.4, 0, 1.0), (0.3, 0.05, 0.05), flags=NOTE),
            part('arrow', (0.7, 0, 1.0), (0.3, 0.05, 0.05), flags=NOTE)),
    'G06': (part('wall', (0, -2.0, 2.0), (6, 0.2, 5)), ''),
    'G07': (part('arrow', (0, -0.8, 1.0), (30, 0.05, 0.05), flags=NOTE),
            part('arrow', (0, -0.8, 1.0), (0.5, 0.05, 0.05), flags=NOTE)),
    'G08': (part('col', (0, 0, 3.0), (0.4, 0.4, 1.0), 'a', COLUMN), part('col', (0, 0, 2.5), (0.4, 0.4, 1.0), 'a', COLUMN)),
    'M01': (SLOT % 'a', part('x', (0, -0.41, 1.0), (0.3, 0.1, 0.5))),
    'M02': ('import bpy\nversion = bpy.app.version', 'import bpy'),
    'P01': (MANY % 620, MANY % 20),
}


@unittest.skipUnless(HAS_BPY, 'needs Blender')
class Level2(unittest.TestCase):
    def check(self, data, extra):
        with tempfile.TemporaryDirectory() as tmp:
            project = F.write(Path(tmp) / 'p', data, extra)
            rep = doctor.Report()
            doctor.level2(rep, project, tmp, data)
            self.assertEqual(rep.skipped, [])
            return rep

    def test_every_check_fires_and_its_fixed_twin_passes(self):
        self.assertEqual(set(L2), set(doctor.CHECKS[2]))
        for check, (broken, fixed) in L2.items():
            with self.subTest(check):
                level = 'warning' if check in ('G03', 'P01') else 'error'
                report = self.check(F.film(), broken)
                self.assertIn(check, report.ids(level), report.findings)
                twin = self.check(F.film(), fixed)
                self.assertNotIn(check, twin.ids(level), twin.findings)


class Level3(unittest.TestCase):
    SHOT = [{'id': 'S01', 'f0': 0, 'f1': 40}]

    def analyse(self, paint):
        from PIL import Image, ImageDraw
        with tempfile.TemporaryDirectory() as tmp:
            frames = {}
            for i, n in enumerate(range(1, 40, 2)):
                image = Image.new('L', (270, 480), 128)
                paint(ImageDraw.Draw(image), i)
                frames[n] = Path(tmp) / f'{n}.png'
                image.save(frames[n])
            rep = doctor.Report()
            doctor.analyse(rep, frames, sorted(frames), 2, self.SHOT, 24)
            return rep.ids()

    def test_frozen_blank_flicker(self):
        moving = lambda d, i: d.rectangle((i * 8, 100, i * 8 + 60, 200), fill=20)
        still = lambda d, i: d.rectangle((10, 100, 70, 200), fill=20)
        flicker = lambda d, i: (moving(d, i), d.rectangle((0, 300, 100, 340), fill=255 if i % 2 else 0))
        self.assertEqual(self.analyse(moving), set())
        self.assertIn('R01', self.analyse(still))
        self.assertIn('R02', self.analyse(lambda d, i: None))
        self.assertIn('R03', self.analyse(flicker))

    def test_completeness(self):
        from PIL import Image, ImageDraw
        film = F.film()
        solved = doctor.compiler.Film(film)
        for missing, expected in ((5, True), (0, False)):
            with self.subTest(missing=missing), tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp) / 'out/tiny_film/draft/frames'
                folder.mkdir(parents=True)
                for i, n in enumerate(range(1, solved.total + 1 - 2 * missing, 2)):
                    image = Image.new('L', (270, 480), 128)
                    ImageDraw.Draw(image).rectangle((i % 30 * 8, 100, i % 30 * 8 + 60, 200), fill=20)
                    image.save(folder / f'f{n:05d}.png')
                rep = doctor.Report()
                with mock.patch.object(doctor, 'run_bpy'):
                    doctor.level3(rep, tmp, solved, tmp, eevee_shots=0)
                self.assertEqual('R04' in rep.ids(), expected, rep.findings)
                self.assertIn('R04-audio', [s['id'] for s in rep.skipped])     # no narration: never silently green


class Regression(unittest.TestCase):
    """ve_doctor must reject the film as it was before P4."""
    OLD = Path(__file__).with_name('corner_column_v1')

    def test_old_corner_column_fails(self):
        film = json.loads((self.OLD / 'film.json').read_text(encoding='utf-8'))
        rep = level1(film)
        if HAS_BPY:
            with tempfile.TemporaryDirectory() as tmp:
                doctor.level2(rep, self.OLD, tmp, film)
        wanted = {'C01', 'C02', 'C04', 'C06', 'T02', 'O02'} | ({'G02'} if HAS_BPY else set())
        self.assertLessEqual(wanted, rep.ids(), rep.ids())


if __name__ == '__main__':
    unittest.main()
