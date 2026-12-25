"""rotate / scale_to / extract on a multi-part block move it as one body, in both engines."""
import importlib.util
import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'sdk'))

from mograph.film import compiler  # noqa: E402

THREE = ROOT / 'sdk' / 'mograph' / 'three_scene'
BLOCKS = [{'id': 'tower', 'type': 'rc_building', 'params': {'storeys': 3}},
          {'id': 'top', 'type': 'penthouse', 'at': [0, 0, 5.1]}]     # on the roof of 3 storeys
# verb -> (cue options, turn about z in radians, size factor) once the cue has finished
CASES = {'rotate': ({'deg': 90}, math.pi / 2, 1.0), 'scale_to': ({'to': 0.5}, 0.0, 0.5)}

def film(verb, node='tower', blocks=BLOCKS, extra=None):
    cue = dict(extra if extra is not None else CASES[verb][0], at=0.5, verb=verb, node=node, dur=1.0)
    return {'schema': 1, 'meta': {'id': 'body_' + verb, 'engine': 'three', 'fps': 24, 'duration': 3.0},
            'world': {'blocks': blocks}, 'beats': [{'id': 'b1', 't0': 0, 't1': 3.0, 'title': 'x'}],
            'shots': [{'id': 'S01', 't0': 0, 't1': 3.0, 'grammar': 'hero_low', 'target': blocks[0]['id']}], 'cues': [cue]}

def project(tmp, data):
    path = Path(tmp) / data['meta']['id']
    (path / 'assets').mkdir(parents=True, exist_ok=True)
    (path / 'film.json').write_text(json.dumps(data))
    return path

def worst_error(before, after, turn, size):
    """Largest distance between where a corner is and where one common turn + scale would put it."""
    c, s = math.cos(turn), math.sin(turn)

    def mapped(v):
        return (size * (c * v[0] - s * v[1]), size * (s * v[0] + c * v[1]), size * v[2])

    a0, z0 = before[0], after[0]
    return max(math.dist([z[k] - z0[k] for k in range(3)],
                         [p - q for p, q in zip(mapped(a), mapped(a0))]) for a, z in zip(before, after))

class Pivots(unittest.TestCase):
    def pivots(self, data):
        return compiler.Film(data).pivots

    def test_block_turns_about_the_middle_of_its_footprint_at_ground_level(self):
        self.assertEqual(self.pivots(film('rotate'))['tower'], [0.0, 0.0, 0.0])
        self.assertEqual(self.pivots(film('scale_to'))['tower'], [0.0, 0.0, 0.0, 1])

    def test_rooftop_blocks_share_the_pivot(self):
        self.assertEqual(self.pivots(film('scale_to'))['top'], [0.0, 0.0, 0.0, 1])

    def test_a_tag_is_still_animated_part_by_part(self):
        self.assertEqual(self.pivots(film('scale_to', node='tower.col')), {})

    def test_points_blocks_scale_about_their_middle(self):
        arrow = [{'id': 'a', 'type': 'force_arrow', 'params': {'a': [0, 0, 4], 'b': [0, 0, 2]}}]
        self.assertAlmostEqual(self.pivots(film('scale_to', node='a', blocks=arrow))['a'][2], 3.0, delta=0.3)

class ThreeEngine(unittest.TestCase):
    @unittest.skipUnless((THREE / 'node_modules' / 'three').is_dir(), 'three is not installed')
    def test_every_corner_follows_one_transform(self):
        jobs = {verb: compiler.Film(film(verb)) for verb in CASES}
        payload = [{'verb': verb, 'blocks': j.blocks, 'pivots': j.pivots,
                    'channels': {n: {c: compiler.cues.sparse(d) for c, d in ch.items()} for n, ch in j.channels.items()}}
                   for verb, j in jobs.items()]
        script = """
import fs from 'fs';
import * as T from './node_modules/three/build/three.module.js';
import { buildBlocks } from './blocks_three.mjs';
import { applyChannelsToObject, rememberBasePose, evaluateMerged } from './film.mjs';
const out = {};
for (const c of JSON.parse(fs.readFileSync(0))) {
  const world = new T.Group(), objects = [];
  buildBlocks(T, { add(obj, ...tags) { if (!obj.parent) world.add(obj); obj.userData.veTags = tags.filter(Boolean);
    rememberBasePose(obj); objects.push(obj); return obj; } }, c.blocks);
  out[c.verb] = [0, 60].map((f) => {
    const at = (names) => evaluateMerged(c.channels, names, f);
    for (const o of objects) applyChannelsToObject(T, o, at(o.userData.veTags), c.pivots, at);
    world.updateMatrixWorld(true);
    const corners = [];
    world.traverse((m) => { if (!m.isMesh) return; m.geometry.computeBoundingBox(); const b = m.geometry.boundingBox;
      for (const v of [b.min, b.max]) corners.push(v.clone().applyMatrix4(m.matrixWorld).toArray()); });
    return corners;
  });
}
console.log(JSON.stringify(out));
"""
        res = subprocess.run(['node', '--input-type=module', '-e', script], input=json.dumps(payload),
                             cwd=str(THREE), capture_output=True, text=True, timeout=120)
        self.assertEqual(res.returncode, 0, res.stderr)
        for verb, (before, after) in json.loads(res.stdout.strip().splitlines()[-1]).items():
            self.assertGreater(len(before), 100)
            self.assertLess(worst_error(before, after, *CASES[verb][1:]), 0.02, verb)

class BlenderEngine(unittest.TestCase):
    @unittest.skipUnless(importlib.util.find_spec('bpy'), 'bpy is not installed')
    def test_every_corner_follows_one_transform(self):
        code = """
import sys, json, bpy
from mathutils import Vector
from mograph.blender import adapter
out = {}
for verb, path in json.loads(sys.argv[1]).items():
    scene, ctx, _ = adapter.build(path)
    names = set(ctx.entries)
    names |= {c.name for n in list(names) for c in bpy.data.objects[n].children_recursive}
    frames = []
    for f in (1, 61):
        scene.frame_set(f)
        bpy.context.view_layer.update()
        frames.append([list(o.matrix_world @ Vector(v)) for o in sorted(scene.objects, key=lambda o: o.name)
                       if o.name in names and o.type == 'MESH' for v in o.bound_box])
    out[verb] = frames
print('RESULT' + json.dumps(out))
"""
        with tempfile.TemporaryDirectory() as tmp:
            paths = {verb: str(project(tmp, film(verb))) for verb in CASES}
            res = subprocess.run([sys.executable, '-c', code, json.dumps(paths)], capture_output=True, text=True,
                                 timeout=300, env={**__import__('os').environ, 'PYTHONPATH': str(ROOT / 'sdk')})
        lines = [x for x in res.stdout.splitlines() if x.startswith('RESULT')]
        self.assertTrue(lines, res.stderr[-2000:])
        for verb, (before, after) in json.loads(lines[0][6:]).items():
            self.assertGreater(len(before), 100)
            self.assertLess(worst_error(before, after, *CASES[verb][1:]), 0.02, verb)

if __name__ == '__main__':
    unittest.main()
