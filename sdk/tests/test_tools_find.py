"""DOC-02: python3 -m mograph.tools find "<query>" searches TOOLS_INDEX.md with <= 5 results."""
import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class TestToolsFind(unittest.TestCase):
    def test_cli_find_returns_at_most_five_results(self):
        env = dict(os.environ, PYTHONPATH=str(ROOT / "sdk"))
        res = subprocess.run(
            [sys.executable, "-m", "mograph.tools", "find", "subtitle"],
            cwd=str(ROOT),
            env=env,
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        entries = [line for line in res.stdout.splitlines() if line.startswith("[")]
        self.assertGreater(len(entries), 0, f"expected matches, got:\n{res.stdout}")
        self.assertLessEqual(len(entries), 5, f"expected <= 5 matches, got {len(entries)}")


if __name__ == "__main__":
    unittest.main()
