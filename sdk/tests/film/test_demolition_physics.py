"""The baked demolition tracks must be physically readable: intact first frame, gravity only, rest at the end."""
import math
import unittest

from mograph.film import physics as P

FPS = 24


@unittest.skipUnless(P.has_mujoco(), P.NEEDS_MUJOCO)
class FractureCollapse(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.n = int(3.6 * FPS)                                     # the verb's default duration
        cls.out = P.solve_fracture_collapse(cls.n, fps=FPS)
        cls.pieces = {k: v for k, v in cls.out.items() if not k.startswith('dust')}

    def test_dust_rises_then_clears_before_the_cue_ends(self):
        dust = [v for k, v in self.out.items() if k.startswith('dust')]
        self.assertTrue(dust)
        for track in dust:
            self.assertGreater(max(track['scale']), 1.0)
            self.assertLessEqual(track['scale'][-1], 0.001)        # both engines hide it here
            self.assertEqual(track['ghost'][-1], 1.0)
            self.assertTrue(all(g >= 0.3 for g, s in zip(track['ghost'], track['scale']) if s > 0.02))

    def test_first_frame_is_the_intact_building(self):
        for key, track in self.pieces.items():
            self.assertLess(math.hypot(*track['loc'][0]), 0.02, key)
            for channel in ('rot_x', 'rot_y', 'rot_z'):
                self.assertLess(abs(track[channel][0]), 0.02, key)

    def test_nothing_flies_upwards(self):
        for key, track in self.pieces.items():
            seen = [z for z, shown in zip((p[2] for p in track['loc']), track.get('visible', [1] * self.n)) if shown]
            if seen:
                self.assertLess(max(seen) - seen[0], 0.3, key)

    def test_the_pile_is_at_rest_when_the_cue_ends(self):
        for key, track in self.pieces.items():
            if track.get('visible', [1] * self.n)[-1]:
                self.assertLess(math.dist(track['loc'][-1], track['loc'][-2]) * FPS, 0.3, key)


if __name__ == '__main__':
    unittest.main()
