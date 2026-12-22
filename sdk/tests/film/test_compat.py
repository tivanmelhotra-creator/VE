"""compat.py on a real Blender:  python test_compat.py   or   blender -b --python-exit-code 1 -P test_compat.py"""
import re
import sys
import tempfile
import unittest
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'sdk'))
from mograph.blender import compat  # noqa: E402

NEW = bpy.app.version >= (5, 0, 0)          # tests may look at the version; product code may not


class Compat(unittest.TestCase):
    def setUp(self):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        self.scene = bpy.context.scene
        camera = bpy.data.objects.new('cam', bpy.data.cameras.new('cam'))
        self.scene.collection.objects.link(camera)
        self.scene.camera = camera
        r = self.scene.render
        r.resolution_x = r.resolution_y = 64
        r.fps, self.scene.frame_start, self.scene.frame_end = 24, 1, 6

    @unittest.skipUnless(NEW, 'the FFMPEG TypeError exists only on Blender 5.x')
    def test_reproduces_the_5x_ffmpeg_type_error(self):
        with self.assertRaisesRegex(TypeError, 'FFMPEG'):
            self.scene.render.image_settings.file_format = 'FFMPEG'

    def test_png_mp4_png(self):
        r = self.scene.render
        compat.engine(self.scene, 'WORKBENCH')
        with tempfile.TemporaryDirectory() as tmp:
            for kind, name in (('PNG', 'a.png'), ('MP4', 'b.mp4'), ('PNG', 'c.png')):
                compat.output_format(r, kind)
                r.filepath = str(Path(tmp) / name)
                r.use_file_extension = False
                if kind == 'MP4':
                    r.ffmpeg.format, r.ffmpeg.codec = 'MPEG4', 'H264'
                    bpy.ops.render.render(animation=True)
                else:
                    bpy.ops.render.render(write_still=True)
                self.assertGreater((Path(tmp) / name).stat().st_size, 100, name)
            self.assertEqual(r.image_settings.file_format, 'PNG')

    def test_three_engines(self):
        for family in ('EEVEE', 'WORKBENCH', 'CYCLES'):
            self.assertIn(family, compat.engine(self.scene, family))

    def test_emission_socket_and_node_tree(self):
        tree = compat.node_tree(bpy.data.materials.new('m'))
        compat.emission_color(tree.nodes['Principled BSDF']).default_value = (1, 0, 0, 1)

    def test_strips(self):
        strips = compat.strips(self.scene.sequence_editor_create())
        with tempfile.TemporaryDirectory() as tmp:
            image = bpy.data.images.new('i', 8, 8)
            image.filepath_raw, image.file_format = str(Path(tmp) / 'i.png'), 'PNG'
            image.save()
            strip = strips.new_image('a', str(Path(tmp) / 'i.png'), 1, 1)
            compat.strip_length(strip, 12)
            self.assertEqual(strip.frame_final_end - strip.frame_final_start, 12)

    def test_fcurves(self):
        obj = bpy.data.objects.new('o', None)
        self.scene.collection.objects.link(obj)
        self.assertEqual(compat.fcurves(obj), [])
        for f, v in ((1, 0.0), (10, 1.0)):
            obj['ghost'] = v
            obj.keyframe_insert('["ghost"]', frame=f)
        self.assertEqual([c.data_path for c in compat.fcurves(obj)], ['["ghost"]'])

    def test_set_if_reports_missing(self):
        self.assertEqual(compat.set_if(self.scene.render, resolution_x=64, no_such_property=1), ['no_such_property'])

    def test_no_version_branch_outside_compat(self):
        files = [*(ROOT / 'sdk/mograph/blender').rglob('*.py'), *(ROOT / 'projects').glob('*/scene.py')]
        bad = [f.name for f in files if f.name != 'compat.py'
               and re.search(r'bpy\.app\.version\b(?!_string)', f.read_text(encoding='utf-8'))]
        self.assertEqual(bad, [])


if __name__ == '__main__':
    print(f'Blender {bpy.app.version_string}')
    program = unittest.main(argv=['test_compat'], exit=False, verbosity=2)
    if not program.result.wasSuccessful():
        sys.exit(1)
