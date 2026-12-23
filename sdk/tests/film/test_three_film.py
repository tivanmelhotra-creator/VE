"""T3-12: three_film.py manages browser, writes f00001.png, resumes partial renders, emits [VE:P]."""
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


class TestThreeFilm(unittest.TestCase):
    def test_render_and_resume_only_missing_frames(self):
        from mograph.film import three_film

        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            proj = td / "demo"
            shutil.copytree(ROOT / "projects" / "_template", proj)
            film = json.loads((proj / "film.json").read_text(encoding="utf-8"))
            film["meta"]["id"] = "demo"
            film["meta"]["engine"] = "three"
            (proj / "film.json").write_text(json.dumps(film, ensure_ascii=False, indent=2), encoding="utf-8")

            out_root = td / "out"
            buf1 = io.StringIO()
            with redirect_stdout(buf1):
                res1 = three_film.render_project(
                    proj,
                    mode="draft",
                    out_root=out_root,
                    frames_spec="1-3",
                    size=(180, 320),
                    audio_mode="none",
                    stage="all",
                )
            self.assertTrue(res1["ok"])
            self.assertIn("[VE:P] stage=render", buf1.getvalue())

            mode_dir = out_root / "demo" / "draft"
            frames_dir = mode_dir / "frames"
            for i in (1, 2, 3):
                self.assertTrue((frames_dir / f"f{i:05d}.png").exists())
            self.assertTrue((mode_dir / "job.json").exists())
            self.assertTrue((mode_dir / "job_result.json").exists())
            self.assertTrue((out_root / "demo" / "demo_draft.mp4").exists())

            mt1 = (frames_dir / "f00001.png").stat().st_mtime_ns
            mt3 = (frames_dir / "f00003.png").stat().st_mtime_ns
            # Simulate interruption: delete frame 2
            (frames_dir / "f00002.png").unlink()

            buf2 = io.StringIO()
            with redirect_stdout(buf2):
                res2 = three_film.render_project(
                    proj,
                    mode="draft",
                    out_root=out_root,
                    frames_spec="1-3",
                    size=(180, 320),
                    audio_mode="none",
                    stage="render",
                )
            self.assertTrue(res2["ok"])
            self.assertEqual(res2["rendered"], 1)
            self.assertEqual(res2["skipped"], 2)
            self.assertTrue((frames_dir / "f00002.png").exists())
            self.assertEqual((frames_dir / "f00001.png").stat().st_mtime_ns, mt1)
            self.assertEqual((frames_dir / "f00003.png").stat().st_mtime_ns, mt3)


if __name__ == "__main__":
    unittest.main()
