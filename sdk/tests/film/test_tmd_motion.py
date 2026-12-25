"""The tuned mass damper has to damp, and its motion may not jump when the cue ends."""
import math
import unittest

from mograph.film import cues, physics as P

FPS = 24


class TunedMassDamper(unittest.TestCase):
    def test_default_pair_is_tuned_and_damps(self):
        freq, length = P.tmd_tuning(None, None, 0.06)
        self.assertAlmostEqual(freq, 1.06 * math.sqrt(9.81 / length) / (2 * math.pi))
        x = P.solve_tmd_system(20 * FPS, FPS, freq=freq, pendulum_len=length, mass_ratio=0.06,
                               damping=0.14)['building_disp']
        self.assertLess(max(map(abs, x[16 * FPS:])), 0.2 * max(map(abs, x)))     # no damper keeps 60%

    def test_motion_is_continuous_and_ends_at_rest(self):
        ch = cues.bake([{'verb': 'sway_tmd', 'node': 'tmd', 'building': 'b', 'storeys': 6, 'f0': 12}], FPS, 240)
        x = [p[0] for p in ch['tmd']['loc']]
        swing = [math.degrees(a) for a in ch['tmd.pendulum']['rot_y']]
        self.assertLess(max(abs(b - a) for a, b in zip(x, x[1:])), 0.15)
        self.assertLess(max(abs(b - a) for a, b in zip(swing, swing[1:])), 3.0)
        self.assertEqual((x[-1], swing[-1]), (0.0, 0.0))


if __name__ == '__main__':
    unittest.main()
