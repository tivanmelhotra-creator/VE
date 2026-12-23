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
        self.assertTrue(EXPECTED_V1_BLOCKS.issubset(set(blocks.REGISTRY)))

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

    def test_film_new_strips_template_assets_and_guards_k02(self):
        with tempfile.TemporaryDirectory() as tmp:
            dst = scaffold_new('soft_storey_demo', dest_root=tmp, engine='blender')
            self.assertFalse((dst / 'assets' / 'narration.mp3').exists(), 'sample narration must not be copied')
            self.assertFalse((dst / 'narration.txt').exists(), 'sample narration.txt must not be copied')
            self.assertFalse((dst / 'timing.json').exists(), 'sample timing.json must not be copied')
            data = json.loads((dst / 'film.json').read_text(encoding='utf-8'))
            self.assertEqual(data['meta']['id'], 'soft_storey_demo')
            self.assertNotIn('template', data['meta'])
            self.assertIn('TODO', data['meta']['title'])
            self.assertTrue(all('TODO' in b['title'] for b in data['beats']))
            self.assertTrue(all('TODO' in s['text'] for s in data['subs']))
            self.assertTrue(all('TODO' in c['text'] for c in data['chips']))
            # Unedited scaffold must fail K02
            rep = doctor.run(dst, level=1)
            self.assertIn('K02', {f['id'] for f in rep['findings']})
            # Replacing TODOs with original text must pass L1
            data['meta']['title'] = 'پروژه آزمایشی جدید'
            for i, b in enumerate(data['beats']):
                b['title'] = f'بخش تازه {i + 1}'
                b['claim'] = f'ادعای تازه {i + 1}'
            for i, s in enumerate(data['subs']):
                s['text'] = f'جمله اختصاصی شماره {i + 1} برای این فیلم.'
            for i, c in enumerate(data['chips']):
                c['text'] = f'برچسب {i + 1}'
            (dst / 'film.json').write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
            rep_ok = doctor.run(dst, level=1)
            self.assertEqual(rep_ok['summary']['errors'], 0, rep_ok)

    def test_k02_catches_copied_template_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            dst = scaffold_new('copied_copy_demo', dest_root=tmp, engine='blender')
            tpl = json.loads((Path(__file__).resolve().parents[3] / 'projects/_template/film.json').read_text(encoding='utf-8'))
            tpl['meta']['id'] = 'copied_copy_demo'
            tpl['meta'].pop('template', None)
            tpl['meta']['title'] = 'عنوان کاملاً متفاوت'
            (dst / 'film.json').write_text(json.dumps(tpl, ensure_ascii=False, indent=2), encoding='utf-8')
            rep = doctor.run(dst, level=1)
            self.assertIn('K02', {f['id'] for f in rep['findings']}, 'K02 must catch copied template beats/subs/chips')


    def test_film_new_requires_engine_and_prints_render_target_question(self):
        import io, contextlib
        from mograph.film.__main__ import main as film_main
        with tempfile.TemporaryDirectory() as tmp:
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                rc = film_main(['new', 'missing_engine_demo', '--dir', tmp])
            self.assertNotEqual(rc, 0)
            self.assertIn('Where will this video be rendered?', err.getvalue())
            self.assertFalse((Path(tmp) / 'missing_engine_demo').exists())

            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                rc2 = film_main(['new', 'three_demo', '--dir', tmp, '--engine', 'three'])
            self.assertEqual(rc2, 0)
            film = json.loads((Path(tmp) / 'three_demo' / 'film.json').read_text(encoding='utf-8'))
            self.assertEqual(film['meta']['engine'], 'three')


if __name__ == '__main__':
    unittest.main()
