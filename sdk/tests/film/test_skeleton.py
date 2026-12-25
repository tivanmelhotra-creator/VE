"""Reference-sheet skeleton: accuracy against a synthetic building whose dimensions are known.

The sheet is painted from the numbers below (flat shading, studio backdrop, FRONT|RIGHT|BACK|LEFT|TOP),
so every measurement the pipeline reports can be compared with ground truth in metres.
"""
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SDK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SDK))

try:
    import cv2
    import numpy as np
except ImportError:
    cv2 = None

PX = 16                                   # sheet pixels per metre
STOREY, STOREYS, SLAB = 3.2, 10, 0.45
ROOF = STOREY * STOREYS
DEPTH = 16.0
TOWERS = ((-18.0, -4.0), (4.0, 18.0))
PENTHOUSES = ((-12.0, -7.0, 1.0, 5.0), (8.0, 13.0, 1.0, 5.0))     # x0, x1, y0, y1 (y0..y1 towards the back)
PH_HEIGHT, RAIL = 4.0, 1.1
ROOF_DOOR = (-9.0, -7.8, 2.4)          # x0, x1, height: front face of the left penthouse, with a light rail across it
POOL = (-4.0, 4.0, ROOF - 3.2, ROOF)                              # x0, x1, z0, z1
PLINTH = (-21.0, 21.0, 2.4)                                       # x0, x1, height
PLINTH_DEPTH = 20.0
# typical storey of one tower, metres from its left edge: (kind, start, end)
BAYS = (('window', 0.8, 3.2), ('louver', 4.0, 5.6), ('window', 6.4, 8.8), ('balcony', 9.8, 13.2))

BACKDROP, CONCRETE, GLASS, FRAME = (228, 230, 232), (178, 184, 188), (62, 66, 74), (150, 154, 160)
WOOD, WATER, BASE = (84, 132, 186), (188, 168, 78), (120, 165, 205)
PANEL_W, PANEL_H = 50 * PX, 54 * PX
GROUND = PANEL_H - 6 * PX


def _rect(img, ox, oy, u0, v0, u1, v1, color):
    cv2.rectangle(img, (ox + round(u0 * PX), oy - round(v1 * PX)),
                  (ox + round(u1 * PX) - 1, oy - round(v0 * PX) - 1), color, -1)


def _facade(img, ox, h0, width):
    """One tower face of `width` metres starting at horizontal offset h0 from the panel centre."""
    _rect(img, ox, GROUND, h0, 0, h0 + width, ROOF, CONCRETE)
    for floor in range(STOREYS):
        z0, z1 = floor * STOREY + SLAB, (floor + 1) * STOREY
        for kind, a, b in BAYS:
            if b > width:
                continue
            if floor == 0:
                _rect(img, ox, GROUND, h0 + a, z0 - SLAB, h0 + b, z1 - SLAB, GLASS)
            elif kind == 'louver':
                _rect(img, ox, GROUND, h0 + a, z0, h0 + b, z1 - 0.05, WOOD)
                for i in range(1, 4):
                    s = a + i * (b - a) / 4
                    _rect(img, ox, GROUND, h0 + s - 0.06, z0, h0 + s + 0.06, z1 - 0.05, GLASS)
            else:
                _rect(img, ox, GROUND, h0 + a, z0, h0 + b, z1 - 0.3, GLASS)
                if kind == 'balcony':
                    _rect(img, ox, GROUND, h0 + a, z0 + 1.0, h0 + b, z0 + 1.15, FRAME)


def _railing(img, ox, h0, h1):
    _rect(img, ox, GROUND, h0, ROOF, h1, ROOF + RAIL, (214, 218, 220))
    _rect(img, ox, GROUND, h0, ROOF + RAIL - 0.12, h1, ROOF + RAIL, FRAME)
    for x in np.arange(h0 + 0.3, h1, 2.0):
        _rect(img, ox, GROUND, x, ROOF, x + 0.12, ROOF + RAIL, FRAME)


def _plinth(img, ox, half):
    _rect(img, ox, GROUND, -half, -PLINTH[2], half, 0, BASE)


def _elevation(name):
    img = np.full((PANEL_H, PANEL_W, 3), BACKDROP, np.uint8)
    ox = PANEL_W // 2
    if name in ('FRONT', 'BACK'):
        m = 1 if name == 'FRONT' else -1
        _plinth(img, ox, PLINTH[1])
        _rect(img, ox, GROUND, POOL[0], POOL[2], POOL[1], POOL[3], WATER)
        for x0, x1 in TOWERS:
            h0, h1 = sorted((m * x0, m * x1))
            _facade(img, ox, h0, h1 - h0)
            _railing(img, ox, h0, h1)
        for x0, x1, _, _ in PENTHOUSES:
            h0, h1 = sorted((m * x0, m * x1))
            _rect(img, ox, GROUND, h0, ROOF, h1, ROOF + PH_HEIGHT, CONCRETE)
        if name == 'FRONT':
            x0, x1, top = ROOF_DOOR
            _rect(img, ox, GROUND, x0, ROOF, x1, ROOF + top, (130, 134, 138))
            _rect(img, ox, GROUND, x0, ROOF + 1.5, x1, ROOF + 1.625, CONCRETE)
    else:
        m = 1 if name == 'RIGHT' else -1
        _plinth(img, ox, PLINTH_DEPTH / 2)
        _facade(img, ox, -DEPTH / 2, DEPTH)
        _railing(img, ox, -DEPTH / 2, DEPTH / 2)
        _, _, y0, y1 = PENTHOUSES[1 if name == 'RIGHT' else 0]
        h0, h1 = sorted((m * y0, m * y1))
        _rect(img, ox, GROUND, h0, ROOF, h1, ROOF + PH_HEIGHT, CONCRETE)
    return img


