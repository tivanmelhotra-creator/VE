"""Every output frame shows its own render frame and the text of its own moment, at 24 and 12 fps.

Needs Pillow (to build plates) and bpy; the FFmpeg case also needs ffmpeg on PATH."""
import json
import random
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import fixtures as F

sys.path.insert(0, str(F.ROOT / 'sdk'))
try:
    import bpy
    from PIL import Image, ImageDraw

    from mograph.blender import encode as E, plates
except ImportError:
    bpy = None

W, H, BITS, TOTAL = 192, 320, 9, 241          # 241 timeline frames: odd, like the real film (2427)


def make(folder):
    """Frame number n carries n as black/white blocks; the lower half flips at every text boundary."""
    (folder / 'frames').mkdir()
    (folder / 'ov').mkdir()
    for n in range(1, TOTAL + 1):
        image = Image.new('RGB', (W, H), (128, 128, 128))
        draw = ImageDraw.Draw(image)
        for b in range(BITS):
            draw.rectangle([b * 16, 0, b * 16 + 15, 31], fill=(255,) * 3 if n >> b & 1 else (0,) * 3)
        image.save(folder / 'frames' / f'f{n:05d}.png', compress_level=1)
    random.seed(3)
    cuts = [0, *sorted(random.sample(range(1, TOTAL), 30)), TOTAL]
    items = []
    for i, (a, b) in enumerate(zip(cuts, cuts[1:])):
        image = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(image).rectangle([0, 200, W, H], fill=(255, 255, 255, 255) if i % 2 else (0, 0, 0, 255))
        image.save(folder / 'ov' / f'{i}.png')
        items.append({'file': f'{i}.png', 't0': a / 24, 't1': b / 24, 'layer': 0})
    (folder / 'ov/overlays.json').write_text(json.dumps({'width': W, 'height': H, 'items': items}))
    plates.build(folder / 'ov', folder / 'plates', 24, TOTAL)
    return cuts[1:-1]


def decode(video, folder):
    """Grey pixel rows of every frame, read back with Blender's own decoder."""
    clip = bpy.data.movieclips.load(str(video))
    count = clip.frame_duration
    bpy.data.movieclips.remove(clip)
    scene = bpy.data.scenes.new('decode')
    scene.render.resolution_x, scene.render.resolution_y = W, H
    scene.view_settings.view_transform = 'Standard'
    strips = E.compat.strips(scene.sequence_editor_create())
    strips.new_movie('v', str(video), 1, 1)
    E.compat.output_format(scene.render, 'PNG')
    scene.frame_start, scene.frame_end = 1, count
    scene.render.filepath = str(folder / 'decoded' / 'd#####')
    bpy.ops.render.render(animation=True, scene=scene.name)
    frames = [Image.open(folder / 'decoded' / f'd{i:05d}.png').convert('L') for i in range(1, count + 1)]
    bpy.data.scenes.remove(scene)
    return frames


@unittest.skipUnless(bpy, 'SKIPPED: bpy or Pillow is not installed')
class Sync(unittest.TestCase):
    def check(self, step, ffmpeg):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            cuts = make(folder)
            numbers = list(range(1, TOTAL + 1, step))
            output = folder / 'out.mp4'
            if ffmpeg:
                E.ffmpeg_encode(ffmpeg, 'libx264', folder / 'frames', numbers, folder / 'plates', None, output,
                                (W, H), 24 // step, False)
            else:
                layers, width = E.layers_from(folder / 'plates', folder / 'ov', numbers, 24)
                E.vse_encode(folder / 'frames', numbers, layers, width, None, output, (W, H), 24 // step)
            frames = decode(output, folder)
            self.assertEqual(len(frames), len(numbers))
            for k, (number, image) in enumerate(zip(numbers, frames)):
                shown = sum((image.getpixel((b * 16 + 8, 16)) > 128) << b for b in range(BITS))
                self.assertEqual(shown, number, f'picture of output frame {k}')
                text = sum(number - 1 >= c for c in cuts) % 2
                self.assertEqual(image.getpixel((80, 260)) > 128, bool(text), f'text of output frame {k}')

    @unittest.skipUnless(shutil.which('ffmpeg'), 'SKIPPED: ffmpeg is not installed')
    def test_ffmpeg_24fps(self):
        self.check(1, shutil.which('ffmpeg'))

    @unittest.skipUnless(shutil.which('ffmpeg'), 'SKIPPED: ffmpeg is not installed')
    def test_ffmpeg_12fps_draft(self):
        self.check(2, shutil.which('ffmpeg'))

    def test_sequencer_24fps(self):
        self.check(1, None)

    def test_sequencer_12fps_draft(self):
        self.check(2, None)


if __name__ == '__main__':
    unittest.main(verbosity=2)
