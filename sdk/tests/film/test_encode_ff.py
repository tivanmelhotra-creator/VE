"""T3-10: FFmpeg encoding and ffprobe audio probing without bpy."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "sdk"))


class TestEncodeFF(unittest.TestCase):
    def test_import_without_bpy(self):
        # fresh interpreter: other tests in this process may already have imported bpy
        code = ("import sys; from mograph.film import encode_ff as e; "
                "assert all(hasattr(e, n) for n in "
                "('find_ffmpeg', 'ffmpeg_encode', 'audio_seconds', 'verify', 'encode')); "
                "assert 'bpy' not in sys.modules")
        res = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                             env={**os.environ, "PYTHONPATH": str(ROOT / "sdk")})
        self.assertEqual(res.returncode, 0, res.stderr)

    def test_audio_seconds_via_ffprobe(self):
        from mograph.film import encode_ff
        with tempfile.TemporaryDirectory() as td:
            wav = Path(td) / "tone.wav"
            subprocess.run(
                ["ffmpeg", "-v", "error", "-y", "-f", "lavfi",
                 "-i", "sine=frequency=440:duration=1.5", str(wav)],
                check=True,
            )
            dur = encode_ff.audio_seconds(wav)
            self.assertAlmostEqual(dur, 1.5, delta=0.1)

    def test_audio_seconds_unreadable_raises_value_error(self):
        from mograph.film import encode_ff
        with tempfile.TemporaryDirectory() as td:
            bad = Path(td) / "corrupt.wav"
            bad.write_bytes(b"not audio")
            with self.assertRaises(ValueError):
                encode_ff.audio_seconds(bad)

    def test_encode_frames_and_verify_without_bpy(self):
        from PIL import Image
        from mograph.film import encode_ff
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            fdir = td / "frames"
            fdir.mkdir()
            for i in range(1, 7):
                Image.new("RGB", (180, 320), (40 * i % 255, 100, 180)).save(fdir / f"f{i:05d}.png")
            out = td / "out.mp4"
            used = encode_ff.encode(
                frames_dir=fdir,
                numbers=list(range(1, 7)),
                plates_dir=None,
                audio=None,
                output=out,
                size=(180, 320),
                fps=24,
                package_root=ROOT,
                final_quality=False,
            )
            self.assertTrue(used.startswith("ffmpeg/"))
            self.assertTrue(out.exists())
            self.assertGreater(out.stat().st_size, 1000)


if __name__ == "__main__":
    unittest.main()