def _plan():
    img = np.full((PANEL_H, PANEL_W, 3), BACKDROP, np.uint8)
    ox, oy = PANEL_W // 2, PANEL_H // 2
    _rect(img, ox, oy, PLINTH[0], -PLINTH_DEPTH / 2, PLINTH[1], PLINTH_DEPTH / 2, BASE)
    for x0, x1 in TOWERS:
        _rect(img, ox, oy, x0, -DEPTH / 2, x1, DEPTH / 2, CONCRETE)
    _rect(img, ox, oy, POOL[0], -6.0, POOL[1], 6.0, WATER)
    for x0, x1, y0, y1 in PENTHOUSES:
        _rect(img, ox, oy, x0 - 0.2, y0 - 0.2, x1 + 0.2, y1 + 0.2, (132, 136, 140))
        _rect(img, ox, oy, x0, y0, x1, y1, CONCRETE)
    return img


def paint_sheet():
    panels = [_elevation(n) for n in ('FRONT', 'RIGHT', 'BACK', 'LEFT')] + [_plan()]
    line = np.full((PANEL_H, 3, 3), (120, 120, 120), np.uint8)
    row = []
    for p in panels:
        row += [p, line]
    img = np.hstack(row[:-1])
    noise = np.random.default_rng(7).normal(0, 0.8, img.shape)
    return np.clip(img + noise, 0, 255).astype(np.uint8)


def expected_openings(kind):
    """(x0, x1, z0, z1) of every typical-floor module of one kind on the FRONT face."""
    out = []
    for x0, _ in TOWERS:
        for floor in range(1, STOREYS):
            z0, z1 = floor * STOREY + SLAB, (floor + 1) * STOREY
            top = z1 - 0.05 if kind == 'louver' else z1 - 0.3
            out += [(x0 + a, x0 + b, z0, top) for k, a, b in BAYS if k == kind]
    return out


def iou(a, b):
    w = min(a[1], b[1]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[2], b[2])
    if w <= 0 or h <= 0:
        return 0.0
    inter = w * h
    return inter / ((a[1] - a[0]) * (a[3] - a[2]) + (b[1] - b[0]) * (b[3] - b[2]) - inter)


