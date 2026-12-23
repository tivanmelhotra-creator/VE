"""EDT-02: v14 render mux must check ffmpeg exit code, preserve silent video on failure, and avoid shell quoting."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from mograph.v14 import __main__ as v14_main


class V14MuxTests(unittest.TestCase):
    def _run_render(self, tmp, out_name, ffmpeg_rc):
        spec = Path(tmp) / 'spec.json'
        spec.write_text('{}', encoding='utf-8')
        out_path = Path(tmp) / out_name
        silent_path = Path(os.path.splitext(str(out_path))[0] + '_silent.mp4')
        wav_path = Path(os.path.splitext(str(out_path))[0] + '.wav')

        class FakeRenderer:
            def __init__(self, _spec):
                pass
            def render_video(self, path, start, end, scale):
                Path(path).write_bytes(b'silent-video-bytes')

        def fake_build_audio(_r, path, start, end):
            Path(path).write_bytes(b'wav-bytes')
            return path

        called_argv = []
        def fake_run(cmd, check=False, **kwargs):
            called_argv.append(cmd)
            if check and ffmpeg_rc != 0:
                raise subprocess.CalledProcessError(ffmpeg_rc, cmd)
            if ffmpeg_rc == 0:
                out_path.write_bytes(b'muxed-mp4')
            return subprocess.CompletedProcess(cmd, ffmpeg_rc)

        with mock.patch('mograph.v14.compositor.Renderer', FakeRenderer), \
             mock.patch('mograph.v14.audio.build_audio', fake_build_audio), \
             mock.patch('subprocess.run', side_effect=fake_run):
            v14_main.main(['render', str(spec), '--out', str(out_path)])
        return silent_path, out_path, called_argv

    def test_failed_ffmpeg_preserves_silent_video(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(subprocess.CalledProcessError):
                self._run_render(tmp, 'out.mp4', ffmpeg_rc=1)
            silent = Path(tmp) / 'out_silent.mp4'
            self.assertTrue(silent.is_file(), 'silent video must not be deleted when ffmpeg fails')

    def test_special_chars_in_filename_use_argv_list(self):
        with tempfile.TemporaryDirectory() as tmp:
            name = 'clip "quote" $var (1).mp4'
            silent, out_path, called = self._run_render(tmp, name, ffmpeg_rc=0)
            self.assertEqual(len(called), 1, 'must invoke subprocess.run with argv list, not os.system')
            self.assertIsInstance(called[0], list)
            self.assertIn(str(out_path), called[0])
            self.assertFalse(silent.exists(), 'silent video should be removed after successful mux')


if __name__ == '__main__':
    unittest.main()
