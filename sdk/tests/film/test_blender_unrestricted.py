"""Tests for unrestricted Blender capabilities, multi-aspect camera solving, and 4-map PBR helpers."""
import unittest
from mograph.film import camera, schema


class TestBlenderUnrestricted(unittest.TestCase):
    def test_lint_world_allows_keyframes_and_shapekeys(self):
        src = (
            "def build(ctx):\n"
            "    obj.keyframe_insert('location', frame=1)\n"
            "    sk.keyframe_insert('value', frame=30)\n"
            "    cam = bpy.data.cameras.new('DetailCam')\n"
        )
        self.assertEqual(schema.lint_world(src), [])

    def test_lint_world_still_blocks_bpy_app_version_outside_compat(self):
        src = "if bpy.app.version >= (5, 0, 0): pass\n"
        probs = schema.lint_world(src)
        self.assertEqual(len(probs), 1)
        self.assertIn("bpy.app.version", probs[0]["message"])

    def test_multi_aspect_camera_solver(self):
        pts = camera.corners(((-5, -3, 0), (5, 3, 6)))
        p_9_16 = camera.solve(pts, 35, 18, 50, aspect=9 / 16)
        p_16_9 = camera.solve(pts, 35, 18, 50, aspect=16 / 9)
        # Wide 16:9 frame fits a wide subject closer than a narrow 9:16 frame
        dist_9_16 = sum(v * v for v in p_9_16.loc) ** 0.5
        dist_16_9 = sum(v * v for v in p_16_9.loc) ** 0.5
        self.assertLess(dist_16_9, dist_9_16)

    def test_resolve_shots_inherits_film_aspect(self):
        film = {"meta": {"fps": 30, "duration": 2.0, "size": [1920, 1080]}, "targets": {}, "shots": [{"id": "s1", "t0": 0.0, "t1": 2.0, "grammar": "hero_low", "boxes": [[[-2, -2, 0], [2, 2, 4]]]}]}
        shots = camera.resolve_shots(film)
        self.assertTrue(all(abs(s["aspect"] - (16 / 9)) < 1e-6 for s in shots))


if __name__ == "__main__":
    unittest.main()
