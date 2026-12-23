"""Regressions for defects found while reviewing the VE upgrade."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "sdk"))

from mograph.film import align_bridge, doctor, three_film  # noqa: E402


class ReviewFixes(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def test_narration_is_found_in_assets_and_wrong_path_fails(self):
        (self.dir / "assets").mkdir()
        mp3 = self.dir / "assets" / "narration.mp3"
        mp3.write_bytes(b"x")
        self.assertEqual(three_film._find_narration(self.dir, "auto"), mp3)
        with self.assertRaises(FileNotFoundError):
            three_film._find_narration(self.dir, str(self.dir / "missing.wav"))

    def test_draft_subs_use_schema_keys(self):
        subs = align_bridge.words_to_draft_subs([{"w": "a", "t": 0.0, "end": 0.4}])
        self.assertEqual(sorted(subs[0]), ["t0", "t1", "text"])

    def test_doctor_fix_clamps_fast_pulse(self):
        film = {"meta": {"duration": 2.0}, "cues": [{"verb": "pulse", "hz": 5.0}]}
        (self.dir / "film.json").write_text(json.dumps(film), encoding="utf-8")
        self.assertEqual(len(doctor.auto_fix(self.dir)), 1)
        fixed = json.loads((self.dir / "film.json").read_text(encoding="utf-8"))
        self.assertEqual(fixed["cues"][0]["hz"], 3.0)

    def test_cached_frames_expire_when_a_part_changes(self):
        parts = self.dir / "assets" / "parts"
        parts.mkdir(parents=True)
        (parts / "a.glb").write_bytes(b"one")
        before = three_film._scene_key({}, (2, 2), "draft", self.dir)
        (parts / "a.glb").write_bytes(b"two")
        self.assertNotEqual(before, three_film._scene_key({}, (2, 2), "draft", self.dir))

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg required")
    def test_lufs_reads_summary_not_first_progress_line(self):
        from mograph.pro.audio_qa import measure_lufs
        wav = self.dir / "tone.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                        "sine=frequency=440:duration=3", str(wav)], check=True)
        self.assertGreater(measure_lufs(str(wav))["integrated_lufs"], -40.0)

    def test_rot_z_spins_a_tilted_part_about_the_vertical(self):
        script = """
import * as T from './node_modules/three/build/three.module.js';
import { applyChannelsToObject, rememberBasePose } from './film.mjs';
const part = new T.Group();
part.rotation.x = Math.PI / 2;  // Y-up GLB inside the Z-up world
rememberBasePose(part);
applyChannelsToObject(T, part, { rot_z: Math.PI / 2 }, {});
console.log(JSON.stringify(new T.Vector3(0, 1, 0).applyQuaternion(part.quaternion).toArray()));
"""
        res = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True,
                             cwd=str(ROOT / "sdk" / "mograph" / "three_scene"))
        self.assertEqual(res.returncode, 0, res.stderr)
        for got, want in zip(json.loads(res.stdout), (0.0, 0.0, 1.0)):
            self.assertAlmostEqual(got, want, delta=1e-6)

if __name__ == "__main__":
    unittest.main()