@unittest.skipUnless(cv2, 'SKIPPED: numpy / OpenCV not installed')
class SyntheticSheet(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from mograph.film.skeleton import pipeline
        cls.tmp = tempfile.TemporaryDirectory()
        root = Path(cls.tmp.name)
        sheet = paint_sheet()
        cv2.imwrite(str(root / 'sheet.png'), sheet)
        cls.bp = pipeline.extract(root / 'sheet.png', root / 'out')
        cv2.imwrite(str(root / 'front.png'), sheet[:, :PANEL_W])
        cls.front = pipeline.extract(root / 'front.png', root / 'out_front')
        # the same elevation with the frame running through the right tower
        cv2.imwrite(str(root / 'cut.png'), sheet[:, :PANEL_W // 2 + round((TOWERS[1][1] - 1.0) * PX)])
        cls.cut = pipeline.extract(root / 'cut.png', root / 'out_cut')

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def of(self, name, bp=None):
        return [e for e in (bp or self.bp)['elements'] if e['class'] == name]

    def assertNear(self, got, want, tol, what):
        for g, w in zip(got, want):
            self.assertAlmostEqual(g, w, delta=tol, msg=f'{what}: got {got}, expected {want}')

    def test_panels_storeys_and_scale(self):
        self.assertEqual(self.bp['panels_detected'], ['FRONT', 'RIGHT', 'BACK', 'LEFT', 'TOP'])
        self.assertEqual(self.bp['storeys'], STOREYS)
        self.assertAlmostEqual(self.bp['dimensions_m']['width'], TOWERS[1][1] - TOWERS[0][0], delta=0.4)

    def test_tower_boxes_in_three_dimensions(self):
        towers = sorted(self.of('tower'), key=lambda e: e['aabb_m'][0])
        self.assertEqual(len(towers), 2)
        for e, (x0, x1) in zip(towers, TOWERS):
            self.assertNear(e['aabb_m'], (x0, x1, -DEPTH / 2, DEPTH / 2, 0.0, ROOF), 0.45, e['id'])
            self.assertEqual(e['y_source'], 'top')

    def test_penthouses_are_not_widened_by_the_glass_railing(self):
        found = sorted(self.of('penthouse'), key=lambda e: e['aabb_m'][0])
        self.assertEqual(len(found), 2)
        for e, (x0, x1, y0, y1) in zip(found, PENTHOUSES):
            self.assertNear(e['aabb_m'], (x0, x1, y0, y1, ROOF, ROOF + PH_HEIGHT), 0.45, e['id'])
        rails = self.of('railing')
        self.assertEqual(len(rails), 2)
        for e in rails:
            self.assertAlmostEqual(e['aabb_m'][5] - e['aabb_m'][4], RAIL, delta=0.3)

    def test_a_rooftop_door_is_not_cut_short_by_a_rail_across_it(self):
        found = [e for e in self.of('door') if '_roof_' in e['id']]
        self.assertEqual(len(found), 1, [e['id'] for e in found])
        a = found[0]['aabb_m']
        x0, x1, top = ROOF_DOOR
        self.assertNear((a[0], a[1], a[4], a[5]), (x0, x1, ROOF, ROOF + top), 0.3, found[0]['id'])

    def test_facade_modules_match_one_to_one(self):
        for kind in ('window', 'balcony', 'louver'):
            found = [(e['aabb_m'][0], e['aabb_m'][1], e['aabb_m'][4], e['aabb_m'][5])
                     for e in self.of(kind) if e['face'] == 'front' and e['floor'] > 0]
            want = expected_openings(kind)
            hits = sum(any(iou(w, f) > 0.7 for f in found) for w in want)
            self.assertGreaterEqual(hits / len(want), 0.95, f'{kind} recall {hits}/{len(want)}')
            self.assertLessEqual(len(found), len(want) * 1.05, f'{kind}: {len(found)} found, {len(want)} drawn')

    def test_span_and_plinth(self):
        span, = self.of('span')
        self.assertNear(span['aabb_m'][:2] + span['aabb_m'][4:], POOL, 0.6, 'span')
        plinth, = self.of('plinth')
        self.assertNear(plinth['aabb_m'],
                        (PLINTH[0], PLINTH[1], -PLINTH_DEPTH / 2, PLINTH_DEPTH / 2, -PLINTH[2], 0.0), 0.5, 'plinth')

    def test_views_agree(self):
        self.assertLess(self.bp['checks']['tower_edges_back_vs_front_rms_m'], 0.25)
        for name, res in self.bp['checks']['slab_height_vs_front'].items():
            self.assertLess(res['rms_m'], 0.25, name)

    def test_single_elevation_says_depth_is_assumed(self):
        self.assertEqual(self.front['panels_detected'], ['FRONT'])
        self.assertTrue(any('assumed' in w for w in self.front['warnings']))
        self.assertTrue(all(e['y_source'] == 'assumed' for e in self.of('tower', self.front)))

    def test_a_tower_cut_by_the_frame_is_reported_and_keeps_its_penthouse(self):
        self.assertEqual(len(self.of('penthouse', self.cut)), 2)
        cut = [w for w in self.cut['warnings'] if 'image edge' in w]
        self.assertEqual(len(cut), 1, self.cut['warnings'])
        self.assertIn('tower 1 is cut by the right', cut[0])
        for bp in (self.bp, self.front):
            self.assertFalse([w for w in bp['warnings'] if 'image edge' in w], bp['warnings'])

    def test_exports(self):
        obj = Path(self.bp['files']['obj']).read_text()
        for name in ('tower_0', 'penthouse_0', 'railing_t0', 'span_0', 'plinth'):
            self.assertRegex(obj, rf'\no {name}')
        compile(Path(self.bp['files']['blender_loader']).read_text(), 'loader', 'exec')
        self.assertIsNotNone(cv2.imread(self.bp['files']['overlay']))

    @unittest.skipUnless(importlib.util.find_spec('bpy'), 'needs Blender')
    def test_blender_loader_places_every_object_where_the_blueprint_says(self):
        code = ("import json, runpy, sys, bpy; runpy.run_path(sys.argv[1])\n"
                "out = {o.name: [c for axis in zip(*[tuple(o.matrix_world @ v.co) for v in o.data.vertices])\n"
                "                for c in (min(axis), max(axis))] for o in bpy.data.collections['REF_SKELETON'].all_objects\n"
                "       if o.type == 'MESH'}\n"
                "print('@@' + json.dumps(out))")
        run = subprocess.run([sys.executable, '-c', code, self.bp['files']['blender_loader']],
                             capture_output=True, text=True, timeout=240)
        line = next((ln for ln in run.stdout.splitlines() if ln.startswith('@@')), None)
        self.assertIsNotNone(line, run.stdout[-800:] + run.stderr[-800:])
        loaded = json.loads(line[2:])
        self.assertEqual(sorted(loaded), sorted(e['id'] for e in self.bp['elements']))
        for e in self.bp['elements']:
            if e['class'] not in ('cradle', 'bearing'):       # polygon / cylinder, not their bounding box
                self.assertNear(loaded[e['id']], e['aabb_m'], 0.01, e['id'])

    def test_every_id_is_unique(self):
        ids = [e['id'] for e in self.bp['elements']]
        self.assertEqual(len(ids), len(set(ids)))


if __name__ == '__main__':
    unittest.main()
