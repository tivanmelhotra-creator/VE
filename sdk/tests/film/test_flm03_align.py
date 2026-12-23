"""FLM-03: film align & film voice bridging mograph/align.py -> film/timing.py + draft subs."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "sdk"))


class TestFLM03Align(unittest.TestCase):
    def test_convert_align_words_to_timing_and_subs(self):
        from mograph.film import align_bridge

        raw_words = [
            {"w": "ستون", "t": 0.2, "end": 0.6},
            {"w": "گوشه", "t": 0.65, "end": 1.1},
            {"w": "بیشترین", "t": 1.2, "end": 1.7},
            {"w": "بار", "t": 1.75, "end": 2.1},
            {"w": "را", "t": 2.15, "end": 2.35},
            {"w": "تحمل", "t": 2.4, "end": 2.85},
            {"w": "می‌کند", "t": 2.9, "end": 3.4},
        ]
        timing_doc = align_bridge.words_to_timing(raw_words)
        self.assertEqual(timing_doc["words"][0]["text"], "ستون")
        self.assertAlmostEqual(timing_doc["words"][0]["start"], 0.2)
        self.assertAlmostEqual(timing_doc["words"][0]["end"], 0.6)

        subs = align_bridge.words_to_draft_subs(raw_words, max_words=4)
        self.assertGreaterEqual(len(subs), 2)
        self.assertIn("text", subs[0])
        self.assertIn("at", subs[0])
        self.assertIn("end", subs[0])

    def test_cli_film_align_writes_timing_and_draft_subs(self):
        from mograph.film import __main__ as film_cli

        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / "demo"
            (proj / "assets").mkdir(parents=True)
            (proj / "assets" / "narration.mp3").write_bytes(b"FAKE")
            (proj / "narration.txt").write_text("ستون گوشه مهم است", encoding="utf-8")
            (proj / "film.json").write_text(
                json.dumps({"meta": {"id": "demo", "engine": "three", "narration": "assets/narration.mp3"}}),
                encoding="utf-8",
            )
            fake_words = [
                {"w": "ستون", "t": 0.1, "end": 0.4},
                {"w": "گوشه", "t": 0.45, "end": 0.8},
                {"w": "مهم", "t": 0.9, "end": 1.2},
                {"w": "است", "t": 1.25, "end": 1.5},
            ]
            with mock.patch("mograph.align.transcribe_words", return_value=fake_words):
                rc = film_cli.main(["align", str(proj)])
            self.assertEqual(rc, 0)
            timing_path = proj / "timing.json"
            self.assertTrue(timing_path.is_file())
            timing_data = json.loads(timing_path.read_text(encoding="utf-8"))
            self.assertEqual(len(timing_data["words"]), 4)
            self.assertEqual(timing_data["words"][0]["text"], "ستون")
            self.assertTrue((proj / "build" / "draft_subs.json").is_file())

    def test_cli_film_voice_synthesizes_when_narration_missing(self):
        from mograph.film import __main__ as film_cli

        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / "demo"
            (proj / "assets").mkdir(parents=True)
            (proj / "narration.txt").write_text("سلام دنیا", encoding="utf-8")
            (proj / "film.json").write_text(
                json.dumps({"meta": {"id": "demo", "engine": "three"}}),
                encoding="utf-8",
            )

            def fake_tts(text, out_path, **kw):
                Path(out_path).write_bytes(b"RIFF0000WAVE")
                return str(out_path)

            with mock.patch("mograph.film.align_bridge.synthesize_voice", side_effect=fake_tts):
                rc = film_cli.main(["voice", str(proj)])
            self.assertEqual(rc, 0)
            self.assertTrue((proj / "assets" / "narration.mp3").is_file() or (proj / "assets" / "narration.wav").is_file())


if __name__ == "__main__":
    unittest.main()
