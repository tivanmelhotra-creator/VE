"""EDT-05: No uppercase .TTF font extensions and case-insensitive font install in pro/doctor.py & setup_env.sh."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class TestEDT05Fonts(unittest.TestCase):
    def test_no_uppercase_ttf_in_sdk_fonts(self):
        fonts_dir = ROOT / "sdk" / "fonts"
        upper = sorted(p.name for p in fonts_dir.glob("*.TTF"))
        self.assertEqual(upper, [], f"Found uppercase .TTF fonts that Linux glob misses: {upper}")

    def test_pro_doctor_and_setup_env_are_case_insensitive(self):
        doc_src = (ROOT / "sdk" / "mograph" / "pro" / "doctor.py").read_text(encoding="utf-8")
        setup_src = (ROOT / "sdk" / "tools" / "setup_env.sh").read_text(encoding="utf-8")
        self.assertNotIn('"*.ttf")', doc_src.replace('lower().endswith(".ttf")', ''))
        self.assertTrue(
            ".lower().endswith" in doc_src or "[tT][tT][fF]" in doc_src,
            "pro/doctor.py must match font extensions case-insensitively",
        )
        self.assertTrue(
            "[tT][tT][fF]" in setup_src or "-iname" in setup_src,
            "setup_env.sh must copy fonts case-insensitively",
        )


if __name__ == "__main__":
    unittest.main()
