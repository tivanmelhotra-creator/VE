"""Unit tests for polyhaven_blender, mapanything_bridge, and shader_critic."""
from __future__ import annotations

import ast
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from mograph.blender import mapanything_bridge, polyhaven_blender, shader_critic


class TestMapAnythingBridge(unittest.TestCase):
    def test_opencv_to_blender_pose_and_intrinsics(self):
        # Identity OpenCV camera at (1, -2, 3) -> Blender world (1, 3, 2)
        c2w = np.eye(4, dtype=np.float64)
        c2w[:3, 3] = [1.0, -2.0, 3.0]
        bl = mapanything_bridge.opencv_to_blender_pose(c2w)
        np.testing.assert_allclose(bl[:3, 3], [1.0, 3.0, 2.0], atol=1e-6)
        # Determinant of rotation block must remain +1 (proper right-handed rotation)
        self.assertAlmostEqual(float(np.linalg.det(bl[:3, :3])), 1.0, places=6)

        K = np.array([[1000.0, 0.0, 640.0], [0.0, 1000.0, 360.0], [0.0, 0.0, 1.0]])
        lens = mapanything_bridge.intrinsics_to_blender_lens(K, 1280, 720, sensor_width_mm=36.0)
        self.assertAlmostEqual(lens["lens_mm"], 28.125, places=3)
        self.assertAlmostEqual(lens["shift_x"], 0.0, places=5)
        self.assertAlmostEqual(lens["shift_y"], 0.0, places=5)

    def test_export_bundle_and_ply_roundtrip(self):
        with tempfile.TemporaryDirectory() as td:
            pts = np.array([
                [[0.0, 1.0, 2.0], [1.0, 1.0, 2.0]],
                [[0.0, 0.0, 2.0], [1.0, 0.0, 2.0]],
            ], dtype=np.float32)
            img = np.full((2, 2, 3), 180, dtype=np.uint8)
            pred = {
                "pts3d": pts,
                "img_no_norm": img,
                "mask": np.ones((2, 2), dtype=np.float32),
                "conf": np.ones((2, 2), dtype=np.float32),
                "camera_poses": np.eye(4, dtype=np.float32),
                "intrinsics": np.array([[800, 0, 1], [0, 800, 1], [0, 0, 1]], dtype=np.float32),
            }
            bounds = mapanything_bridge.export_mapanything_bundle([pred], td, conf_percentile=0.0)
            self.assertEqual(bounds["point_count"], 4)
            self.assertEqual(bounds["camera_count"], 1)
            self.assertAlmostEqual(bounds["min_xyz_m"][2], 0.0, places=2)

            loaded_pts, loaded_cols = mapanything_bridge.read_ply_points(bounds["ply_path"])
            self.assertEqual(loaded_pts.shape, (4, 3))
            self.assertIsNotNone(loaded_cols)


class TestShaderCritic(unittest.TestCase):
    def test_propose_adjustments_converges_and_corrects_drift(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            ref_p = root / "ref.png"
            ren_p = root / "ren.png"
            # Warm dark terracotta reference vs overly bright washed-out render
            Image.fromarray(np.full((64, 64, 3), (180, 90, 50), dtype=np.uint8)).save(ref_p)
            Image.fromarray(np.full((64, 64, 3), (240, 230, 220), dtype=np.uint8)).save(ren_p)

            ref_s = shader_critic.analyze_reference_material(ref_p)
            ren_s = shader_critic.analyze_reference_material(ren_p)
            adj = shader_critic.propose_shader_adjustments(ref_s, ren_s)
            self.assertFalse(adj["converged"])
            self.assertLess(adj["exposure_ev_delta"], 0.0)
            # Red channel should remain stronger than blue in the corrected warm tint
            self.assertGreater(adj["tint_rgba"][0], adj["tint_rgba"][2])

            adj_same = shader_critic.propose_shader_adjustments(ref_s, ref_s)
            self.assertTrue(adj_same["converged"])


class TestPolyHavenExports(unittest.TestCase):
    def test_polyhaven_exports_and_syntax(self):
        src_path = Path(__file__).resolve().parents[2] / "mograph" / "blender" / "polyhaven_blender.py"
        tree = ast.parse(src_path.read_text(encoding="utf-8"), filename=str(src_path))
        defs = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
        expected = {
            "search_polyhaven",
            "fetch_polyhaven_texture",
            "fetch_polyhaven_hdri",
            "fetch_polyhaven_model",
            "build_world_box_material",
            "setup_polyhaven_hdri_world",
        }
        self.assertTrue(expected.issubset(defs))


if __name__ == "__main__":
    unittest.main()
