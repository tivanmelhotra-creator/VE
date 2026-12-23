"""EDT-03: pro/render.py must send worker & audio stderr to log files, never subprocess.PIPE."""
import inspect
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "sdk"))


class TestEDT03NoPipeDeadlock(unittest.TestCase):
    def test_render_has_no_stderr_pipe(self):
        from mograph.pro import render as pro_render

        src = inspect.getsource(pro_render.render)
        self.assertNotIn(
            "stderr=subprocess.PIPE",
            src,
            "pro/render.py must write worker & audio stderr to log files instead of subprocess.PIPE",
        )
        self.assertIn(".err.log", src)


if __name__ == "__main__":
    unittest.main()
