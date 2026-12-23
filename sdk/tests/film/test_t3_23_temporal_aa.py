"""T3-23: Deterministic Halton temporal supersampling (4-16 subframes) in film.mjs, disabled in fastPreview."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "sdk"))


class TestT323TemporalAA(unittest.TestCase):
    def test_halton_subpixel_jitter_is_deterministic_and_bounded(self):
        script = r"""
import { haltonJitter } from './film.mjs';
const a = haltonJitter(4);
const b = haltonJitter(4);
console.log(JSON.stringify({ equal: JSON.stringify(a) === JSON.stringify(b), len: a.length, pts: a }));
"""
        res = subprocess.run(
            ["node", "--input-type=module", "-e", script],
            cwd=str(ROOT / "sdk" / "mograph" / "three_scene"),
            capture_output=True, text=True,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        d = json.loads(res.stdout)
        self.assertTrue(d["equal"])
        self.assertEqual(d["len"], 4)
        for jx, jy in d["pts"]:
            self.assertGreaterEqual(jx, -0.5)
            self.assertLessEqual(jx, 0.5)
            self.assertGreaterEqual(jy, -0.5)
            self.assertLessEqual(jy, 0.5)

    def test_temporal_supersampling_renders_valid_png_with_4_samples(self):
        from mograph.film import compiler, three_film
        compiled = compiler.compile_project(ROOT / "projects" / "_template", with_plates=False)
        with three_film.ThreeFilmWorker(compiled, size=(180, 320), options={"fastPreview": False, "samples": 4}) as w:
            png = w.render_frame_png(0)
        self.assertTrue(png.startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertGreater(len(png), 500)


if __name__ == "__main__":
    unittest.main()
