"""EDT-08: unified ve make, LUFS + music ducking, rhythm QA, and 2D motion mode in film."""
import json
import sys
import tempfile
import unittest
import wave
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "sdk"))


class TestEDT08EditingUpgrade(unittest.TestCase):
    def test_1_rhythm_evaluation(self):
        from mograph.pro.rhythm import evaluate_rhythm

        spec = {
            "duration": 15.0,
            "cuts": [{"at": 0.0, "end": 4.0}, {"at": 4.0, "end": 12.0}, {"at": 12.0, "end": 15.0}],
            "overlays": [
                {"at": 0.5, "end": 2.5, "style": "pop"},
                {"at": 4.0, "end": 6.0, "style": "slide"},
                {"at": 6.0, "end": 8.0, "style": "slide"},
                {"at": 8.0, "end": 10.0, "style": "slide"},
            ],
        }
        rep = evaluate_rhythm(spec)
        self.assertTrue(rep["has_hook_in_3s"])
        self.assertIn("max_cut_gap_s", rep)
        self.assertAlmostEqual(rep["max_cut_gap_s"], 8.0)
        self.assertTrue(any("slide" in w for w in rep["warnings"]))

    def test_2_audio_lufs_and_ducking(self):
        from mograph.pro.audio_qa import build_ducking_filter, measure_lufs

        filt = build_ducking_filter(speech_windows=[(0.5, 2.5), (4.0, 6.0)], duck_db=-14.0, target_lufs=-16.0)
        self.assertIn("loudnorm=I=-16.0", filt)
        self.assertIn("between(t,0.500,2.500)", filt)

        with tempfile.TemporaryDirectory() as td:
            wav = Path(td) / "tone.wav"
            import math, struct
            sr = 22050
            with wave.open(str(wav), "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(sr)
                frames = [int(12000 * math.sin(2 * math.pi * 440 * i / sr)) for i in range(sr)]
                wf.writeframes(struct.pack(f"<{len(frames)}h", *frames))
            lufs = measure_lufs(str(wav))
            self.assertIsNotNone(lufs["integrated_lufs"])
            self.assertLess(lufs["integrated_lufs"], 0.0)

    def test_3_unified_ve_make_pipeline(self):
        from mograph.pro.make import build_auto_edit

        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            words = [
                {"w": "شروع", "t": 0.2, "end": 0.6},
                {"w": "مهم", "t": 0.7, "end": 1.1},
                {"w": "بخش", "t": 3.0, "end": 3.4},
                {"w": "دوم", "t": 3.5, "end": 4.0},
            ]
            words_path = d / "words.json"
            words_path.write_text(json.dumps(words, ensure_ascii=False), encoding="utf-8")
            out_spec = d / "edit_auto.json"
            result = build_auto_edit(video_path="raw.mp4", words_path=str(words_path), out_spec=str(out_spec))
            self.assertTrue(out_spec.is_file())
            self.assertGreaterEqual(len(result["cuts"]), 2)
            self.assertIn("rhythm", result)
            self.assertTrue(result["rhythm"]["has_hook_in_3s"])

    def test_3b_ve_make_spec_is_renderable(self):
        from mograph.pro.lint import lint
        from mograph.pro.make import build_auto_edit
        from mograph.pro.rhythm import evaluate_rhythm

        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            import subprocess
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=180x320:rate=30:duration=1",
                            "-pix_fmt", "yuv420p", str(d / "raw.mp4")], check=True)  # lint opens the video
            (d / "words.json").write_text('[{"w": "a", "t": 0.2, "end": 0.6}]', encoding="utf-8")
            out_spec = d / "out" / "edit.json"
            build_auto_edit(str(d / "raw.mp4"), words_path=str(d / "words.json"), out_spec=str(out_spec))
            spec = json.loads(out_spec.read_text(encoding="utf-8"))
            self.assertEqual(spec["source"]["src"], "../raw.mp4")
            self.assertEqual(spec["source"]["words"], "../words.json")
            self.assertEqual(spec["source"]["segments"], [[0.08, 0.72]])
            self.assertEqual(spec["audio"]["lufs"], -16.0)  # the key v14/audio.py reads
            self.assertEqual(lint(str(out_spec))[0], [])
            self.assertTrue(evaluate_rhythm(spec)["has_hook_in_3s"])

    def test_4_film_2d_motion_mode(self):
        from mograph.film import film2d

        compiled_2d = {
            "meta": {"id": "demo2d", "engine": "2d"},
            "render": {
                "fps": 30,
                "frames": 30,
                "shots": [{"id": "S01", "f0": 0, "f1": 30, "grammar": "establish"}],
            },
            "world": {
                "bg": [18, 22, 30],
                "blocks": [
                    {"id": "title_card", "type": "text2d", "at": [0.5, 0.25], "params": {"text": "Demo 2D"}},
                    {"id": "box1", "type": "shape2d", "at": [0.5, 0.5], "params": {"shape": "rect", "w": 0.3, "h": 0.15}},
                    {"id": "ic1", "type": "icon2d", "at": [0.25, 0.7], "params": {"icon": "check"}},
                    {"id": "ch1", "type": "chart2d", "at": [0.65, 0.7], "params": {"values": [30, 60, 90]}},
                ],
            },
        }
        img = film2d.render_frame_2d(compiled_2d, frame=15, size=(540, 960))
        self.assertIsInstance(img, Image.Image)
        self.assertEqual(img.size, (540, 960))
        # Verify non-blank rendering
        extrema = img.getextrema()
        self.assertTrue(any(hi > lo for lo, hi in extrema))


if __name__ == "__main__":
    unittest.main()
