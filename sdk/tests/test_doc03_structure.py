"""DOC-03: Unified docs/TASTE.md (<=80 lines), concise AGENTS.md (<=60 lines), and legacy banners."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class TestDOC03Structure(unittest.TestCase):
    def test_agents_md_concise_and_references_tools_find(self):
        lines = (ROOT / "AGENTS.md").read_text(encoding="utf-8").splitlines()
        self.assertLessEqual(len(lines), 60, f"AGENTS.md is {len(lines)} lines (>60)")
        text = "\n".join(lines)
        self.assertIn("--engine three", text)
        self.assertIn("--engine blender", text)
        self.assertIn("mograph.tools find", text)

    def test_unified_taste_md_exists_and_under_80_lines(self):
        p = ROOT / "docs" / "TASTE.md"
        self.assertTrue(p.exists(), "docs/TASTE.md must exist")
        lines = p.read_text(encoding="utf-8").splitlines()
        self.assertLessEqual(len(lines), 80, f"docs/TASTE.md is {len(lines)} lines (>80)")
        self.assertGreaterEqual(len(lines), 20)

    def test_legacy_guides_have_deprecation_banners(self):
        for rel in ("sdk/TECHNICAL_DIRECTOR_PLAYBOOK.md", "sdk/THREE_SCENE_GUIDE.md"):
            p = ROOT / rel
            if p.exists():
                head = "\n".join(p.read_text(encoding="utf-8").splitlines()[:8])
                self.assertIn("AGENTS.md", head, f"{rel} missing deprecation banner pointing to AGENTS.md")


if __name__ == "__main__":
    unittest.main()
