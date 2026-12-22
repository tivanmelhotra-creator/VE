import json
import unittest

import film_fixtures as F
from mograph.film import camera, compiler

try:
    import bpy
except ImportError:
    bpy = None


def solved():
    return compiler.Film(json.loads((F.CORNER / 'film.json').read_text(encoding='utf-8')))


class Solver(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.film = solved()

    def test_every_frame_of_29_shots_is_inside_safe(self):
        s = camera.SAFE
        for shot in self.film.shots:
            for f in range(shot['f0'], shot['f1']):
                u = (f - shot['f0']) / max(1, shot['f1'] - 1 - shot['f0'])
                for p in camera.shot_view(shot, u)[2]:
                    x, y, depth = camera.project(self.film.poses[f], p)
                    self.assertGreater(depth, 0)
                    self.assertTrue(s['left'] - 1e-4 <= x / 1080 <= s['right'] + 1e-4, (shot['id'], f, x))
                    self.assertTrue(s['top'] - 1e-4 <= y / 1920 <= s['bottom'] + 1e-4, (shot['id'], f, y))

    def test_quaternions_are_continuous_and_unit(self):
        poses = self.film.poses
        for a, b in zip(poses, poses[1:]):
            self.assertGreater(sum(x * y for x, y in zip(a.quat, b.quat)), 0)
            self.assertAlmostEqual(sum(v * v for v in b.quat), 1.0, places=6)


@unittest.skipIf(bpy is None, 'needs bpy')
class AgainstBlender(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from mograph.blender import adapter
        cls.scene, cls.ctx, cls.data = adapter.build(F.CORNER)
        cls.film = solved()

    def samples(self):
        for shot in self.film.shots:
            for f in (shot['f0'], (shot['f0'] + shot['f1']) // 2, shot['f1'] - 1):
                self.scene.frame_set(f + 1)
                bpy.context.view_layer.update()
                yield shot, f

    def test_project_matches_world_to_camera_view(self):
        from bpy_extras.object_utils import world_to_camera_view
        from mathutils import Vector
        self.scene.render.resolution_x, self.scene.render.resolution_y = 1080, 1920
        worst = 0.0
        for shot, f in self.samples():
            for p in shot['points']:
                v = world_to_camera_view(self.scene, self.scene.camera, Vector(p))
                x, y, _ = camera.project(self.film.poses[f], p)
                worst = max(worst, abs(v.x * 1080 - x), abs((1 - v.y) * 1920 - y))
        self.assertLessEqual(worst, 0.5)

    def test_near_plane_cuts_no_visible_geometry(self):
        from mathutils import Vector
        for shot, f in self.samples():
            pose, near = self.film.poses[f], self.data['render']['camera'][f][8]
            for obj in self.scene.objects:
                if obj.type != 'MESH' or obj.hide_render or obj.name == 'studio_floor':
                    continue
                for corner in obj.bound_box:
                    x, y, depth = camera.project(pose, obj.matrix_world @ Vector(corner))
                    if 0 < depth and 0 <= x <= 1080 and 0 <= y <= 1920:
                        self.assertGreater(depth, near, (shot['id'], f, obj.name))


if __name__ == '__main__':
    unittest.main()
