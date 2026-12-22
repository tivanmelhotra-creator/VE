"""Resume rules (BLENDER_BIN or bpy):  python -m unittest test_resume"""
import os
import re
import signal
import subprocess
import tempfile
import unittest
from pathlib import Path

import fixtures as F


class Resume(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.project, self.out = F.make_project(tmp.name), Path(tmp.name) / 'out'

    def render(self, *extra):
        code, log, result = F.run(self.project, self.out, *extra)
        self.assertEqual((code, result.get('status')), (0, 'ok'), log)
        return log

    def test_kill_then_resume_renders_only_missing_frames(self):
        posix = os.name == 'posix'
        proc = subprocess.Popen(F.command(self.project, self.out, '--stage', 'render'), stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, errors='replace', start_new_session=posix)
        for line in proc.stdout:
            match = re.match(r'\[VE:P\] stage=render done=(\d+)', line)
            if match and int(match.group(1)) >= 10:
                os.killpg(proc.pid, signal.SIGKILL) if posix else proc.kill()
                break
        proc.wait()
        proc.stdout.close()
        before = F.frames(self.out)
        self.assertTrue(10 <= len(before) < 60, f'{len(before)} frames at the kill')
        log = self.render('--stage', 'render')
        after = F.frames(self.out)
        self.assertEqual(len(after), 60)
        kept = [n for n in before if before[n] == after[n]]
        self.assertGreaterEqual(len(kept), len(before) - 1)   # the frame being written may be truncated
        self.assertIn(f'resuming: {len(kept)} of 60', log)

    def test_truncated_png_is_rendered_again(self):
        self.render('--stage', 'render')
        before = F.frames(self.out)
        victim = self.out / F.FILM_ID / 'smoke/frames/f00021.png'
        victim.write_bytes(victim.read_bytes()[:-20])
        log = self.render('--stage', 'render')
        self.assertIn('resuming: 59 of 60', log)
        after = F.frames(self.out)
        self.assertEqual([n for n in after if after[n] != before[n]], ['f00021.png'])

    def test_text_change_only_re_encodes(self):
        self.render()
        before = F.frames(self.out)
        video = self.out / F.FILM_ID / f'{F.FILM_ID}_smoke.mp4'
        stamp = video.stat().st_mtime_ns
        F.write_png(self.project / 'assets/overlays/title.png', 180, 320, (200, 0, 0, 90))
        code, log, probe = F.run(self.project, self.out, '--stage', 'probe')
        self.assertEqual((probe['state'], probe['same_overlay']), ('complete', False), log)
        log = self.render()
        self.assertIn('all 60 frames are already rendered', log)
        self.assertNotIn('stage=render', log)
        self.assertEqual(F.frames(self.out), before)
        self.assertNotEqual(video.stat().st_mtime_ns, stamp)

    def test_changed_scene_stops_and_fresh_keeps_the_old_frames(self):
        self.render('--stage', 'render')
        scene = self.project / 'scene.py'
        scene.write_text(scene.read_text(encoding='utf-8').replace('#8a8d91', '#aa5533'), encoding='utf-8')
        code, log, result = F.run(self.project, self.out, '--stage', 'render')
        self.assertEqual((code, result['code']), (1, 'E_FRAMES'), log)
        self.assertIn('scene', result['message'])
        self.render('--stage', 'render', '--fresh')
        old = list((self.out / F.FILM_ID / 'smoke').glob('frames_old_*'))
        self.assertEqual(len(list(old[0].glob('f*.png'))), 60)


if __name__ == '__main__':
    unittest.main(verbosity=2)
