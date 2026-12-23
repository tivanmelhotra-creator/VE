"""EDT-06: projects/structural/edit_corner_studio_v9.json is a valid pro-render spec with meta + three_scene."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class TestEDT06V9(unittest.TestCase):
    def test_v9_spec_has_meta_and_relative_script(self):
        p = ROOT / "projects" / "structural" / "edit_corner_studio_v9.json"
        data = json.loads(p.read_text(encoding="utf-8"))
        self.assertIn("meta", data, "v9 spec must have top-level meta")
        self.assertIn("three_scene", data, "v9 spec must wrap scene under three_scene")
        script = data["three_scene"].get("script", "")
        self.assertFalse(script.startswith("projects/"), f"script path must be relative to project dir, got {script}")
        self.assertTrue((p.parent / script).exists(), f"referenced script {script} missing")


if __name__ == "__main__":
    unittest.main()
