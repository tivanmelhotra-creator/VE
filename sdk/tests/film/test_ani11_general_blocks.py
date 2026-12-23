"""ANI-11: 10 general-purpose blocks registered in blocks.py and built in both blocks_bpy.py & blocks_three.mjs."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "sdk"))

GENERAL_BLOCKS = (
    "glb_model", "text3d", "svg_extrude", "primitive", "lathe",
    "tube_path", "instances", "particles", "device_mockup", "chart3d",
)


class TestANI11GeneralBlocks(unittest.TestCase):
    def test_general_blocks_registered_and_built_in_three(self):
        from mograph.film import blocks

        for name in GENERAL_BLOCKS:
            self.assertIn(name, blocks.REGISTRY, f"missing general block {name}")

        spec_list = [{"id": f"g_{name}", "type": name, "at": [0, 0, 0]} for name in GENERAL_BLOCKS]
        _, resolved = blocks.expand_world_blocks({"world": {"blocks": spec_list}})

        script = r"""
import * as T from './node_modules/three/build/three.module.js';
import { buildBlocks, BUILDERS } from './blocks_three.mjs';

const resolved = JSON.parse(process.argv[1]);
const root = new T.Group();
const nodes = new Map();
const ctx = {
  add(obj, ...tags) {
    root.add(obj);
    for (const tag of tags.filter(Boolean)) {
      const arr = nodes.get(tag) || [];
      arr.push(obj);
      nodes.set(tag, arr);
    }
    return obj;
  }
};
buildBlocks(T, ctx, resolved);
root.updateMatrixWorld(true);
const out = {};
for (const blk of resolved) {
  const objs = nodes.get(blk.id) || [];
  const box = new T.Box3();
  for (const o of objs) box.expandByObject(o);
  out[blk.type] = { count: objs.length, empty: box.isEmpty() };
}
console.log(JSON.stringify({ hasAll: resolved.every(b => b.type in BUILDERS), out }));
"""
        res = subprocess.run(
            ["node", "--input-type=module", "-e", script, json.dumps(resolved)],
            cwd=str(ROOT / "sdk" / "mograph" / "three_scene"),
            capture_output=True, text=True,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        d = json.loads(res.stdout)
        self.assertTrue(d["hasAll"])
        for name in GENERAL_BLOCKS:
            self.assertGreater(d["out"][name]["count"], 0, f"{name} produced 0 meshes")
            self.assertFalse(d["out"][name]["empty"], f"{name} produced empty box")


if __name__ == "__main__":
    unittest.main()
