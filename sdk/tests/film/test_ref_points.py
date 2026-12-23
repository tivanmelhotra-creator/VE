"""ref-points: camera and block sizes from points marked on a reference (no browser needed)."""
import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from mograph.film import ref_diff, blocks, camera, compiler, ref_pose
from mograph.film.__main__ import scaffold_new

SIZE = (1080, 1920)
MARKS = [f'{bid}.{c}' for bid in ('tower', 'base') for c in
         ('front_left_top', 'front_right_top', 'back_right_top', 'front_left_base', 'front_right_base',
          'back_right_base')]

def blocks_of(width, depth, storey_h, plinth):
    return [{'id': 'tower', 'type': 'rc_building', 'at': [1.0, 0, 0],
             'params': {'storeys': 6, 'storey_h': storey_h, 'grid_x': [-(width - .5) / 2, (width - .5) / 2],
                        'grid_y': [-(depth - .5) / 2, (depth - .5) / 2]}},
            {'id': 'base', 'type': 'plinth', 'at': [0, 0, 0], 'params': {'size': plinth, 'height': 1.0}}]

class RefPointsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.project = scaffold_new('ref_points_case', dest_root=Path(self.tmp.name), engine='three')
        self.refs = self.project / 'assets' / 'refs'
        self.refs.mkdir(parents=True, exist_ok=True)
        Image.new('RGB', (756, 1344), 'white').save(self.refs / 'S01.png')

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, blocks):
        path = self.project / 'film.json'
        film = json.loads(path.read_text(encoding='utf-8'))
        film['world'] = {'blocks': blocks}
        first = film['shots'][0]
        film['shots'] = [{'id': 'S01', 't0': first['t0'], 't1': film['meta']['duration'],
                          'grammar': 'orbit_wide', 'target': ['tower', 'base']}]
        film['targets'], film['cues'], film['chips'], film['subs'] = {}, [], [], []
        film['titles'] = []
        film['beats'] = [{'id': 'b1', 't0': 0, 't1': film['meta']['duration'], 'title': 'x'}]
        path.write_text(json.dumps(film), encoding='utf-8')
        return compiler.compile_project(self.project, with_plates=False)

    def mark(self, compiled, names, pose):
        entries = [{'at': n, 'ref': [0, 0]} for n in names]
        points = ref_pose.resolve_points(entries, compiled['render']['blocks'], SIZE, SIZE, 'S01')
        xy, _ = ref_pose.project(pose, [p['world'] for p in points], SIZE)
        for entry, (x, y) in zip(entries, xy):
            entry['ref'] = [float(x) / SIZE[0], float(y) / SIZE[1]]
        (self.refs / 'points.json').write_text(json.dumps({'S01': entries}), encoding='utf-8')
        return entries

    def truth(self):
        compiled = self.write(blocks_of(7.0, 9.0, 1.5, [16.0, 13.0]))
        points = [tuple(p) for p in compiled['render']['shots'][0]['points']]
        cam = camera.reframe(camera.solve(points, 28, 24, 100), points, [1.1, .03, -.02])
        pose = {'az': 28.0, 'el': 24.0, 'lens': cam.lens, 'loc': list(cam.loc)}
        return compiled, pose

    def test_missing_points_writes_grid_and_template(self):
        self.truth()
        (self.refs / 'points.json').unlink(missing_ok=True)
        result = ref_pose.run(self.project)
        self.assertEqual(result['status'], 'NEEDS_POINTS')
        self.assertTrue((self.refs / 'points.json').is_file())
        self.assertTrue(Path(result['files'][0]).is_file())

    def test_sizes_and_camera_are_recovered(self):
        compiled, pose = self.truth()
        entries = self.mark(compiled, MARKS, pose)
        self.write(blocks_of(5.0, 6.0, 1.9, [12.0, 9.0]))             # wrong on purpose
        height = 6 * 1.5 + 0.38
        result = ref_pose.run(self.project, sizes='S01', apply=True, height=f'tower={height}')
        self.assertEqual(result['status'], 'FIT', result['lines'])
        compiled = compiler.compile_project(self.project, with_plates=False)
        tower, base = compiled['render']['blocks']
        self.assertAlmostEqual(tower['params']['storey_h'], 1.5, delta=.03)
        self.assertAlmostEqual(tower['params']['grid_x'][1] * 2 + .5, 7.0, delta=.1)
        self.assertAlmostEqual(tower['params']['grid_y'][1] * 2 + .5, 9.0, delta=.1)
        self.assertAlmostEqual(base['params']['size'][0], 16.0, delta=.2)
        self.assertAlmostEqual(base['at'][0], 0.0, delta=.02)                     # the plinth anchors the scene
        self.assertAlmostEqual(tower['at'][0], 1.0, delta=.1)
        # the camera written to film.json shows the marked points where they were marked
        solved = compiler.Film(compiler.read(self.project))
        shot = solved.shots[0]
        cam = camera.shot_pose(shot, shot['f0'] + round(shot['ref_at'] * (shot['f1'] - 1 - shot['f0'])))
        now = ref_pose.resolve_points(entries, compiled['render']['blocks'], SIZE, SIZE, 'S01')
        for point in now:
            x, y, _ = camera.project(cam, point['world'])
            self.assertLess(abs(x - point['target'][0]) + abs(y - point['target'][1]), 12, point['name'])

    def test_a_wrong_point_is_named(self):
        compiled, pose = self.truth()
        entries = self.mark(compiled, MARKS, pose)
        entries[0]['ref'][0] += 0.15
        (self.refs / 'points.json').write_text(json.dumps({'S01': entries}), encoding='utf-8')
        result = ref_pose.run(self.project)
        self.assertEqual(result['status'], 'CHECK')
        self.assertIn('tower.front_left_top', '\n'.join(result['lines']))

    def test_undeterminable_block_is_left_alone(self):
        compiled, pose = self.truth()
        points = ref_pose.resolve_points([{'at': n, 'ref': [.5, .5]} for n in MARKS], compiled['render']['blocks'],
                                         SIZE, SIZE, 'S01')
        floating = dict(compiled['render']['blocks'][0], id='tower', at=[1.0, 0, 30.0])
        only_top = [p for p in points if p['block'] == 'tower' and p['corner'][2] == 1]
        only_base_block = [p for p in points if p['block'] == 'base']
        _, _, warnings, unused = ref_pose._size_variables(only_top + only_base_block,
                                                          [floating, compiled['render']['blocks'][1]])
        self.assertIn('tower', unused)
        self.assertTrue(any('NOT solved' in w for w in warnings), warnings)

    def test_mistakes_say_what_to_write(self):
        compiled, _ = self.truth()
        blocks = compiled['render']['blocks']
        for at, expected in (('towr.front_left_top', 'blocks: tower'), ('tower.top_left', 'front_left_top')):
            with self.assertRaises(ValueError) as caught:
                ref_pose.resolve_points([{'at': at, 'ref': [.5, .5]}] * 6, blocks, SIZE, SIZE, 'S01')
            self.assertIn(expected, str(caught.exception))

    def test_next_walks_the_reference_workflow(self):
        compiled, pose = self.truth()
        self.assertIn('ref-points', ref_diff.next_step(self.project))
        ref_pose.run(self.project)
        self.assertIn('mark 8+', ref_diff.next_step(self.project))
        self.mark(compiled, MARKS, pose)
        self.assertIn('ref-points', ref_diff.next_step(self.project))
        ref_pose.run(self.project, apply=True)
        self.assertIn('match-refs', ref_diff.next_step(self.project))
        solved = self.project / 'build' / 'ref_points' / 'ref_points_report.json'
        report = json.loads(solved.read_text(encoding='utf-8'))
        solved.write_text(json.dumps(dict(report, status='CHECK', unwritten=[])), encoding='utf-8')
        self.assertIn('match-refs', ref_diff.next_step(self.project))        # a miss must not loop forever
        solved.write_text(json.dumps(dict(report, status='CHECK', unwritten=['S01'])), encoding='utf-8')
        self.assertIn('fix the points', ref_diff.next_step(self.project))

    def test_no_references_no_reference_step(self):
        (self.refs / 'S01.png').unlink()
        self.assertIsNone(ref_diff.next_step(self.project))

    def test_a_guessed_camera_is_not_written(self):
        few = {'errors': [{}] * 5, 'lens': 490.0, 'rms': 39.0}
        self.assertIn('implausible', ref_pose.unsound(few))
        self.assertIsNone(ref_pose.unsound(dict(few, lens=60.0, rms=4.0)))
        self.assertIsNone(ref_pose.unsound(dict(few, lens=60.0, errors=[{}] * 9)))
        self.assertIn('implausible', ref_pose.unsound(dict(few, errors=[{}] * 9)))    # many marks do not excuse it

    def test_a_close_up_gets_its_own_target(self):
        compiled, pose = self.truth()
        shot_points = compiled['render']['shots'][0]['points']
        far = [(x * 40, y * 40, z * 40) for x, y, z in shot_points]          # a target much too large
        entries = self.mark(compiled, MARKS, pose)
        points = ref_pose.resolve_points(entries, compiled['render']['blocks'], SIZE, SIZE, 'S01')
        fit = ref_pose.solve(points, SIZE, compiled['render']['blocks'])
        camera_of_shot, box = ref_pose.place_shot(far, fit)
        self.assertFalse(camera_of_shot['clipped'])
        self.assertIsNotNone(box)

    def test_floor_lines_can_be_marked_in_a_close_up(self):
        compiled, pose = self.truth()
        blocks = compiled['render']['blocks']
        names = [f'tower.{c}_down{k}' for c in ('front_left', 'front_right', 'back_right') for k in (0, 1, 2)]
        points = ref_pose.resolve_points(self.mark(compiled, names, pose), blocks, SIZE, SIZE, 'S01')
        self.assertLess(points[1]['world'][2], points[0]['world'][2])
        self.assertLess(ref_pose.solve(points, SIZE, blocks)['rms'], 1.0)
        with self.assertRaises(ValueError):
            ref_pose.resolve_points([{'at': 'tower.front_left_down99', 'ref': [.5, .5]}] * 6, blocks, SIZE, SIZE, 'S01')

    def test_marks_drawn_on_a_reference_get_world_positions(self):
        compiled, _ = self.truth()
        shot = compiler.Film(compiler.read(self.project), compiler.timing.load_words(self.project)).shots[0]
        pose = camera.shot_pose(shot, ref_diff._ref_frame(shot)[0])
        front = ref_pose._solid(compiled['render']['blocks'][0])[0][1] - ref_pose.MARK_GAP
        truth = [(0.0, front, 3.0), (2.0, front, 6.0)]
        spots = [camera.project(pose, p) for p in truth]                 # 1080x1920, same as the frame
        lines = ref_pose.locate(self.project, 'S01', 'tower.front', [f'{x / 1080},{y / 1920}' for x, y, _ in spots])
        block = json.loads(next(l for l in lines if l.startswith('  {')))
        for got, want in zip((block['params']['a'], block['params']['b']), truth):
            for g, w in zip(got, want):
                self.assertAlmostEqual(g, w, delta=0.05)
        # an arrow sticking out of the face: naming that face still gives the right head
        truth = [(2.0, front, 3.0), (2.0, front - 3.0, 3.0)]
        spots = [camera.project(pose, p) for p in truth]
        lines = ref_pose.locate(self.project, 'S01', 'tower.front', [f'{x / 1080},{y / 1920}' for x, y, _ in spots])
        head = json.loads(next(l for l in lines if l.startswith('  {')))['params']['b']
        for g, w in zip(head, truth[1]):
            self.assertAlmostEqual(g, w, delta=0.05)
        self.assertTrue(any('the y axis' in line for line in lines))
        with self.assertRaises(ValueError):
            ref_pose.locate(self.project, 'S01', 'tower.roofline', ['0.1,0.1', '0.2,0.2'])

    def test_block_shots_limits_where_a_mark_is_visible(self):
        self.truth()
        film = json.loads((self.project / 'film.json').read_text(encoding='utf-8'))
        end = film['meta']['duration']
        first = film['shots'][0]
        film['shots'] = [dict(first, id='S01', t0=0, t1=end / 2), dict(first, id='S02', t0=end / 2, t1=end)]
        film['world']['blocks'].append({'id': 'push', 'type': 'force_arrow', 'shots': ['S02'],
                                        'params': {'a': [0, -6, 4], 'b': [2, -6, 4], 'thickness': 2.0}})
        visible = compiler.Film(film, compiler.timing.load_words(self.project)).channels['!push']['visible']
        self.assertEqual((visible[0], visible[-1]), (0, 1))
        self.assertEqual(blocks.validate_blocks(film), [])
        film['world']['blocks'][-1]['shots'] = ['S09']
        self.assertIn('shot ids', blocks.validate_blocks(film)[0]['message'])

if __name__ == '__main__':
    unittest.main()
