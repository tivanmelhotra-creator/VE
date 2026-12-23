"""T3-16: GLTFLoader is exposed in worker.mjs and loads all 7 corner_column GLB parts."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "sdk"))


class TestThreeGLTF(unittest.TestCase):
    def test_load_all_seven_corner_column_glb_parts(self):
        parts_dir = ROOT / "sdk" / "tests" / "fixtures" / "corner_column_fixture" / "assets" / "parts"
        glb_files = sorted(p.name for p in parts_dir.glob("*.glb"))
        self.assertEqual(len(glb_files), 7, f"expected 7 GLB parts, got {glb_files}")

        from mograph.film.compiler import compile_project
        compiled = compile_project(ROOT / "projects" / "_template", with_plates=False)
        compiled["render"]["parts"] = [
            {"id": Path(name).stem, "file": name, "at": [i * 0.5, 0, 1.0]}
            for i, name in enumerate(glb_files)
        ]

        worker = ROOT / "sdk" / "mograph" / "three_scene" / "worker.mjs"
        proc = subprocess.Popen(
            ["node", str(worker)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            cwd=str(worker.parent),
        )
        try:
            proc.stdin.write(json.dumps({
                "cmd": "init_film",
                "compiled": compiled,
                "w": 180,
                "h": 320,
                "assetsRoot": str(ROOT / "sdk" / "tests" / "fixtures" / "corner_column_fixture"),
            }) + "\n")
            proc.stdin.flush()
            resp = json.loads(proc.stdout.readline())
            self.assertNotIn("error", resp, f"init_film failed: {resp}")
            loaded = resp.get("loadedParts", [])
            self.assertEqual(sorted(loaded), sorted(Path(n).stem for n in glb_files))
        finally:
            proc.stdin.close()
            proc.stdout.close()
            proc.stderr.close()
            proc.wait(timeout=15)


if __name__ == "__main__":
    unittest.main()
