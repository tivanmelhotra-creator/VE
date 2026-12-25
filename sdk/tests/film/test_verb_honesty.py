"""A cue option is either drawn or refused: no silently ignored keys, eases or blocks."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'sdk'))

from mograph.film import blocks, cues, schema  # noqa: E402

THREE = ROOT / 'sdk' / 'mograph' / 'three_scene'


def problems(cue):
    film = {'schema': 1, 'meta': {'id': 'verbs', 'engine': 'three', 'fps': 24, 'duration': 4.0},
            'world': {'blocks': [{'id': 'tower', 'type': 'rc_building'}]},
            'beats': [{'id': 'b1', 't0': 0, 't1': 4.0, 'title': 'x'}],
            'shots': [{'id': 'S01', 't0': 0, 't1': 4.0, 'grammar': 'hero_low', 'target': 'tower'}],
            'cues': [dict({'at': 1.0, 'node': 'tower'}, **cue)]}
    return {p['where']: (p['fix']) for p in schema.validate(film) if p['where'].startswith('cues')}


def values(channel, **cue):
    cue = dict({'node': 'a', 'f0': 12, 'dur': 1.0}, **cue)
    return cues.bake([cue], fps=24, total=48)[cue['node']][channel]


class Refused(unittest.TestCase):
    def test_unknown_ease_names_the_nearest_one(self):
        self.assertEqual(problems({'verb': 'move', 'ease': 'out_cubik'})['cues[0].ease'], 'use "out_cubic"')

    def test_ease_on_a_fixed_curve_verb(self):
        self.assertIn('cues[0].ease', problems({'verb': 'twist', 'ease': 'linear'}))
        self.assertEqual(problems({'verb': 'deflect', 'ease': 'linear'}), {})

    def test_keys_that_were_never_drawn(self):
        for verb, key in (('count_up', 'from'), ('material_to', 'color'), ('play_clip', 'speed'), ('explode', 'axis')):
            self.assertEqual(problems({'verb': verb, key: 1}).get(f'cues[0].{key}'), f'remove "{key}"', verb)


class Ease(unittest.TestCase):
    CASES = (('ghost', 'ghost', {'to': 0.8}), ('draw', 'grow', {}), ('deflect', 'sag', {}), ('creep', 'loc', {'by': 0.5}))

    def test_ease_changes_the_curve_and_the_default_stays(self):
        for verb, channel, extra in self.CASES:
            plain = values(channel, verb=verb, **extra)
            eased = values(channel, verb=verb, ease='out_expo', **extra)
            self.assertNotEqual(plain[18], eased[18], verb)
            self.assertEqual(plain[-1], eased[-1], verb)

    def test_opacity_never_leaves_0_to_1(self):
        data = values('ghost', verb='ghost', to=1.0, ease='spring')
        self.assertTrue(all(0.0 <= v <= 1.0 for v in data))

    def test_count_up_starts_empty_like_draw(self):
        data = values('grow', verb='count_up')
        self.assertEqual(data[0], 0.0)
        self.assertEqual(data[11], 0.0)
        self.assertEqual(data[-1], 1.0)


class SingleSource(unittest.TestCase):
    def test_json_schema_lists_every_verb(self):
        spec = json.loads((ROOT / 'sdk/mograph/film/film.schema.json').read_text(encoding='utf-8'))
        self.assertEqual(spec['properties']['cues']['items']['properties']['verb']['enum'], sorted(cues.VERBS))

    def test_motion_skill_documents_every_verb_and_ease(self):
        txt = (ROOT / 'SKILLS/04-motion.md').read_text(encoding='utf-8')
        for name in (*cues.VERBS, *cues.EASES):
            self.assertIn(f'`{name}`', txt, name)

    @unittest.skipUnless((THREE / 'node_modules' / 'three').is_dir(), 'three is not installed')
    def test_blocks_with_growing_parts_declare_grow(self):
        specs = [{'id': 'n', 'type': k, 'at': [0, 0, 0], 'params': blocks.resolve_params(k, None)}
                 for k in sorted(blocks.REGISTRY)]
        script = """
import fs from 'fs';
import * as T from './node_modules/three/build/three.module.js';
import { buildBlocks } from './blocks_three.mjs';
const out = [];
for (const b of JSON.parse(fs.readFileSync(0))) {
  let grows = false;
  try {
    buildBlocks(T, { add(obj) { obj.traverse((o) => { grows ||= Boolean(o.userData.veGrowTube || o.userData.veGrowX); }); return obj; } }, [b]);
  } catch { continue; }
  if (grows) out.push(b.type);
}
console.log(JSON.stringify(out));
"""
        res = subprocess.run(['node', '--input-type=module', '-e', script], input=json.dumps(specs),
                             cwd=str(THREE), capture_output=True, text=True, timeout=120)
        self.assertEqual(res.returncode, 0, res.stderr)
        growing = json.loads(res.stdout.strip().splitlines()[-1])
        self.assertGreater(len(growing), 8)
        self.assertEqual([k for k in growing if 'grow' not in blocks.REGISTRY[k].channels], [])


if __name__ == '__main__':
    unittest.main()
