"""Failures give the right code, keep the frames and never start a render."""
import os
import shutil
import stat
import tempfile
import unittest
from pathlib import Path

import fixtures as F

# passes the 5 frame self test, then fails the real encode
BROKEN_FFMPEG = '''#!/bin/sh
for a in "$@"; do last="$a"; done
case "$*" in
  *-encoders*) echo " V..... libx264"; exit 0;;
  *lavfi*) echo x > "$last"; exit 0;;
esac
echo "simulated encoder crash" >&2
exit 1
'''


class Failures(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.project, self.out = F.make_project(self.tmp), self.tmp / 'out'
        self.video = self.out / F.FILM_ID / f'{F.FILM_ID}_smoke.mp4'
        code, log, result = F.run(self.project, self.out)
        self.assertEqual((code, result.get('status')), (0, 'ok'), log)
        self.frames, self.good = F.frames(self.out), self.video.read_bytes()

    def fails(self, expected, *extra, env=None):
        code, log, result = F.run(self.project, self.out, '--stage', 'encode', *extra, env=env)
        self.assertEqual((code, result.get('status'), result.get('code')), (1, 'failed', expected), log)
        self.assertEqual(F.frames(self.out), self.frames, 'frames must be untouched')
        self.assertNotIn('building scene', log)
        self.assertNotIn('stage=render', log)
        self.assertEqual(self.video.read_bytes(), self.good, 'the earlier video must survive')
        self.assertEqual(result.get('output'), '', 'a stale video is never reported')
        return log

    @unittest.skipIf(os.name == 'nt', 'the fake FFmpeg is a shell script')
    def test_crashing_ffmpeg(self):
        fake = self.tmp / 'ffmpeg'
        fake.write_text(BROKEN_FFMPEG)
        fake.chmod(0o755)
        # without Pillow raw overlays go to the sequencer, so ship a plate to make the encoder use FFmpeg
        plates = self.project / 'assets/plates'
        plates.mkdir()
        F.write_png(plates / 'plate_000.png', 180, 320, (0, 0, 0, 0))
        (plates / 'plates.json').write_text('{"width":180,"fps":24,"plates":[{"file":"plate_000.png","f0":0,"f1":120}]}')
        (plates / 'plates.ffconcat').write_text("ffconcat version 1.0\nfile 'plate_000.png'\nduration 5\n")
        log = self.fails('E_ENCODE', env={'VE_FFMPEG': str(fake)})
        self.assertIn('simulated encoder crash', log)

    def test_no_ffmpeg_falls_back_to_the_sequencer(self):
        code, log, result = F.run(self.project, self.out, '--stage', 'encode', env={'VE_FFMPEG': 'none'})
        self.assertEqual(result.get('status'), 'ok', log)
        self.assertIn('encoder: blender-vse', log)

    def test_missing_narration_file(self):
        self.fails('E_AUDIO', '--audio', str(self.tmp / 'nothing.mp3'))

    def test_unreadable_narration(self):
        bad = self.tmp / 'bad.mp3'
        bad.write_bytes(b'this is not audio')
        self.fails('E_AUDIO', '--audio', str(bad))

    def test_wrong_narration_length(self):
        F.write_wav(self.tmp / 'long.wav', 9)
        self.fails('E_AUDIO', '--audio', str(self.tmp / 'long.wav'))

    def test_missing_frame(self):
        (self.out / F.FILM_ID / 'smoke/frames/f00005.png').unlink()
        self.frames = F.frames(self.out)
        self.fails('E_FRAMES')

    @unittest.skipIf(os.name == 'nt' or getattr(os, 'geteuid', lambda: 0)() == 0,
                     'folder permissions are not enforced here')
    def test_read_only_output(self):
        folder = self.out / F.FILM_ID
        shutil.rmtree(folder / '_job')
        folder.chmod(stat.S_IRUSR | stat.S_IXUSR)
        self.addCleanup(folder.chmod, stat.S_IRWXU)
        self.fails('E_ENCODE')


if __name__ == '__main__':
    unittest.main(verbosity=2)
