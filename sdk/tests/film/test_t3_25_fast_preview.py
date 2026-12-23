"""T3-25: Fast preview mode (half size, no shadows, no temporal AA) and benchmark_eta estimator."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "sdk"))


class TestT325FastPreview(unittest.TestCase):
    def test_preview_mode_settings_and_benchmark_eta(self):
        from mograph.film import three_film

        cfg = three_film.MODES["preview"]
        self.assertEqual(cfg["size"], (540, 960))
        self.assertTrue(cfg["fast_preview"])
        self.assertEqual(cfg["samples"], 1)

        est = three_film.benchmark_eta(ROOT / "projects" / "_template", mode="preview", sample_frames=2)
        self.assertIn("spf", est)
        self.assertIn("total_frames", est)
        self.assertIn("estimated_seconds", est)
        self.assertGreater(est["spf"], 0)
        self.assertGreater(est["estimated_seconds"], 0)


if __name__ == "__main__":
    unittest.main()
