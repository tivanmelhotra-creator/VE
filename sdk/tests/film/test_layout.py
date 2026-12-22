import json
import unittest

import film_fixtures as F
from mograph.film import camera, compiler, layout, plates


class Chips(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.film = compiler.Film(json.loads((F.CORNER / 'film.json').read_text(encoding='utf-8')))
        cls.items, cls.findings = cls.film.texts()
        cls.chips = [t for t in cls.items if t['kind'] == 'chip']

    def test_every_chip_is_placed(self):
        self.assertEqual(self.findings, [])
        self.assertEqual({c['index'] for c in self.chips}, set(range(len(self.film.film['chips']))))

    def test_every_chip_clears_every_annotation_by_24px(self):
        s = self.film
        for chip in self.chips:
            for f in range(chip['f0'], chip['f1']):
                for name, capsule in layout.note_capsules(s.film, s.channels, s.poses[f], f, s.fps):
                    self.assertGreaterEqual(layout.capsule_gap(chip['rect'], capsule), 24,
                                            (chip['text'], chip['shot'], f, name))

    def test_cr_chip_clears_the_cr_pin(self):
        s = self.film
        index = next(i for i, c in enumerate(s.film['chips']) if 'CR' in c['text'])
        seen = set()
        for chip in (c for c in self.chips if c['index'] == index):
            seen.add(chip['shot'])
            for f in range(chip['f0'], chip['f1']):
                pin = [c for n, c in layout.note_capsules(s.film, s.channels, s.poses[f], f, s.fps) if n == 'CR']
                for capsule in pin:
                    self.assertGreaterEqual(layout.capsule_gap(chip['rect'], capsule), 24, (chip['shot'], f))
        self.assertTrue({'S11', 'S13'} <= seen, seen)


if __name__ == '__main__':
    unittest.main()
