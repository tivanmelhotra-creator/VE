"""EDT-07: sdk/mograph/ENGINES.json registry + deprecation warning helper for legacy engines."""
import json
import sys
import unittest
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "sdk"))


class TestEDT07Engines(unittest.TestCase):
    def test_engines_json_exists_and_classifies_domains(self):
        reg_path = ROOT / "sdk" / "mograph" / "ENGINES.json"
        self.assertTrue(reg_path.is_file(), "sdk/mograph/ENGINES.json missing")
        data = json.loads(reg_path.read_text(encoding="utf-8"))
        self.assertIn("engines", data)
        engines = data["engines"]
        for name in ("film", "three3d", "pbr3d", "v14", "pro", "three_scene", "creative_reels", "reelfx"):
            self.assertIn(name, engines, f"{name} missing from ENGINES.json")
            self.assertIn(engines[name]["status"], ("active", "legacy", "experimental"))
        self.assertEqual(engines["film"]["status"], "active")
        self.assertEqual(engines["three_scene"]["status"], "legacy")
        self.assertEqual(engines["creative_reels"]["status"], "legacy")

    def test_warn_if_legacy_emits_warning_only_for_legacy(self):
        from mograph.engine_registry import warn_if_legacy

        with warnings.catch_warnings(record=True) as w_active:
            warnings.simplefilter("always")
            warn_if_legacy("film")
        self.assertEqual(len(w_active), 0)

        with warnings.catch_warnings(record=True) as w_legacy:
            warnings.simplefilter("always")
            msg = warn_if_legacy("three_scene")
        self.assertGreaterEqual(len(w_legacy), 1)
        self.assertIn("legacy", str(w_legacy[0].message).lower())
        self.assertIn("film", msg)


if __name__ == "__main__":
    unittest.main()
