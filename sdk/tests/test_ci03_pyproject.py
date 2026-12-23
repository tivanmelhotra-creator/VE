"""CI-03: pyproject.toml exists with bounded film/edit/voice/dev dependency groups and setup_env.sh does not swallow pip errors."""
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class TestCI03Pyproject(unittest.TestCase):
    def test_pyproject_has_required_groups(self):
        pp = ROOT / "pyproject.toml"
        self.assertTrue(pp.exists(), "pyproject.toml must exist at repo root")
        data = tomllib.loads(pp.read_text(encoding="utf-8"))
        opt = data.get("project", {}).get("optional-dependencies", {})
        for group in ("film", "edit", "voice", "dev"):
            self.assertIn(group, opt, f"Missing optional-dependencies.{group}")
            self.assertGreater(len(opt[group]), 0)

    def test_setup_env_does_not_mask_pip_failures_with_or_true(self):
        sh = (ROOT / "sdk" / "tools" / "setup_env.sh").read_text(encoding="utf-8")
        for line in sh.splitlines():
            if "pip install" in line:
                self.assertNotIn("|| true", line, f"setup_env.sh masks pip errors: {line}")


if __name__ == "__main__":
    unittest.main()
