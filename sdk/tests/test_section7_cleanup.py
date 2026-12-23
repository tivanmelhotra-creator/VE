"""Section 7 cleanup & Zero-Example policy verification."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class TestSection7Cleanup(unittest.TestCase):
    def test_dead_legacy_directories_and_files_removed(self):
        removed = [
            "work/ref_hd",
            "work/renders",
            "work/vecanim",
            "sdk/reference_v3",
            "sdk/legacy_v3",
            "sdk/html_engines",
            "sdk/tests/toonface_stress_cases.py",
            "sdk/tests/aecomp_validation.jsonl",
            "sdk/tools/push_backup.sh",
            "V20_PR_REVIEW.md",
            "sdk/V15_REVIEW.md",
            "sdk/V14_AUDIT.md",
            "projects/structural",
            "projects/maghale",
            "sdk/projects/raw01",
            "pnpm-workspace.yaml",
        ]
        for rel in removed:
            self.assertFalse((ROOT / rel).exists(), f"{rel} should have been removed")

    def test_projects_dir_contains_only_template_no_legacy_examples(self):
        entries = sorted(p.name for p in (ROOT / "projects").iterdir() if not p.name.startswith("."))
        self.assertEqual(entries, ["_template"], f"projects/ must contain only _template, found: {entries}")

    def test_gallery_moved_to_tools_gallery(self):
        for rel in ("src", "vite.config.ts", "wrangler.jsonc", "tsconfig.json", "package.json"):
            self.assertFalse((ROOT / rel).exists(), f"root should not contain gallery file {rel}")
        self.assertTrue((ROOT / "tools" / "gallery" / "package.json").is_file())
        self.assertTrue((ROOT / "tools" / "gallery" / "src").is_dir())

    def test_agents_and_taste_document_no_legacy_examples_policy(self):
        ag = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        td = (ROOT / "docs" / "TASTE.md").read_text(encoding="utf-8")
        self.assertIn("first-principles", ag.lower())
        self.assertIn("first-principles", td.lower())


if __name__ == "__main__":
    unittest.main()
