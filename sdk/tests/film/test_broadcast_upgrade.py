"""Verify Broadcast Editorial HUD, daylight_city mood, city_context, and selective highlight hierarchy."""
import json
import subprocess
import unittest
from pathlib import Path

from mograph.film import fxspec, plates

ROOT = Path(__file__).resolve().parents[2] / 'mograph'
THREE_DIR = ROOT / 'three_scene'


class BroadcastUpgradeTests(unittest.TestCase):
    def test_daylight_city_mood_and_city_context_fx(self):
        cfg = json.loads((ROOT / 'film' / 'studio_lighting.json').read_text(encoding='utf-8'))
        self.assertIn('daylight_city', cfg['mood_presets'])
        self.assertIn('city_context', fxspec.builders())
        errs = fxspec.validate([
            {'type': 'city_context', 'hero_clearance': 16.0, 'buildings': 28, 'trees': 20},
        ], engine='blender')
        self.assertEqual(errs, [])

    def test_editorial_hud_eyebrow_leader_line_and_widgets(self):
        t_img = plates.block('title', 'خمش تیر بتنی', tone='amber', style='editorial', eyebrow='BENDING')
        self.assertIsNotNone(t_img.getbbox())
        c_img = plates.block('chip', 'اتصال به دال', tone='amber', centre=(720, 620), style='editorial', anchor_xy=(540, 810))
        self.assertIsNotNone(c_img.getbbox())
        s_img = plates.block('sub', 'نمایی که باید فشار باد را تحمل کند', style='editorial')
        self.assertIsNotNone(s_img.getbbox())
        osc = plates.render_oscilloscope_widget()
        self.assertIsNotNone(osc.getbbox())
        fml = plates.render_formula_badge('ΔP = ρgh')
        self.assertIsNotNone(fml.getbbox())

    def test_three_city_context_and_editorial_highlight(self):
        script = (
            "import * as T from './node_modules/three/build/three.module.js';"
            "import { makeCityContext, makeEditorialHighlightMaterial } from './pbr_textures.mjs';"
            "const city = makeCityContext(T, { buildings: 12, trees: 8 });"
            "if (city.children.length !== 3) throw new Error('bad city children');"
            "const gold = makeEditorialHighlightMaterial(T, 'gold');"
            "const neutral = makeEditorialHighlightMaterial(T, 'neutral');"
            "if (gold.emissiveIntensity <= 0 || neutral.emissiveIntensity !== 0) throw new Error('bad roles');"
            "console.log('OK');"
        )
        res = subprocess.run(
            ['node', '--input-type=module', '-e', script],
            cwd=str(THREE_DIR), capture_output=True, text=True, check=True,
        )
        self.assertIn('OK', res.stdout)


if __name__ == '__main__':
    unittest.main()
