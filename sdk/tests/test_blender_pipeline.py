"""Encode/resume safety. Needs the `bpy` module; run: python sdk/tests/test_blender_pipeline.py"""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PIPELINE = ROOT / 'sdk/mograph/blender/pipeline.py'


@unittest.skipUnless(shutil.which('ffmpeg'), 'ffmpeg is needed to make the test narration')
class PipelineSafety(unittest.TestCase):
    def run_pipeline(self):
        return subprocess.run(
            [sys.executable, str(PIPELINE), '--', '--project', str(self.project), '--out', str(self.out),
             '--mode', 'smoke', '--frames', '1-12', '--skip-export'], capture_output=True, text=True)

    def test_audio_resume_and_failed_encode(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.project, self.out = Path(tmp) / 'project', Path(tmp) / 'out'
            shutil.copytree(ROOT / 'projects/corner_column', self.project)
            audio = self.project / 'assets/narration.mp3'
            subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'sine=duration=1', str(audio)], check=True)

            first = self.run_pipeline()
            self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
            final = self.out / 'corner_column_final.mp4'
            streams = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'stream=codec_name', '-of',
                                      'csv=p=0', str(final)], capture_output=True, text=True, check=True).stdout
            self.assertIn('h264', streams)
            self.assertIn('aac', streams)

            frames = sorted(self.out.glob('_frames_*/f*.png'))
            self.assertEqual(len(frames), 12)
            frames[4].write_bytes(frames[4].read_bytes()[:100])          # truncated frame
            kept = {f: f.stat().st_mtime_ns for f in frames if f != frames[4]}
            previous = final.read_bytes()
            overlays = self.project / 'assets/overlays/overlays.json'    # break the encode stage only
            overlays.write_text('{broken', encoding='utf-8')

            failed = self.run_pipeline()
            self.assertNotEqual(failed.returncode, 0)
            self.assertEqual(failed.stdout.count('s/frame'), 1)          # only the truncated frame
            self.assertEqual({f: f.stat().st_mtime_ns for f in kept}, kept)
            self.assertEqual(final.read_bytes(), previous)               # old video untouched


if __name__ == '__main__':
    unittest.main()
