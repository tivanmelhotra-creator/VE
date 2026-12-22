import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import film_fixtures as F
from mograph.film import compiler, plates


class Plates(unittest.TestCase):
    def test_every_frame_has_exactly_one_plate(self):
        film = compiler.Film(json.loads((F.CORNER / 'film.json').read_text(encoding='utf-8')))
        items, _ = film.texts()
        with tempfile.TemporaryDirectory() as tmp:
            spans = plates.render(items, tmp, film.fps, film.total)
            self.assertEqual(spans[0]['f0'], 0)
            self.assertEqual(spans[-1]['f1'], film.total)
            self.assertEqual([s['f0'] for s in spans[1:]], [s['f1'] for s in spans[:-1]])
            self.assertTrue(all(s['f1'] > s['f0'] and (Path(tmp) / 'plates' / s['file']).is_file() for s in spans))

    def test_persian_is_joined_and_right_to_left(self):
        from PIL import Image, ImageDraw
        font = plates.font('sub')
        draw = ImageDraw.Draw(Image.new('L', (8, 8)))
        joined = draw.textlength('سلام', font=font, direction='rtl', language='fa')
        apart = sum(draw.textlength(c, font=font, direction='rtl', language='fa') for c in 'سلام')
        self.assertLess(joined, apart * 0.92)
        # right to left: in "I ." order the dot (second logical glyph) is drawn on the left
        image = Image.new('L', (200, 100))
        ImageDraw.Draw(image).text((100, 50), 'ا .', font=font, fill=255, anchor='mm', direction='rtl', language='fa')
        left, right = image.crop((0, 0, 100, 100)).getbbox(), image.crop((100, 0, 200, 100)).getbbox()
        self.assertLess(left[3] - left[1], right[3] - right[1])

    def test_missing_libraqm_is_an_error(self):
        with mock.patch('PIL.features.check', return_value=False):
            with self.assertRaises(plates.ShapingError):
                plates.measure('sub', 'سلام')
            with tempfile.TemporaryDirectory() as tmp, self.assertRaises(plates.ShapingError):
                plates.render([], tmp, 24, 24)


if __name__ == '__main__':
    unittest.main()
