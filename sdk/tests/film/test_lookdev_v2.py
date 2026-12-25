"""Verify Lookdev v2 upgrades: physical_sky, flow_mist, lib.py world-building helpers, and Three.js scatter/flow-map."""
import ast
import subprocess
import unittest
from pathlib import Path

from mograph.film import fxspec

ROOT = Path(__file__).resolve().parents[2] / 'mograph'
THREE_DIR = ROOT / 'three_scene'


class LookdevV2Tests(unittest.TestCase):
    def test_physical_sky_and_flow_mist_registered_and_validated(self):
        b = fxspec.builders()
        self.assertIn('physical_sky', b)
        self.assertIn('flow_mist', b)
        errs = fxspec.validate([
            {'type': 'physical_sky', 'sun_elevation': 18.0, 'dust_density': 1.4},
            {'type': 'flow_mist', 'direction': [1.0, 0.0, -0.4], 'foam': 0.6, 'mist_density': 0.25},
        ], engine='blender')
        self.assertEqual(errs, [])

    def test_blender_lib_exposes_world_building_helpers(self):
        tree = ast.parse((ROOT / 'blender' / 'lib.py').read_text(encoding='utf-8'))
        fn_names = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
        for expected in ('instanced_scatter', 'sdf_terrain', 'world_dressing', 'weighted_normals', 'displace_surface', 'area_light'):
            self.assertIn(expected, fn_names)

    def test_three_instanced_scatter_and_flow_map(self):
        script = (
            "import * as T from './node_modules/three/build/three.module.js';"
            "import { makeInstancedScatter, makeFlowMapTexture } from './pbr_textures.mjs';"
            "const geo = new T.BoxGeometry(1, 1, 1);"
            "const mat = new T.MeshStandardMaterial();"
            "const inst = makeInstancedScatter(T, geo, mat, [[0,0,0],[2,1,0],[4,0,1]]);"
            "if (inst.count !== 3) throw new Error('bad instance count');"
            "const fm = makeFlowMapTexture(T, { size: 32, dirX: 1, dirY: -0.5 });"
            "if (!fm || !fm.image || fm.image.width !== 32) throw new Error('bad flow map');"
            "console.log('OK');"
        )
        res = subprocess.run(
            ['node', '--input-type=module', '-e', script],
            cwd=str(THREE_DIR), capture_output=True, text=True, check=True,
        )
        self.assertIn('OK', res.stdout)


    def test_compositor_color_grading_and_three_pom_brick(self):
        errs = fxspec.validate([
            {'type': 'compositor_grade', 'bloom': True, 'saturation': 1.08, 'contrast': 4.0},
        ], engine='blender')
        self.assertEqual(errs, [])
        script = (
            "import * as T from './node_modules/three/build/three.module.js';"
            "import { makePOMBrickMaterial } from './pbr_textures.mjs';"
            "const m = makePOMBrickMaterial(T, { displacementScale: 0.05 });"
            "if (!m.displacementMap || m.displacementScale !== 0.05) throw new Error('POM brick failed');"
            "console.log('OK');"
        )
        res = subprocess.run(
            ['node', '--input-type=module', '-e', script],
            cwd=str(THREE_DIR), capture_output=True, text=True, check=True,
        )
        self.assertIn('OK', res.stdout)

if __name__ == '__main__':
    unittest.main()
