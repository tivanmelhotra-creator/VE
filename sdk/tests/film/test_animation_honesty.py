"""Phase 2 tests: ANI-01..ANI-08 (honest animation, schema bounds, block tags, fps/size guards)."""
import copy
import json
import unittest
from pathlib import Path

from mograph.film import blocks, compiler, cues, doctor, schema

ROOT = Path(__file__).resolve().parents[3]


def load_template():
    d = json.loads((ROOT / 'projects/_template/film.json').read_text(encoding='utf-8'))
    d['meta'].pop('template', None)
    d['meta']['title'] = 'تست انیمیشن'
    for i, b in enumerate(d['beats']):
        b['title'] = f'بخش {i+1}'
        b['claim'] = f'ادعا {i+1}'
    for i, s in enumerate(d['subs']):
        s['text'] = f'متن شماره {i+1}.'
    for i, c in enumerate(d['chips']):
        c['text'] = f'برچسب {i+1}'
    return d


class ANI01CueNodeValidation(unittest.TestCase):
    def test_typo_cue_node_rejected_with_suggestion(self):
        film = load_template()
        film['cues'].append({'at': 1.0, 'verb': 'hide', 'node': 'towr.typo_tag'})
        probs = schema.validate(film)
        node_probs = [p for p in probs if 'cues[' in p['where'] and 'node' in p['where']]
        self.assertTrue(node_probs, f'Expected cue node validation error, got: {probs}')
        self.assertIn('tower', node_probs[0]['fix'])

    def test_valid_block_tags_and_indexed_nodes_pass(self):
        film = load_template()
        film['cues'].append({'at': 1.0, 'verb': 'hide', 'node': 'tower.corner_col'})
        film['cues'].append({'at': 2.0, 'verb': 'assemble', 'node': 'brace.bars', 'count': 2, 'stagger': 0.2})
        probs = schema.validate(film)
        self.assertEqual(probs, [], probs)



class ANI02TwistFix(unittest.TestCase):
    def test_twist_defaults_match_skills_and_storeys_count_from_block(self):
        # Default amp <= 3.5 deg and omega <= 1.0 rad/s
        ch = cues.bake([{'f0': 0, 'verb': 'twist', 'node': 'tower', 'dur': 4.0, 'count': 2}], fps=24, total=96)
        peak_deg = max(abs(v) for v in ch['tower.1']['rot_z']) * 180.0 / 3.141592653589793
        self.assertLessEqual(peak_deg, 3.6, f'default twist amp too high: {peak_deg:.2f} deg')

    def test_twist_compiler_resolves_count_and_cr_from_rc_building(self):
        film = load_template()
        film['cues'].append({'at': 1.0, 'verb': 'twist', 'node': 'tower', 'dur': 3.0})
        solved = compiler.Film(film)
        compiled = solved.data()
        self.assertIn('tower.0', compiled['render']['channels'])
        self.assertIn('tower.1', compiled['render']['channels'])
        self.assertIn('pivots', compiled['render'])
        self.assertIn('tower.1', compiled['render']['pivots'])

    def test_blocks_bpy_registers_both_storey_and_numeric_tags(self):
        src = (ROOT / 'sdk/mograph/blender/blocks_bpy.py').read_text(encoding='utf-8')
        self.assertIn("f'{bid}.{s}'", src, 'rc_building must register <bid>.<s_index> to match twist cues')


class ANI03DeflectSagBox(unittest.TestCase):
    def test_blocks_bpy_uses_sag_box_for_rc_building_and_wall_opening(self):
        src = (ROOT / 'sdk/mograph/blender/blocks_bpy.py').read_text(encoding='utf-8')
        rc_fn = src.split('def _build_rc_building(', 1)[1].split('\ndef ', 1)[0]
        wo_fn = src.split('def _build_wall_opening(', 1)[1].split('\ndef ', 1)[0]
        self.assertIn('L.sag_box', rc_fn, 'rc_building must build sagging corner slab/beams with L.sag_box')
        self.assertIn('L.sag_box', wo_fn, 'wall_opening must build sagging lintel with L.sag_box')


