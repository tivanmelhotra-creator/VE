"""DOC-05: film next, film doctor --fix, and next-step hints on film CLI commands."""
import io
import json
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "sdk"))


class TestDOC05UX(unittest.TestCase):
    def test_film_next_reports_single_next_step(self):
        from mograph.film import __main__ as cli
        with tempfile.TemporaryDirectory() as td:
            proj = cli.scaffold_new("demo_next", dest_root=td, engine="three")
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = cli.main(["next", str(proj)])
            self.assertEqual(rc, 0)
            out = buf.getvalue()
            self.assertIn("next:", out.lower())
            self.assertIn("TODO", out)

    def test_doctor_fix_closes_shot_gap_and_clamps_blink_hz(self):
        from mograph.film import __main__ as cli
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / "fixme"
            shutil.copytree(ROOT / "projects" / "_template", proj)
            fp = proj / "film.json"
            film = json.loads(fp.read_text(encoding="utf-8"))
            film["meta"]["id"] = "fixme"
            film["meta"].pop("template", None)
            # Introduce a shot gap and an illegal blink hz > 3.0
            if len(film["shots"]) >= 2:
                film["shots"][1]["t0"] = round(film["shots"][0]["t1"] + 0.35, 3)
            film.setdefault("cues", []).append({
                "verb": "blink", "node": "tower.corner_col", "t": 0.5, "dur": 1.0, "hz": 6.0,
            })
            fp.write_text(json.dumps(film, ensure_ascii=False, indent=2), encoding="utf-8")

            buf = io.StringIO()
            with redirect_stdout(buf):
                cli.main(["doctor", str(proj), "--level", "1", "--fix"])
            fixed = json.loads(fp.read_text(encoding="utf-8"))
            if len(fixed["shots"]) >= 2:
                self.assertAlmostEqual(fixed["shots"][1]["t0"], fixed["shots"][0]["t1"], places=3)
            blinks = [c for c in fixed["cues"] if c.get("verb") == "blink"]
            for b in blinks:
                self.assertLessEqual(b.get("hz", 2.0), 3.0)


if __name__ == "__main__":
    unittest.main()
