"""T3-21: RoomEnvironment + PMREMGenerator environment reflections in film.mjs."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


class TestT321Env(unittest.TestCase):
    def test_film_mjs_uses_room_environment_and_pmrem(self):
        src = (ROOT / "sdk" / "mograph" / "three_scene" / "film.mjs").read_text(encoding="utf-8")
        self.assertIn("RoomEnvironment", src)
        self.assertIn("PMREMGenerator", src)
        self.assertIn("scene.environment", src)


if __name__ == "__main__":
    unittest.main()
