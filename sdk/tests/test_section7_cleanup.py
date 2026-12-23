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
            "sdk/examples",
            "sdk/templates",
            "sdk/tests/legacy_maghale",
            "sdk/memory_and_prompts",
            "sdk/CRAFT_REPOS_ANALYSIS.md",
            "sdk/REFERENCE_ANALYSIS.md",
            "work/input/brief_v14.md",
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


    def test_fonts_directory_intact(self):
        fonts = list((ROOT / "sdk" / "fonts").glob("*.ttf"))
        self.assertGreater(len(fonts), 50, "sdk/fonts must remain untouched")



    def test_no_personal_footage_in_work_input(self):
        for rel in (
            "work/input/raw.mp4",
            "work/input/raw.mp4.v14pack",
            "work/input/ref_novadent.mp4",
            "sdk/tests/v21_creative_synthesis_test.json",
        ):
            self.assertFalse((ROOT / rel).exists(), f"{rel} should be removed")
        from mograph.pro import doctor as pro_doctor
        self.assertEqual(pro_doctor.PACKS, {})
        self.assertEqual(pro_doctor.ORIGINALS, {})

if __name__ == "__main__":
    unittest.main()
