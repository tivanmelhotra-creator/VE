"""glb_model blocks load assets/parts/<file> and fit it into `size` (both engines), instead of drawing a box."""
import json
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "sdk"))
THREE = ROOT / "sdk" / "mograph" / "three_scene"
# glTF is Y-up: 2 wide, 4 tall, 1 deep
VERTS = [(0, 0, 0), (2, 0, 0), (0, 4, 0), (0, 0, 1)]
FACES = [0, 2, 1, 0, 1, 3, 0, 3, 2, 1, 2, 3]


def write_glb(path):
    pos = b"".join(struct.pack("<3f", *v) for v in VERTS)
    idx = struct.pack(f"<{len(FACES)}H", *FACES)
    blob = pos + idx
    doc = {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0}],
           "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "indices": 1}]}],
           "buffers": [{"byteLength": len(blob)}],
           "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": len(pos)},
                           {"buffer": 0, "byteOffset": len(pos), "byteLength": len(idx)}],
           "accessors": [{"bufferView": 0, "componentType": 5126, "count": len(VERTS), "type": "VEC3",
                          "min": [0, 0, 0], "max": [2, 4, 1]},
                         {"bufferView": 1, "componentType": 5123, "count": len(FACES), "type": "SCALAR"}]}
    js = json.dumps(doc).encode()
    js += b" " * (-len(js) % 4)
    blob += b"\0" * (-len(blob) % 4)
    path.write_bytes(struct.pack("<4sII", b"glTF", 2, 28 + len(js) + len(blob))
                     + struct.pack("<I4s", len(js), b"JSON") + js + struct.pack("<I4s", len(blob), b"BIN\0") + blob)


class TestGlbModel(unittest.TestCase):
    def test_three_fits_model_into_size(self):
        script = """
import * as T from './node_modules/three/build/three.module.js';
import { fitGlbGeometry } from './blocks_three.mjs';
const g = new T.BufferGeometry();
g.setAttribute('position', new T.Float32BufferAttribute(%s, 3));
g.setIndex(%s);
const root = new T.Group();
root.add(new T.Mesh(g));
const out = fitGlbGeometry(T, root, [1, 1, 1]);
out.computeBoundingBox();
console.log(JSON.stringify([...out.boundingBox.min.toArray(), ...out.boundingBox.max.toArray()]));
""" % (json.dumps([c for v in VERTS for c in v]), json.dumps(FACES))
        res = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, cwd=str(THREE))
        self.assertEqual(res.returncode, 0, res.stderr)
        for got, want in zip(json.loads(res.stdout), (-0.25, -0.125, -0.5, 0.25, 0.125, 0.5)):
            self.assertAlmostEqual(got, want, delta=1e-5)

    def test_three_worker_loads_the_model(self):
        from mograph.film.compiler import compile_project
        compiled = compile_project(ROOT / "projects" / "_template", with_plates=False)
        compiled["render"]["blocks"] = [{"id": "g", "type": "glb_model", "at": [0, 0, 0],
                                         "params": {"file": "tet.glb", "size": [1, 1, 1]}}]
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "assets" / "parts").mkdir(parents=True)
            write_glb(Path(td) / "assets" / "parts" / "tet.glb")
            msgs = [{"cmd": "init_film", "compiled": compiled, "w": 180, "h": 320, "assetsRoot": td},
                    {"cmd": "render", "f": 0}]
            res = subprocess.run(["node", str(THREE / "worker.mjs")], input="".join(json.dumps(m) + "\n" for m in msgs),
                                 capture_output=True, text=True, timeout=180)
        replies = [json.loads(line) for line in res.stdout.splitlines() if line.startswith("{")]
        self.assertEqual(len(replies), 2, res.stdout[-600:] + res.stderr[-600:])
        self.assertEqual(replies[0].get("loadedParts"), ["tet.glb"], replies[0])
        self.assertIn("png", replies[1], str(replies[1])[:300])

    def test_blender_fits_model_into_size(self):
        try:
            import bpy  # noqa: F401
        except ImportError:
            self.skipTest("bpy not installed")
        with tempfile.TemporaryDirectory() as td:
            glb = Path(td) / "tet.glb"
            write_glb(glb)
            code = ("import bpy, json; from mograph.blender import lib as L;"
                    f"m = L.import_fitted({str(glb)!r}, L.material('m', '#888888'), (1, 1, 1));"
                    "print('BOUNDS', json.dumps([f(v.co[i] for v in m.vertices) for f in (min, max) for i in range(3)]))")
            res = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                                 cwd=str(ROOT / "sdk"), timeout=180)
        line = next((x for x in res.stdout.splitlines() if x.startswith("BOUNDS")), None)
        self.assertIsNotNone(line, res.stdout[-600:] + res.stderr[-600:])
        for got, want in zip(json.loads(line[7:]), (-0.25, -0.125, -0.5, 0.25, 0.125, 0.5)):
            self.assertAlmostEqual(got, want, delta=1e-5)


if __name__ == "__main__":
    unittest.main()
