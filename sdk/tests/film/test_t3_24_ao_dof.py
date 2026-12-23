"""T3-24: Optional contact shadow / AO and DoF flags from film style in film.mjs."""
import json
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


class TestT324AoDof(unittest.TestCase):
    def test_resolve_post_style_reads_ao_and_dof_flags(self):
        script = r"""
import { resolvePostStyle } from './film.mjs';
const defCfg = resolvePostStyle({}, {});
const onCfg = resolvePostStyle({ style: { ao: true, dof: { aperture: 0.02, focus: 12 } } }, { fastPreview: false });
const fastCfg = resolvePostStyle({ style: { ao: true, dof: true } }, { fastPreview: true });
console.log(JSON.stringify({ defCfg, onCfg, fastCfg }));
"""
        res = subprocess.run(
            ["node", "--input-type=module", "-e", script],
            cwd=str(ROOT / "sdk" / "mograph" / "three_scene"),
            capture_output=True, text=True,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        d = json.loads(res.stdout)
        self.assertFalse(d["defCfg"]["ao"])
        self.assertFalse(d["defCfg"]["dof"])
        self.assertTrue(d["onCfg"]["ao"])
        self.assertTrue(d["onCfg"]["dof"])
        self.assertFalse(d["fastCfg"]["ao"])
        self.assertFalse(d["fastCfg"]["dof"])


if __name__ == "__main__":
    unittest.main()
