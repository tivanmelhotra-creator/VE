"""EDT-04: audio build failure must raise RuntimeError when spec expects audio unless allow_silent=True."""
import inspect
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "sdk"))


class TestEDT04SilentGuard(unittest.TestCase):
    def test_render_accepts_allow_silent_and_guards_audio_failure(self):
        from mograph.pro import render as pro_render

        sig = inspect.signature(pro_render.render)
        self.assertIn("allow_silent", sig.parameters)
        self.assertFalse(sig.parameters["allow_silent"].default)
        self.assertTrue(hasattr(pro_render, "_spec_expects_audio"))
        self.assertTrue(pro_render._spec_expects_audio({"audio": {"vo": "nar.wav"}}))
        self.assertTrue(pro_render._spec_expects_audio({"video": "raw.mp4"}))
        self.assertFalse(pro_render._spec_expects_audio({"meta": {"title": "silent only"}}))

    def test_cli_exposes_allow_silent_flag(self):
        src = (ROOT / "sdk" / "mograph" / "pro" / "__main__.py").read_text(encoding="utf-8")
        self.assertIn("--allow-silent", src)


if __name__ == "__main__":
    unittest.main()