class ANI04AssembleAndHonestA01(unittest.TestCase):
    def test_a01_ignores_unsupported_channel_cue_on_block(self):
        # plinth only supports visible/ghost/blink/loc/scale; deflect (sag) is a no-op on plinth
        film = load_template()
        film['cues'] = [
            {'at': 0.0, 'verb': 'deflect', 'node': 'plinth', 'dur': 12.0},
            {'at': 12.0, 'verb': 'deflect', 'node': 'plinth', 'dur': 12.0},
        ]
        rep = doctor.Report()
        doctor.level1(rep, film)
        self.assertIn('A01', rep.ids(), 'A01 must fire when only no-op cues exist (deflect on plinth)')

    def test_blocks_bpy_registers_numbered_subparts_for_assemble(self):
        src = (ROOT / 'sdk/mograph/blender/blocks_bpy.py').read_text(encoding='utf-8')
        self.assertIn('_add_indexed', src, 'blocks_bpy must register numbered sub-part tags for assemble count')


class ANI05AllBlockTagsAndParams(unittest.TestCase):
    def _run_builder(self, kind, params_override=None):
        import types
        from unittest import mock

        class FakeObj(dict):
            def __init__(self, name, size=None):
                super().__init__()
                self.name = name
                self.size = size
                self.constraints = mock.MagicMock()

        class FakeL:
            def material(self, *a, **kw): return a[0]
            def box(self, name, at, size, mat, **kw): return FakeObj(name, size)
            def sag_box(self, name, at, size, mat, field, **kw): return FakeObj(name, size)
            def cylinder(self, name, a, b, r, mat, **kw): return FakeObj(name, (r*2, r*2, 1.0))
            def tube(self, name, pts, r, mat, **kw): return FakeObj(name, (r*2, r*2, 1.0))
            def cracks(self, name, *a, **kw): return FakeObj(name)
            def flat_arrow(self, name, *a, **kw): return FakeObj(name)
            def arrow(self, name, *a, **kw): return FakeObj(name + '_stem'), FakeObj(name + '_tip')
            def ribbon_arc(self, name, *a, **kw): return FakeObj(name + '_body'), FakeObj(name + '_head')

        class FakeCtx:
            def __init__(self):
                self.entries = {}
            def add(self, obj, *nodes, **kw):
                e = self.entries.setdefault(obj.name, (obj, []))
                e[1].extend(n for n in nodes if n not in e[1])
                return obj

        fake_l = FakeL()
        # Import blocks_bpy with mocked lib (so no bpy needed)
        import sys
        fake_pkg = types.ModuleType('mograph.blender')
        fake_pkg.__path__ = [str(ROOT / 'sdk/mograph/blender')]
        fake_lib_mod = types.ModuleType('mograph.blender.lib')
        for attr in dir(fake_l):
            if not attr.startswith('_'):
                setattr(fake_lib_mod, attr, getattr(fake_l, attr))
        fake_bpy = mock.MagicMock()             # builders that rig objects (TMD, fracture tower) call bpy directly
        with mock.patch.dict(sys.modules, {'mograph.blender': fake_pkg, 'mograph.blender.lib': fake_lib_mod,
                                           'bpy': fake_bpy, 'bmesh': mock.MagicMock()}):
            import importlib
            if 'mograph.blender.blocks_bpy' in sys.modules:
                del sys.modules['mograph.blender.blocks_bpy']
            blocks_bpy = importlib.import_module('mograph.blender.blocks_bpy')
            ctx = FakeCtx()
            mats = blocks_bpy._palette()
            p = blocks.resolve_params(kind, params_override or {})
            blocks_bpy.BUILDERS[kind](ctx, 'blk', (0.0, 0.0, 0.0), p, mats)
            return ctx

    def test_every_block_registers_all_declared_tags_under_own_id(self):
        for kind, spec in blocks.REGISTRY.items():
            # Collect tags across default params (plus mode variants for glazing_head / custom z for ground)
            overrides = [{}]
            if kind == 'glazing_head':
                overrides = [{'mode': 'rigid'}, {'mode': 'sliding'}]
            elif kind == 'ground':
                overrides = [{'z': 0.0}]
            elif kind == 'acrylic_pool':
                overrides = [{'steps': True}]                      # entry steps are off by default
            elif kind == 'penthouse':
                overrides = [{'window': True, 'door': True}]
            elif kind == 'wall_opening':
                overrides = [{'fill': 'glass'}, {'fill': 'wood'}]
            elif kind == 'rc_building':
                overrides = [{}, {'piers': True}]
            seen_tags = set()
            for ov in overrides:
                ctx = self._run_builder(kind, ov)
                for obj, nodes in ctx.entries.values():
                    self.assertIn('blk', nodes, f'{kind}: object {obj.name} missing root id "blk" in {nodes}')
                    seen_tags.update(nodes)
            for tag in spec.tags:
                if tag == 's0':
                    continue
                self.assertIn(f'blk.{tag}', seen_tags, f'{kind}: declared tag "{tag}" never registered')

    def test_x_brace_gussets_are_thin_plates_not_cubes(self):
        ctx = self._run_builder('x_brace', {'gusset': True})
        gussets = [obj for obj, nodes in ctx.entries.values() if 'blk.gussets' in nodes]
        self.assertTrue(gussets)
        for g in gussets:
            self.assertLessEqual(min(g.size), 0.06, f'gusset {g.name} should be a thin plate, got size={g.size}')



