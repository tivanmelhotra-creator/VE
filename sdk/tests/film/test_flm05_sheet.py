"""FLM-05: Per-shot 540x960 contact sheets + overview sheet + non-vision text/JSON metrics."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "sdk"))


class TestFLM05Sheet(unittest.TestCase):
    def test_constants_and_analyze_shot_metrics(self):
        from mograph.film import sheet

        self.assertEqual(sheet.SHOT_TILE, (540, 960))
        self.assertTrue(hasattr(sheet, "analyze_shot_frames"))

        # Build 3 synthetic 540x960 frames: dark studio bg with a moving bright subject box
        frames = []
        plates = []
        for idx, y0 in enumerate((380, 400, 420)):
            im = Image.new("RGB", (540, 960), (24, 28, 34))
            dr = ImageDraw.Draw(im)
            dr.rectangle([170, y0, 370, y0 + 200], fill=(210, 180, 120))
            frames.append(im)

            pl = Image.new("RGBA", (540, 960), (0, 0, 0, 0))
            pdr = ImageDraw.Draw(pl)
            pdr.rectangle([100, 100, 440, 160], fill=(255, 255, 255, 255))
            plates.append(pl)

        m = sheet.analyze_shot_frames(frames, plates)
        for key in ("subject_coverage_pct", "label_gap_px", "motion_score"):
            self.assertIn(key, m)
        self.assertGreater(m["subject_coverage_pct"], 5.0)
        self.assertLess(m["subject_coverage_pct"], 20.0)
        self.assertGreater(m["label_gap_px"], 150.0)
        self.assertGreater(m["motion_score"], 0.1)

    def test_make_writes_overview_per_shot_sheets_and_metrics(self):
        from mograph.film import sheet

        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / "demo"
            plates_dir = proj / "build" / "plates"
            plates_dir.mkdir(parents=True)
            plate_img = Image.new("RGBA", (540, 960), (0, 0, 0, 0))
            ImageDraw.Draw(plate_img).rectangle([40, 60, 500, 110], fill=(255, 255, 255, 220))
            plate_img.save(plates_dir / "p0.png")
            (plates_dir / "plates.json").write_text(
                json.dumps({"plates": [{"f0": 0, "f1": 60, "file": "p0.png"}]}),
                encoding="utf-8",
            )

            fake_data = {
                "meta": {"id": "demo", "engine": "three"},
                "render": {
                    "fps": 30,
                    "shots": [
                        {"id": "S01", "grammar": "establish", "f0": 0, "f1": 30},
                        {"id": "S02", "grammar": "detail", "f0": 30, "f1": 60},
                    ],
                },
            }

            def fake_render(data, numbers, out_paths, size=(540, 960), options=None, assets_root=None):
                self.assertEqual(Path(assets_root), Path(proj))
                for idx, outp in enumerate(out_paths):
                    outp.parent.mkdir(parents=True, exist_ok=True)
                    im = Image.new("RGB", size, (22, 24, 28))
                    ImageDraw.Draw(im).rectangle([150, 350 + idx * 10, 390, 550 + idx * 10], fill=(190, 150, 100))
                    im.save(outp)
                return out_paths

            out_dir = Path(td) / "qa_out"
            with mock.patch("mograph.film.compiler.compile_project", return_value=fake_data), \
                 mock.patch("mograph.film.three_film.render_frame_list", side_effect=fake_render):
                written = sheet.make(proj, modes=("draft",), out=out_dir)

            names = {p.name for p in written}
            self.assertIn("demo_draft_sheet.jpg", names)
            self.assertIn("demo_draft_shot_S01.jpg", names)
            self.assertIn("demo_draft_shot_S02.jpg", names)
            self.assertIn("demo_draft_metrics.json", names)
            self.assertIn("demo_draft_metrics.txt", names)

            s1_img = Image.open(out_dir / "demo_draft_shot_S01.jpg")
            self.assertGreaterEqual(s1_img.width, 3 * 540)
            self.assertGreaterEqual(s1_img.height, 960)

            metrics = json.loads((out_dir / "demo_draft_metrics.json").read_text(encoding="utf-8"))
            self.assertEqual(len(metrics["shots"]), 2)
            for s in metrics["shots"]:
                self.assertIn("subject_coverage_pct", s)
                self.assertIn("label_gap_px", s)
                self.assertIn("motion_score", s)


if __name__ == "__main__":
    unittest.main()
