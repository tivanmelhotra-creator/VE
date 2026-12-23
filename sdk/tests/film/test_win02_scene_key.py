"""WIN-02: editing subtitles/text must not invalidate 3D rendered frames, only overlay_key."""
import json
import shutil
import sys
import tempfile
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'sdk'))


def _import_pipeline_without_bpy():
    if 'bpy' not in sys.modules:
        fake_bpy = types.ModuleType('bpy')
        fake_bpy.app = types.SimpleNamespace(version=(4, 5, 9), version_string='4.5.9')
        sys.modules['bpy'] = fake_bpy
    if 'mathutils' not in sys.modules:
        fake_mu = types.ModuleType('mathutils')
        fake_mu.Vector = tuple
        fake_mu.Quaternion = tuple
        fake_mu.Matrix = tuple
        fake_mu.Euler = tuple
        sys.modules['mathutils'] = fake_mu
    if 'bmesh' not in sys.modules:
        sys.modules['bmesh'] = types.ModuleType('bmesh')
    from mograph.blender import pipeline
    return pipeline


class WIN02SceneKeyTests(unittest.TestCase):
    def test_subtitle_change_keeps_render_key_and_changes_overlay_key(self):
        pipeline = _import_pipeline_without_bpy()
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / 'demo'
            shutil.copytree(ROOT / 'projects/_template', proj,
                            ignore=shutil.ignore_patterns('build', '__pycache__'))
            meta = pipeline.load_meta(proj)
            parts1 = pipeline.render_parts(proj, meta, 'draft')
            ov1 = pipeline.overlay_key(proj, None)

            # Edit only subtitle text
            fp = proj / 'film.json'
            film = json.loads(fp.read_text(encoding='utf-8'))
            film['subs'][0]['text'] = 'زیرنویس ویرایش‌شده برای تست'
            fp.write_text(json.dumps(film, ensure_ascii=False, indent=2), encoding='utf-8')

            parts2 = pipeline.render_parts(proj, meta, 'draft')
            ov2 = pipeline.overlay_key(proj, None)
            self.assertEqual(parts1['scene'], parts2['scene'],
                             'Editing subtitle text must NOT change render_parts scene key')
            self.assertNotEqual(ov1, ov2,
                                'Editing subtitle text MUST change overlay_key')

            # Edit a shot camera angle -> MUST invalidate scene key
            film['shots'][0]['az'] = [20, 40]
            fp.write_text(json.dumps(film, ensure_ascii=False, indent=2), encoding='utf-8')
            parts3 = pipeline.render_parts(proj, meta, 'draft')
            self.assertNotEqual(parts1['scene'], parts3['scene'],
                                'Editing shot angle MUST change render_parts scene key')


if __name__ == '__main__':
    unittest.main()
