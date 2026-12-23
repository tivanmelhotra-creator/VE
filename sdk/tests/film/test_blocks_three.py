"""T3-14: blocks_three.mjs builds all 14 Z-up blocks with per-part tags and <2cm bounds parity."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "sdk"))


class TestBlocksThree(unittest.TestCase):
    def test_all_14_blocks_built_with_separate_tags_and_bounds(self):
        from mograph.film import blocks

        spec_list = [{"id": f"b_{name}", "type": name, "at": [0, 0, 0]} for name in sorted(blocks.REGISTRY)]
        _, resolved = blocks.expand_world_blocks({"blocks": spec_list})
        script = r"""
import * as T from './node_modules/three/build/three.module.js';
import { buildBlocks, BUILDERS } from './blocks_three.mjs';

const resolved = JSON.parse(process.argv[1]);
const root = new T.Group();
const nodes = new Map();
const ctx = {
  add(obj, ...tags) {
    root.add(obj);
    for (const tag of tags) {
      if (!tag) continue;
      let arr = nodes.get(tag);
      if (!arr) { arr = []; nodes.set(tag, arr); }
      arr.push(obj);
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
  const tagCounts = {};
  for (const t of blk.tags || []) {
    tagCounts[t] = (nodes.get(`${blk.id}.${t}`) || []).length;
  }
  const hasMorph = objs.some(o => o.morphTargetInfluences && o.morphTargetInfluences.length > 0);
  out[blk.type] = {
    count: objs.length,
    empty: box.isEmpty(),
    min: box.isEmpty() ? null : [box.min.x, box.min.y, box.min.z],
    max: box.isEmpty() ? null : [box.max.x, box.max.y, box.max.z],
    tagCounts,
    hasMorph,
  };
}
const cornerObjs = new Set(nodes.get('b_rc_building.corner_col') || []);
const slabObjs = nodes.get('b_rc_building.slab') || [];
const shared = slabObjs.some(o => cornerObjs.has(o));
console.log(JSON.stringify({ builders: Object.keys(BUILDERS).sort(), out, cornerSharesSlab: shared }));
"""
        res = subprocess.run(
            ["node", "--input-type=module", "-e", script, json.dumps(resolved)],
            cwd=str(ROOT / "sdk" / "mograph" / "three_scene"),
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, f"node failed:\n{res.stderr}")
        data = json.loads(res.stdout)
        self.assertEqual(data["builders"], sorted(blocks.REGISTRY))
        self.assertFalse(data["cornerSharesSlab"], "corner_col must not share mesh group with slab")
        for blk in resolved:
            info = data["out"][blk["type"]]
            if blk["type"] == "ground":
                continue
            self.assertGreater(info["count"], 0, f"{blk['type']} produced 0 meshes")
            self.assertFalse(info["empty"], f"{blk['type']} has empty Box3")
            if blk["type"] == "rc_building":
                for req_tag in ("col", "corner_col", "slab", "beam", "core", "interior", "s0"):
                    self.assertGreater(info["tagCounts"].get(req_tag, 0), 0, f"missing tag {req_tag}")
                self.assertTrue(info["hasMorph"], "rc_building slabs/beams must have sag morph targets")
            if blk["type"] == "wall_opening":
                self.assertTrue(info["hasMorph"], "wall_opening lintel must have sag morph target")
            if blk["type"] in ("plinth", "wall_opening"):
                lo, hi = blk["bounds"]
                for i in range(3):
                    self.assertAlmostEqual(info["min"][i], lo[i], delta=0.02, msg=f"{blk['type']} min[{i}]")
                    self.assertAlmostEqual(info["max"][i], hi[i], delta=0.02, msg=f"{blk['type']} max[{i}]")


if __name__ == "__main__":
    unittest.main()
