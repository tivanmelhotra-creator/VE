"""T3-15: JS cues.merged + chain matches Python numerically across all frames and drives all 8 channels."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "sdk"))


class TestThreeChannels(unittest.TestCase):
    def test_js_merged_channels_match_python_for_template(self):
        from mograph.film import compiler, cues

        proj = ROOT / "projects" / "_template"
        compiled = compiler.compile_project(proj, with_plates=False)
        render = compiled["render"]
        total = render["frames"]
        # Reconstruct dense channels in Python from sparse compiled channels
        dense_chans = {}
        for node, ch_map in render["channels"].items():
            dense_chans[node] = {ch: cues.dense(keys, total) for ch, keys in ch_map.items()}

        # Test a representative set of multi-tag objects (like corner_col, slab, s0, etc.)
        tag_sets = [
            ["tower", "tower.col", "tower.corner_col", "tower.s0", "tower.0"],
            ["tower", "tower.slab", "tower.corner_slab", "tower.s0", "tower.0"],
            ["tower", "tower.beam", "tower.corner_beam", "tower.s1", "tower.1"],
        ]
        py_expected = {}
        for idx, tags in enumerate(tag_sets):
            m = cues.merged(dense_chans, tags, total)
            py_expected[str(idx)] = m

        script = r"""
import { evaluateMerged } from './film.mjs';
const { channels, tagSets, total } = JSON.parse(process.argv[1]);
const out = {};
for (let i = 0; i < tagSets.length; i++) {
  const tags = tagSets[i];
  const perChan = {};
  for (let f = 0; f < total; f++) {
    const vals = evaluateMerged(channels, tags, f);
    for (const [ch, v] of Object.entries(vals)) {
      if (!perChan[ch]) perChan[ch] = [];
      perChan[ch].push(v);
    }
  }
  out[String(i)] = perChan;
}
console.log(JSON.stringify(out));
"""
        payload = json.dumps({"channels": render["channels"], "tagSets": tag_sets, "total": total})
        res = subprocess.run(
            ["node", "--input-type=module", "-e", script, payload],
            cwd=str(ROOT / "sdk" / "mograph" / "three_scene"),
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, f"node failed:\n{res.stderr}")
        js_out = json.loads(res.stdout)
        for idx in py_expected:
            self.assertEqual(set(js_out[idx].keys()), set(py_expected[idx].keys()))
            for ch, py_vals in py_expected[idx].items():
                js_vals = js_out[idx][ch]
                self.assertEqual(len(js_vals), len(py_vals))
                for f, (pv, jv) in enumerate(zip(py_vals, js_vals)):
                    if isinstance(pv, (list, tuple)):
                        for a, b in zip(pv, jv):
                            self.assertAlmostEqual(a, b, delta=1e-4, msg=f"set {idx} {ch} f={f}")
                    else:
                        self.assertAlmostEqual(pv, jv, delta=1e-4, msg=f"set {idx} {ch} f={f}")

    def test_all_8_channels_apply_to_three_meshes(self):
        script = r"""
import * as T from './node_modules/three/build/three.module.js';
import { applyChannelsToObject } from './film.mjs';

const geo = new T.BoxGeometry(1, 1, 1, 2, 2, 1);
const pos = geo.attributes.position;
const sagPos = new Float32Array(pos.count * 3);
for (let i = 0; i < pos.count; i++) {
  sagPos[i*3] = pos.getX(i); sagPos[i*3+1] = pos.getY(i); sagPos[i*3+2] = pos.getZ(i) - 0.1;
}
geo.morphAttributes.position = [new T.Float32BufferAttribute(sagPos, 3)];
const mat = new T.MeshStandardMaterial({ color: 0xffffff });
const mesh = new T.Mesh(geo, mat);
mesh.position.set(1, 2, 3);
mesh.updateMorphTargets();
mesh.userData = {
  veTags: ['b', 'b.s0'],
  veBasePos: mesh.position.clone(),
  veBaseRotZ: 0,
  veBaseScale: mesh.scale.clone(),
  veBaseOpacity: 1.0,
  veBaseTransparent: false,
  veBaseEmissive: new T.Color(0x000000),
  veBaseEmissiveIntensity: 0.0,
  veGrowX: true,
};
applyChannelsToObject(T, mesh, {
  visible: 1, ghost: 0.5, blink: 0.8, loc: [0.5, -0.25, 0.1],
  rot_z: Math.PI / 2, scale: 0.5, grow: 0.4, sag: 0.75
}, { b: [0, 0] });
console.log(JSON.stringify({
  visible: mesh.visible,
  opacity: mesh.material.opacity,
  transparent: mesh.material.transparent,
  emissiveIntensity: mesh.material.emissiveIntensity,
  pos: [mesh.position.x, mesh.position.y, mesh.position.z],
  rotZ: mesh.rotation.z,
  scale: [mesh.scale.x, mesh.scale.y, mesh.scale.z],
  sag: mesh.morphTargetInfluences[0],
}));
"""
        res = subprocess.run(
            ["node", "--input-type=module", "-e", script],
            cwd=str(ROOT / "sdk" / "mograph" / "three_scene"),
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, f"node failed:\n{res.stderr}")
        d = json.loads(res.stdout)
        self.assertTrue(d["visible"])
        self.assertLess(d["opacity"], 0.9)
        self.assertTrue(d["transparent"])
        self.assertGreater(d["emissiveIntensity"], 0.5)
        self.assertAlmostEqual(d["rotZ"], 1.5707963, delta=1e-4)
        self.assertAlmostEqual(d["sag"], 0.75, delta=1e-4)
        self.assertAlmostEqual(d["scale"][0], 0.5, delta=1e-4)
        self.assertAlmostEqual(d["scale"][1], 0.2, delta=1e-4)  # 0.5 * grow(0.4)


if __name__ == "__main__":
    unittest.main()
