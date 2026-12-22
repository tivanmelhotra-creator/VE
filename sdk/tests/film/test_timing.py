import json
import unittest

import film_fixtures as F
from mograph.film import camera, compiler, timing


class Timing(unittest.TestCase):
    def test_half_frames_round_up(self):
        self.assertEqual([timing.frame_of((n + 0.5) / 24, 24) for n in range(4)], [1, 2, 3, 4])

    def test_frame_count(self):
        self.assertEqual(timing.frame_count(101.09, 24), 2427)
        self.assertEqual(timing.frame_count(5.0, 24), 120)

    def test_anchors(self):
        beats = {'load': (16.25, 28.0)}
        for value, expected in (('@load', 16.25), ('@load+1.2', 17.45), ('@load.end-0.5', 27.5), (3, 3.0)):
            self.assertAlmostEqual(timing.seconds(value, beats), expected)
        words = [{'text': 'ستون،', 'start': 1.0}, {'text': 'ستون', 'start': 2.0}]
        self.assertEqual(timing.seconds('w:ستون#2', beats, words), 2.0)
        for bad in ('@none', 'w:x', 'soon'):
            with self.assertRaises(ValueError):
                timing.seconds(bad, beats)

    def test_corner_column_tiles_exactly(self):
        film = compiler.Film(json.loads((F.CORNER / 'film.json').read_text(encoding='utf-8')))
        self.assertEqual((film.total, len(film.shots)), (2427, 29))
        self.assertEqual([s['f0'] for s in film.shots], [0] + [s['f1'] for s in film.shots[:-1]])
        self.assertEqual(film.shots[-1]['f1'], 2427)


if __name__ == '__main__':
    unittest.main()
