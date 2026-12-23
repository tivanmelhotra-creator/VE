"""T3-30: python3 -m mograph.film preview creates an interactive HTML preview folder with timeline & free camera."""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "sdk"))


class TestT330Preview(unittest.TestCase):
    def test_preview_command_generates_interactive_html_folder(self):
        from mograph.film import __main__ as cli

        with tempfile.TemporaryDirectory() as td:
            out_dir = Path(td) / "preview_out"
            rc = cli.main(["preview", str(ROOT / "projects" / "_template"), "--out", str(out_dir)])
            self.assertEqual(rc, 0)
            index = out_dir / "index.html"
            self.assertTrue(index.exists(), "index.html must be created")
            self.assertTrue((out_dir / "film.compiled.json").exists())
            self.assertTrue((out_dir / "film.mjs").exists())
            self.assertTrue((out_dir / "blocks_three.mjs").exists())
            html = index.read_text(encoding="utf-8")
            self.assertIn('type="range"', html)
            self.assertIn("OrbitControls", html)
            self.assertIn("Play", html)


if __name__ == "__main__":
    unittest.main()
