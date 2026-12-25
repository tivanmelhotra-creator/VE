"""Verify Lookdev v3 upgrades: dynamic reflections, ripple splashes, heat haze, per-object motion blur, clearcoat flakes, leaf translucency, and photoscan keep_materials."""
import ast
import subprocess
import unittest
from pathlib import Path

from mograph.film import fxspec

ROOT = Path(__file__).resolve().parents[2] / 'mograph'
REPO = Path(__file__).resolve().parents[3]
THREE_DIR = ROOT / 'three_scene'


class LookdevV3Tests(unittest.TestCase):
    def test_v3_fx_builders_registered_and_validated(self):
        b = fxspec.builders()
        for kind in ('reflection_probe', 'ripple_splash', 'heat_haze', 'motion_blur', 'smoke'):
            self.assertIn(kind, b)
        errs = fxspec.validate([
            {'type': 'reflection_probe', 'center': [0, 0, 3], 'radius': 10.0},
            {'type': 'ripple_splash', 'center': [1, 2, 0], 'radius': 2.0, 'rings': 4, 'droplets': 12},
            {'type': 'heat_haze', 'center': [0, -3, 1.5], 'strength': 0.18},
            {'type': 'motion_blur', 'shutter': 0.4, 'exclude_objects': ['HeroTower']},
        ], engine='blender')
        self.assertEqual(errs, [])

    def test_blender_lib_v3_parameters(self):
        tree = ast.parse((ROOT / 'blender' / 'lib.py').read_text(encoding='utf-8'))
        funcs = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
        mat_args = {a.arg for a in funcs['material'].args.args}
        for arg in ('clearcoat_flake', 'flake_scale', 'leaf_translucency', 'translucency_color'):
            self.assertIn(arg, mat_args)
        for fn_name in ('import_part', 'import_fitted'):
            fn_args = {a.arg for a in funcs[fn_name].args.args}
            self.assertIn('keep_materials', fn_args)

    def test_three_lookdev_v3_helpers(self):
        script = (
            "import * as T from './node_modules/three/build/three.module.js';"
            "import { makeClearcoatFlakeMaterial, makeLeafTranslucencyMaterial, createCubeReflectionProbe } from './pbr_textures.mjs';"
            "const fl = makeClearcoatFlakeMaterial(T, { color: '#cc8800', flakeScale: 48 });"
            "if (!fl.clearcoatNormalMap || fl.clearcoat !== 1.0) throw new Error('flake mat failed');"
            "const lf = makeLeafTranslucencyMaterial(T, { color: '#3b6e22' });"
            "if (lf.side !== T.DoubleSide || lf.transmission <= 0) throw new Error('leaf mat failed');"
            "const pr = createCubeReflectionProbe(T, { resolution: 64 });"
            "if (!pr.cubeCamera || !pr.envMap || typeof pr.update !== 'function') throw new Error('probe failed');"
            "console.log('OK');"
        )
        res = subprocess.run(
            ['node', '--input-type=module', '-e', script],
            cwd=str(THREE_DIR), capture_output=True, text=True, check=True,
        )
        self.assertIn('OK', res.stdout)

    def test_skill_06_render_under_line_budget(self):
        text = (REPO / 'SKILLS' / '06-render.md').read_text(encoding='utf-8')
        self.assertLessEqual(len(text.splitlines()), 80)
        for token in ('keep_materials', 'clearcoat_flake', 'leaf_translucency', 'reflection_probe', 'ripple_splash', 'heat_haze', 'motion_blur'):
            self.assertIn(token, text)


if __name__ == '__main__':
    unittest.main()
