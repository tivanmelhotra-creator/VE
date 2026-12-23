"""T3-20: Shared studio_lighting.json consumed by both Blender lib.py and Three.js film.mjs with aligned tone mapping."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


class TestT320Lighting(unittest.TestCase):
    def test_shared_studio_lighting_json_exists_and_used_by_both_engines(self):
        cfg_path = ROOT / "sdk" / "mograph" / "film" / "studio_lighting.json"
        self.assertTrue(cfg_path.exists(), "studio_lighting.json must exist")
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        for k in ("background", "tone_mapping", "exposure", "key", "hemisphere"):
            self.assertIn(k, cfg, f"missing key {k} in studio_lighting.json")
        self.assertEqual(cfg["tone_mapping"], "Standard")

        lib_src = (ROOT / "sdk" / "mograph" / "blender" / "lib.py").read_text(encoding="utf-8")
        film_src = (ROOT / "sdk" / "mograph" / "three_scene" / "film.mjs").read_text(encoding="utf-8")
        self.assertIn("studio_lighting.json", lib_src)
        self.assertIn("studio_lighting.json", film_src)
        self.assertIn("NoToneMapping", film_src)


if __name__ == "__main__":
    unittest.main()
