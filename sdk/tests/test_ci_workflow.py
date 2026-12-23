"""CI-01: Windows headless smoke test must not depend on OpenGL Workbench without GPU/Mesa."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class CIWorkflowTests(unittest.TestCase):
    def test_windows_smoke_uses_headless_cycles_cpu_or_mesa(self):
        wf = (ROOT / '.github/workflows/film.yml').read_text(encoding='utf-8')
        win_part = wf.split('windows:', 1)[1]
        uses_cycles_cpu = ('--mode fast' in win_part and '--cpu-ok' in win_part and '--size' in win_part)
        uses_mesa = ('opengl32.dll' in win_part or 'mesa' in win_part.lower())
        self.assertTrue(
            uses_cycles_cpu or uses_mesa,
            'Windows CI smoke runs Workbench without GPU/Mesa and fails on windows-latest',
        )

    def test_pipeline_prepare_render_supports_size_override(self):
        src = (ROOT / 'sdk/mograph/blender/pipeline.py').read_text(encoding='utf-8')
        fn_body = src.split('def prepare_render(job, scene):', 1)[1].split('\ndef ', 1)[0]
        self.assertIn('job.args.size', fn_body, 'prepare_render must apply --size when provided')


    def test_ci02_uses_unittest_discover_and_runs_three_selftest(self):
        wf = (ROOT / '.github/workflows/film.yml').read_text(encoding='utf-8')
        self.assertIn('unittest discover', wf, 'CI must use unittest discover so new tests are never silently skipped')
        self.assertIn('three_scene', wf, 'CI must include a Three.js job')
        self.assertIn('selftest.mjs', wf, 'Three.js CI job must run selftest.mjs')


if __name__ == '__main__':
    unittest.main()
