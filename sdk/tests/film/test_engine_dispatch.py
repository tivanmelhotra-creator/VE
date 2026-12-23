"""T3-13: render, sheet, and doctor level 3 dispatch on meta.engine without invoking Blender for engine=three."""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "sdk"))


def _make_three_project(td):
    proj = Path(td) / "three_demo"
    shutil.copytree(ROOT / "projects" / "_template", proj)
    film = json.loads((proj / "film.json").read_text(encoding="utf-8"))
    film["meta"]["id"] = "three_demo"
    film["meta"]["engine"] = "three"
    # Keep only first shot (short) for fast test
    film["shots"] = [film["shots"][0]]
    film["shots"][0]["t0"] = 0.0
    film["shots"][0]["t1"] = 1.0
    film["meta"]["duration"] = 1.0
    film["beats"] = [b for b in film.get("beats", []) if b.get("id") == film["shots"][0].get("beat")] or film["beats"][:1]
    if film["beats"]:
        film["beats"][0]["t0"] = 0.0
        film["beats"][0]["t1"] = 1.0
    film["subs"] = []
    film["chips"] = []
    film["cues"] = []
    (proj / "film.json").write_text(json.dumps(film, ensure_ascii=False, indent=2), encoding="utf-8")
    return proj


class TestEngineDispatch(unittest.TestCase):
    def test_render_dispatches_to_three_without_blender(self):
        from mograph.film import __main__ as film_cli
        from mograph.film import doctor

        with tempfile.TemporaryDirectory() as td:
            proj = _make_three_project(td)
            out_dir = Path(td) / "out"
            with mock.patch.object(doctor, "bpy_command", side_effect=AssertionError("Blender must not be called")):
                rc = film_cli.main([
                    "render", str(proj),
                    "--mode", "draft",
                    "--out", str(out_dir),
                    "--frames", "1-2",
                    "--size", "180x320",
                    "--audio", "none",
                ])
            self.assertEqual(rc, 0)
            self.assertTrue((out_dir / "three_demo" / "three_demo_draft.mp4").exists())

    def test_sheet_dispatches_to_three_without_blender(self):
        from mograph.film import doctor, sheet

        with tempfile.TemporaryDirectory() as td:
            proj = _make_three_project(td)
            qa_dir = Path(td) / "qa"
            with mock.patch.object(doctor, "run_bpy", side_effect=AssertionError("Blender must not be called")):
                written = sheet.make(proj, modes=("draft",), out=qa_dir)
            self.assertGreaterEqual(len(written), 4)
            self.assertTrue(any(w.name.endswith('_sheet.jpg') for w in written))
            self.assertTrue(written[0].exists())

    def test_doctor_level3_dispatches_to_three_without_blender(self):
        from mograph.film import compiler, doctor

        with tempfile.TemporaryDirectory() as td:
            proj = _make_three_project(td)
            film = compiler.read(proj)
            rep = doctor.Report()
            solved = doctor.level1(rep, film, None, proj)
            with mock.patch.object(doctor, "run_bpy", side_effect=AssertionError("Blender must not be called")):
                info = doctor.level3(rep, proj, solved, Path(td) / "work")
            self.assertIn("draft", info)
            self.assertGreater(info["draft"]["frames"], 0)


if __name__ == "__main__":
    unittest.main()
