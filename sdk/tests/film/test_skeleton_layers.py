"""Tests for Nano Banana 3 RGBA --layers extraction and 2x2 4-view orthographic panel splitting."""
import tempfile
import unittest
import zipfile
from pathlib import Path

import cv2
import numpy as np

from mograph.film.skeleton import layers as L
from mograph.film.skeleton import panels


class SkeletonLayersTests(unittest.TestCase):
    def test_extract_mutually_exclusive_rgba_zip_and_composite(self):
        with tempfile.TemporaryDirectory() as td:
            zpath = Path(td) / 'layers.zip'
            h, w = 240, 180
            bg = np.full((h, w, 4), (240, 240, 240, 255), dtype=np.uint8)
            frame = np.zeros((h, w, 4), dtype=np.uint8)
            frame[40:210, 30:150] = (195, 200, 205, 255)
            pool = np.zeros((h, w, 4), dtype=np.uint8)
            pool[15:40, 50:130] = (220, 180, 60, 255)

            with zipfile.ZipFile(zpath, 'w') as zf:
                for name, img in (('background.png', bg), ('frame.png', frame), ('pool.png', pool)):
                    ok, buf = cv2.imencode('.png', img)
                    self.assertTrue(ok)
                    zf.writestr(name, buf.tobytes())

            info = L.extract_layer_masks(zpath)
            self.assertEqual(info['layer_count'], 2)
            self.assertEqual(info['exclusivity_score'], 1.0)
            self.assertEqual([e['name'] for e in info['layers']], ['frame', 'pool'])
            comp = L.composite_layers(L.load_rgba_layers(zpath))
            self.assertEqual(comp.shape, (h, w, 3))

    def test_split_2x2_four_view_grid(self):
        h, w = 400, 600
        sheet = np.full((h, w, 3), 245, dtype=np.uint8)
        cv2.rectangle(sheet, (60, 40), (220, 150), (140, 140, 140), -1)
        cv2.rectangle(sheet, (380, 40), (540, 150), (140, 140, 140), -1)
        cv2.rectangle(sheet, (60, 250), (220, 360), (140, 140, 140), -1)
        cv2.rectangle(sheet, (380, 250), (540, 360), (140, 140, 140), -1)

        out = panels.split(sheet, grid='auto')
        self.assertEqual([p.name for p in out], ['FRONT', 'RIGHT', 'BACK', 'TOP'])
        self.assertEqual(len(out), 4)


if __name__ == '__main__':
    unittest.main()
