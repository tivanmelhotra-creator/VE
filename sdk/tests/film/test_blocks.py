"""P5 tests: engine-neutral block registry, validation hints, target expansion, and `film new` CLI."""
import json
import tempfile
import unittest
from pathlib import Path

from mograph.film import blocks, compiler, doctor
from mograph.film.__main__ import scaffold_new

EXPECTED_V1_BLOCKS = {
    'rc_building', 'wall_opening', 'penthouse', 'rebar_cage', 'anchor_bars',
    'steel_jacket', 'x_brace', 'glazing_head', 'force_arrow', 'moment_ring',
    'arc_ribbon', 'map_pin', 'plinth', 'ground',
}


class BlocksRegistry(unittest.TestCase):
    def test_all_14_v1_blocks_registered(self):
        self.assertEqual(set(blocks.REGISTRY), EXPECTED_V1_BLOCKS)

    def test_every_block_has_valid_defaults_bounds_and_anchors(self):
        for name, spec in blocks.REGISTRY.items():
            p = blocks.resolve_params(name)
            lo, hi = spec.bounds(p)
            self.assertEqual(len(lo), 3, name)
            self.assertEqual(len(hi), 3, name)
            for k in range(3):
                self.assertLessEqual(lo[k], hi[k], f'{name} bounds axis {k}')
            anc = spec.anchors(p)
            self.assertTrue(anc, f'{name} has no anchors')
            for aname, pt in anc.items():
                self.assertEqual(len(pt), 3, f'{name}.{aname}')
            for ch in spec.channels:
                self.assertIn(ch, blocks.CHANNELS, f'{name} invalid channel {ch}')

    def test_validate_blocks_returns_actionable_fix_hints(self):
        bad = {'world': {'blocks': [
            {'id': 'b1', 'type': 'rc_buildng'},
            {'id': 'b2', 'type': 'rc_building', 'params': {'storeys': 99}},
        ]}}
        probs = blocks.validate_blocks(bad)
        self.assertGreaterEqual(len(probs), 2)
        self.assertTrue(any('rc_building' in p['fix'] for p in probs))
        self.assertTrue(any('<= 12' in p['fix'] for p in probs))

    def test_markdown_table_covers_all_blocks(self):
        md = blocks.markdown_table()
        for name in EXPECTED_V1_BLOCKS:
            self.assertIn(f'`{name}`', md)

    def test_film_new_strips_template_flag_and_passes_l1(self):
        with tempfile.TemporaryDirectory() as tmp:
            dst = scaffold_new('soft_storey_demo', dest_root=tmp)
            data = json.loads((dst / 'film.json').read_text(encoding='utf-8'))
            self.assertEqual(data['meta']['id'], 'soft_storey_demo')
            self.assertNotIn('template', data['meta'])
            self.assertNotEqual(data['meta']['title'], doctor.TEMPLATE_TITLE)
            rep = doctor.run(dst, level=1)
            self.assertEqual(rep['summary']['errors'], 0, rep)


if __name__ == '__main__':
    unittest.main()