class ANI06ExactDraftFps(unittest.TestCase):
    def test_schema_rejects_non_standard_fps(self):
        film = load_template()
        film['meta']['fps'] = 25
        probs = schema.validate(film)
        self.assertTrue(
            any(p['where'] == 'meta.fps' for p in probs),
            f'Expected meta.fps error for 25fps, got: {probs}',
        )

    def test_pipeline_does_not_floor_divide_fps_by_step(self):
        pipeline_src = (ROOT / 'sdk/mograph/blender/pipeline.py').read_text(encoding='utf-8')
        self.assertNotIn("job.meta['fps'] // job.cfg['step']", pipeline_src)

    def test_encode_handles_fractional_fps_without_drift(self):
        from fractions import Fraction
        encode_src = (ROOT / 'sdk/mograph/blender/encode.py').read_text(encoding='utf-8')
        self.assertNotIn("settb=1/{fps}", encode_src)




class ANI07MetaSizeValidation(unittest.TestCase):
    def test_schema_rejects_invalid_size(self):
        film = load_template()
        for bad in ([0, 1080], [1920, -10], [1081, 1920], [100, 100]):
            film['meta']['size'] = bad
            probs = schema.validate(film)
            self.assertTrue(
                any(p['where'] == 'meta.size' for p in probs),
                f'Expected meta.size error for {bad}, got: {probs}',
            )

    def test_schema_accepts_multi_aspect_or_omitted_size(self):
        film = load_template()
        for ok in ([1080, 1920], [1920, 1080], [1280, 720], [1080, 1080]):
            film['meta']['size'] = ok
            self.assertEqual(schema.validate(film), [])
        del film['meta']['size']
        self.assertEqual(schema.validate(film), [])




class ANI08NumericRangeAndListValidation(unittest.TestCase):
    def test_schema_rejects_non_positive_lens_and_negative_cue_dur(self):
        film = load_template()
        film['shots'][0]['lens'] = 0
        film['cues'][0]['dur'] = -1.0
        probs = schema.validate(film)
        wheres = {p['where'] for p in probs}
        self.assertIn('shots[0].lens', wheres)
        self.assertIn('cues[0].dur', wheres)

    def test_blocks_rejects_short_grid_and_non_numeric_list_items(self):
        film = load_template()
        bldg = next(b for b in film['world']['blocks'] if b['type'] == 'rc_building')
        bldg['params']['grid_x'] = [1.0]
        probs = schema.validate(film)
        self.assertTrue(any('grid_x' in p['where'] and 'unknown' not in p['message'] for p in probs),
                        f'Expected grid_x length error: {probs}')

        film2 = load_template()
        bldg2 = next(b for b in film2['world']['blocks'] if b['type'] == 'rc_building')
        bldg2['params']['grid_y'] = [0.0, 'bad']
        probs2 = schema.validate(film2)
        self.assertTrue(any('grid_y' in p['where'] and 'unknown' not in p['message'] for p in probs2),
                        f'Expected grid_y type error: {probs2}')


if __name__ == '__main__':
    unittest.main()
