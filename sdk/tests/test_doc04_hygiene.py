"""DOC-04: No hardcoded /home/user/webapp or /home/user/vec_work paths, and no bitgraph credentials."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class TestDOC04Hygiene(unittest.TestCase):
    def test_no_hardcoded_home_user_webapp_or_vec_work(self):
        targets = [
            ROOT / "sdk" / "V22_GUIDE.md",
            ROOT / "sdk" / "MASTER_PROJECT_GUIDE.md",
            ROOT / "sdk" / "style_bank" / "STYLE_BANK_PLAYBOOK.md",
            ROOT / "sdk" / "TOOLS_INDEX.md",
            ROOT / "sdk" / "mograph" / "mcp" / "server.py",
            ROOT / "sdk" / "mograph" / "vecanim" / "pipeline.py",
            ROOT / "sdk" / "mograph" / "vecanim" / "__main__.py",
            ROOT / "sdk" / "tools" / "setup_env.sh",
            ROOT / "sdk" / "tools" / "real3d_demo.py",
            ROOT / "CONTINUE_HERE.md",
        ]
        bad = []
        for p in targets:
            if not p.exists():
                continue
            txt = p.read_text(encoding="utf-8", errors="replace")
            for needle in ("/home/user/webapp", "/home/user/vec_work", "/home/user/vec_out"):
                if needle in txt:
                    bad.append((str(p.relative_to(ROOT)), needle))
        self.assertEqual(bad, [], f"Hardcoded /home/user paths remain: {bad}")

    def test_no_bitgraph_password_in_continue_here(self):
        p = ROOT / "CONTINUE_HERE.md"
        if p.exists():
            txt = p.read_text(encoding="utf-8", errors="replace").lower()
            self.assertNotIn("bitgraph.ir", txt, "Remove bitgraph credentials from CONTINUE_HERE.md")


if __name__ == "__main__":
    unittest.main()
