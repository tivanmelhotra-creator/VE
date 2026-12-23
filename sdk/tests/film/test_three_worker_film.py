"""T3-11: worker.mjs init_film command renders a real PNG frame from film.compiled.json."""
import base64
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "sdk"))


class TestThreeWorkerFilm(unittest.TestCase):
    def test_init_film_renders_template_frame_png(self):
        from mograph.film.compiler import compile_project
        proj = ROOT / "projects" / "_template"
        compiled = compile_project(proj, with_plates=False)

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
            proc.stdin.write(json.dumps({"cmd": "init_film", "compiled": compiled, "w": 180, "h": 320}) + "\n")
            proc.stdin.flush()
            init_resp = json.loads(proc.stdout.readline())
            self.assertNotIn("error", init_resp, f"init_film failed: {init_resp}")
            self.assertIn("backend", init_resp)

            proc.stdin.write(json.dumps({"cmd": "render", "f": 0}) + "\n")
            proc.stdin.flush()
            render_resp = json.loads(proc.stdout.readline())
            self.assertNotIn("error", render_resp, f"render failed: {render_resp}")
            data_url = render_resp.get("png") if isinstance(render_resp, dict) else render_resp
            self.assertIsInstance(data_url, str)
            self.assertTrue(data_url.startswith("data:image/png;base64,"))
            raw = base64.b64decode(data_url.split(",", 1)[1])
            self.assertTrue(raw.startswith(b"\x89PNG\r\n\x1a\n"))
            self.assertGreater(len(raw), 500)
        finally:
            proc.stdin.close()
            proc.wait(timeout=15)


if __name__ == "__main__":
    unittest.main()
