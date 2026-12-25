"""Verify 6-pillar Lookdev upgrades: new world.fx builders, water/compositor params, and Three.js PBR helpers."""
import subprocess
import unittest
from pathlib import Path

from mograph.film import fxspec

THREE_DIR = Path(__file__).resolve().parents[2] / 'mograph' / 'three_scene'


class LookdevUpgradesTests(unittest.TestCase):
    def test_new_world_fx_builders_registered_and_validated(self):
        b = fxspec.builders()
        for name in ('god_rays', 'height_fog', 'planar_reflection'):
            self.assertIn(name, b, f'Missing FX builder {name}')
        # Water new Lookdev parameters
        self.assertIn('absorption_depth', b['water'])
        self.assertIn('caustics', b['water'])
        self.assertIn('caustics_strength', b['water'])
        # Compositor new Lookdev parameters
        self.assertIn('vignette', b['compositor_grade'])
        self.assertIn('grain', b['compositor_grade'])

        # Valid declarative world.fx payload should produce 0 errors for blender
        errs = fxspec.validate([
            {'type': 'god_rays', 'density': 0.015, 'anisotropy': 0.72},
            {'type': 'height_fog', 'density': 0.03, 'falloff': 2.5},
            {'type': 'planar_reflection', 'size': [20.0, 20.0]},
            {'type': 'water', 'absorption_depth': 3.5, 'caustics': True},
            {'type': 'compositor_grade', 'bloom': True, 'vignette': 0.18, 'grain': 0.02},
        ], engine='blender')
        self.assertEqual(errs, [])

    def test_three_pbr_physical_and_brick_helpers(self):
        script = (
            "import * as T from './node_modules/three/build/three.module.js';"
            "import { makeBrickMaps, makePhysicalMaterial } from './pbr_textures.mjs';"
            "const b = makeBrickMaps(T);"
            "if (!b.map || !b.bumpMap || !b.roughnessMap) throw new Error('missing brick maps');"
            "const m = makePhysicalMaterial(T, { preset: 'brick', clearcoat: 0.4, iridescence: 0.2, transmission: 0.0 });"
            "if (!m.map || m.clearcoat !== 0.4) throw new Error('physical mat mismatch');"
            "console.log('OK');"
        )
        res = subprocess.run(
            ['node', '--input-type=module', '-e', script],
            cwd=str(THREE_DIR), capture_output=True, text=True, check=True,
        )
        self.assertIn('OK', res.stdout)


if __name__ == '__main__':
    unittest.main()
