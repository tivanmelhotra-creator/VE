"""ANI-10: 10 new motion verbs + 7 easing curves baked in cues.py."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "sdk"))


class TestANI10Verbs(unittest.TestCase):
    def test_all_new_verbs_and_eases_registered(self):
        from mograph.film import cues

        for verb in ("move", "rotate", "scale_to", "follow_path", "explode", "implode",
                     "count_up", "material_to", "flow", "play_clip"):
            self.assertIn(verb, cues.VERBS, f"missing verb {verb}")
        self.assertIn("ease", cues.COMMON)
        for name in ("linear", "smooth", "out_cubic", "in_out_cubic", "out_expo", "out_back", "spring"):
            self.assertIn(name, cues.EASES)
            self.assertAlmostEqual(cues.EASES[name](0.0), 0.0, delta=1e-3)
            self.assertAlmostEqual(cues.EASES[name](1.0), 1.0, delta=0.05)

    def test_move_rotate_scale_follow_path_explode_bake(self):
        from mograph.film import cues

        baked = cues.bake([
            {"verb": "move", "node": "a", "f0": 0, "dur": 1.0, "by": [2.0, 0.0, 1.0], "ease": "out_cubic"},
            {"verb": "rotate", "node": "a", "f0": 0, "dur": 1.0, "deg": 90.0, "ease": "in_out_cubic"},
            {"verb": "scale_to", "node": "a", "f0": 0, "dur": 1.0, "to": 2.0, "ease": "linear"},
            {"verb": "follow_path", "node": "b", "f0": 0, "dur": 1.0, "points": [[0, 0, 0], [1, 0, 0], [1, 2, 0]]},
            {"verb": "explode", "node": "c", "f0": 0, "dur": 1.0, "radius": 2.0, "count": 4},
        ], fps=24, total=25)
        self.assertAlmostEqual(baked["a"]["loc"][24][0], 2.0, delta=1e-4)
        self.assertAlmostEqual(baked["a"]["rot_z"][24], 1.5707963, delta=1e-4)
        self.assertAlmostEqual(baked["a"]["scale"][24], 2.0, delta=1e-4)
        self.assertAlmostEqual(baked["b"]["loc"][24][1], 2.0, delta=1e-4)
        self.assertIn("c.0", baked)
        self.assertIn("c.3", baked)


if __name__ == "__main__":
    unittest.main()
