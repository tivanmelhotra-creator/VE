"""Tests for Skeleton v2 per-layer 4-view sub-component, opening, OBJ & overlay extraction."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

from mograph.film.skeleton import layers as L


def _make_synthetic_4view_frame(path: Path) -> None:
    """Create a synthetic 2x2 RGBA 4-view sheet with 3 bays x 2 window rows in FRONT & BACK."""
    h, w = 400, 600
    img = np.zeros((h, w, 4), dtype=np.uint8)
    # FRONT (top-left: 0..200, 0..300) and BACK (top-right: 0..200, 300..600)
    for ox in (0, 300):
        img[30:170, ox + 30:ox + 270] = (150, 150, 150, 255)
        # Cut 6 window openings (3 bays x 2 rows)
        for ry in (50, 110):
            for rx in (50, 125, 200):
                img[ry:ry + 35, ox + rx:ox + rx + 45, 3] = 0
    # SIDE (bottom-left) & TOP (bottom-right)
    img[230:370, 50:250] = (150, 150, 150, 255)
    img[230:370, 350:550] = (150, 150, 150, 255)
    cv2.imwrite(str(path), img)


def _make_synthetic_4view_slabs(path: Path) -> None:
    """Create a synthetic 2x2 RGBA 4-view sheet with 5 distinct horizontal slabs."""
    h, w = 400, 600
    img = np.zeros((h, w, 4), dtype=np.uint8)
    for ox in (0, 300):
        for i in range(5):
            y0 = 25 + i * 32
            img[y0:y0 + 14, ox + 40:ox + 260] = (100, 105, 110, 255)
    img[240:360, 60:240] = (100, 105, 110, 255)
    img[240:360, 360:540] = (100, 105, 110, 255)
    cv2.imwrite(str(path), img)


class SkeletonLayersV2Test(unittest.TestCase):
    def test_four_view_openings_subcomponents_obj_and_overlay(self):
        with tempfile.TemporaryDirectory() as td:
            ldir = Path(td) / 'layers'
            ldir.mkdir()
            _make_synthetic_4view_frame(ldir / '01_frame_4views.png')
            _make_synthetic_4view_slabs(ldir / '02_slabs_4views.png')

            info = L.extract_layer_masks(ldir)
            self.assertEqual(info['layer_count'], 2)
            by_name = {e['name']: e for e in info['layers']}

            frame = by_name['01_frame_4views']
            self.assertTrue(frame['is_four_view'])
            self.assertEqual(frame['opening_count_front'], 6)
            self.assertEqual(frame['opening_count_back'], 6)
            self.assertEqual(len(frame['views']['FRONT']['opening_cols_rel']), 3)
            self.assertEqual(len(frame['views']['FRONT']['opening_rows_rel']), 2)

            slabs = by_name['02_slabs_4views']
            self.assertTrue(slabs['is_four_view'])
            self.assertEqual(slabs['component_count'], 5)

            obj_p = L.write_layers_wireframe_obj(info, Path(td) / 'layers_3d.obj')
            obj_txt = obj_p.read_text(encoding='utf-8')
            self.assertIn('o 01_frame_4views', obj_txt)
            self.assertIn('g 01_frame_4views_BACK_openings', obj_txt)
            self.assertIn('o 02_slabs_4views', obj_txt)

            ov_p = L.render_layers_overlay(ldir, info, Path(td) / 'layers_skeleton_overlay.png')
            self.assertTrue(ov_p.is_file() and ov_p.stat().st_size > 1000)


if __name__ == '__main__':
    unittest.main()
