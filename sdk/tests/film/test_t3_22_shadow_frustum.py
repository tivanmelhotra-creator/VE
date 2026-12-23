"""T3-22: Shadow camera frustum fits each shot radius dynamically in film.mjs."""
import json
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


class TestT322ShadowFrustum(unittest.TestCase):
    def test_fit_shadow_camera_scales_with_radius(self):
        script = r"""
import { computeShadowRadius } from './film.mjs';
const rSmall = computeShadowRadius([[0, 0, 0], [2, 2, 2]]);
const rLarge = computeShadowRadius([[-20, -20, 0], [20, 20, 30]]);
console.log(JSON.stringify({ rSmall, rLarge }));
"""
        res = subprocess.run(
            ["node", "--input-type=module", "-e", script],
            cwd=str(ROOT / "sdk" / "mograph" / "three_scene"),
            capture_output=True, text=True,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        d = json.loads(res.stdout)
        self.assertGreater(d["rLarge"], d["rSmall"] * 5)
        self.assertGreaterEqual(d["rLarge"], 25.0)


if __name__ == "__main__":
    unittest.main()
