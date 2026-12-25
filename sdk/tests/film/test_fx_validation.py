"""world.fx and demolition / sway cue targets are checked at compile time, not silently ignored at render."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'sdk'))

from mograph.film import fxspec, schema  # noqa: E402


def problems(engine='blender', fx=None, cues=(), kind='rc_building'):
    film = {'schema': 1, 'meta': {'id': 'fx_check', 'engine': engine, 'fps': 24, 'duration': 4.0},
            'world': {'blocks': [{'id': 'tower', 'type': kind}]},
            'beats': [{'id': 'b1', 't0': 0, 't1': 4.0, 'title': 'x'}],
            'shots': [{'id': 'S01', 't0': 0, 't1': 4.0, 'grammar': 'hero_low', 'target': 'tower'}],
            'cues': list(cues)}
    if fx is not None:
        film['world']['fx'] = fx
    return {p['where']: p['fix'] for p in schema.validate(film)}


class WorldFx(unittest.TestCase):
    def test_every_builder_is_known_and_the_json_schema_lists_the_same(self):
        spec = json.loads((ROOT / 'sdk/mograph/film/film.schema.json').read_text(encoding='utf-8'))
        listed = spec['properties']['world']['properties']['fx']['items']['properties']['type']['enum']
        self.assertEqual(sorted(listed), sorted(fxspec.builders()))
        self.assertEqual(problems(fx=[{'type': kind} for kind in fxspec.builders()]), {})

    def test_valid_options_pass(self):
        self.assertEqual(problems(fx=[{'type': 'rain', 'id': 'r', 't0': 1, 't1': 3.5, 'count': 200},
                                      {'type': 'lightning', 'strike_frames': [10]},
                                      {'type': 'force_field', 'gusts': None}]), {})

    def test_typos_and_wrong_values_name_the_fix(self):
        found = problems(fx=[{'type': 'rian'}, {'type': 'rain', 'cont': 5}, {'type': 'snow', 'center': 3},
                             {'type': 'cloth_flag', 't0': 1}])
        self.assertEqual(found['world.fx[0].type'], 'use "rain"')
        self.assertEqual(found['world.fx[1].cont'], 'use "count"')
        self.assertIn('list of 3', found['world.fx[2].center'])
        self.assertIn('world.fx[3].t0', found)

    def test_three_engine_refuses_effects_it_cannot_draw(self):
        self.assertIn('world.fx', problems(engine='three', fx=[{'type': 'rain'}]))


class CueTargets(unittest.TestCase):
    def test_fracture_collapse_needs_a_fracture_tower(self):
        cue = [{'at': 1, 'verb': 'collapse_fracture', 'node': 'tower'}]
        self.assertIn('cues[0].node', problems(cues=cue))
        self.assertNotIn('cues[0].node', problems(cues=cue, kind='fracture_tower'))

    def test_sway_building_must_exist(self):
        cue = [{'at': 1, 'verb': 'sway_tmd', 'node': 'tower', 'building': 'towr'}]
        self.assertIn('cues[0].building', problems(cues=cue))
        self.assertNotIn('cues[0].building', problems(cues=[dict(cue[0], building='tower')]))


if __name__ == '__main__':
    unittest.main()
