"""The box-score bar of match-refs: a weak box beside strong ones is not a match."""
import unittest

from mograph.film import ref_diff


def feats():
    return [{'name': f'f{i}', 'status': 'match', 'render_sha': 'abc'} for i in range(8)]


class RegionBarTest(unittest.TestCase):
    def test_bar_follows_the_best_box_within_bounds(self):
        self.assertEqual(ref_diff.region_bar({}), 45.0)
        self.assertEqual(ref_diff.region_bar({'a': 60.0, 'b': 50.0}), 45.0)    # a low-scoring photo keeps the old bar
        self.assertEqual(ref_diff.region_bar({'a': 80.0, 'b': 50.0}), 55.0)
        self.assertEqual(ref_diff.region_bar({'a': 100.0}), 65.0)

    def test_weak_match_is_downgraded_and_explicit_bar_wins(self):
        regions = {'f0': 95.0, 'f1': 60.0}
        out = ref_diff.audit({'features': feats()}, 'abc', 0.1, regions=regions)
        self.assertLess(out['fidelity'], 100.0)
        self.assertTrue(any(p.startswith('f1:') for p in out['problems']))
        fixed = ref_diff.audit({'features': feats()}, 'abc', 0.1, regions=regions, min_region=45.0)
        self.assertEqual((fixed['fidelity'], fixed['problems']), (100.0, []))
