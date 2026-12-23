"""FLM-04: doctor levels 1, 2, and 3 all execute (never SKIPPED) for engine=three without Blender."""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "sdk"))


class TestDoctorThree(unittest.TestCase):
    def test_doctor_level_2_and_3_not_skipped_for_three_engine(self):
        from mograph.film import doctor

        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / "three_doc"
            shutil.copytree(ROOT / "projects" / "_template", proj)
            film = json.loads((proj / "film.json").read_text(encoding="utf-8"))
            film["meta"]["id"] = "three_doc"
            film["meta"]["engine"] = "three"
            # Short 1-second clip so level 3 runs fast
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

            with mock.patch.object(doctor, "run_bpy", side_effect=AssertionError("Blender must not be called")):
                rep = doctor.run(proj, level=3, work=Path(td) / "work")

            self.assertNotEqual(rep["levels"]["2"], "SKIPPED", f"level 2 skipped: {rep['skipped']}")
            self.assertNotEqual(rep["levels"]["3"], "SKIPPED", f"level 3 skipped: {rep['skipped']}")
            self.assertIn("G01", rep["checks"])
            self.assertNotEqual(rep["checks"]["G01"], "SKIPPED")
            self.assertNotEqual(rep["checks"]["G05"], "SKIPPED")
            # not implemented for three: must be reported honestly, never as PASS
            self.assertEqual(rep["checks"]["G06"], "SKIPPED")
            self.assertNotEqual(rep["checks"]["R01"], "SKIPPED")


if __name__ == "__main__":
    unittest.main()
