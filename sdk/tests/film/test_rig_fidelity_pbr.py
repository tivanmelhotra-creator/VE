"""Unit tests for PBR synthesis (pbr_synth), visual fidelity audit (fidelity_audit),
zero-dependency render progress/CRLF launcher (render_progress), and Blender rig_deform API.
"""
from __future__ import annotations

import ast
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from mograph.blender import pbr_synth, render_progress
from mograph.film import fidelity_audit


class TestPbrSynth(unittest.TestCase):
    def test_derive_5_maps_and_roughness_clamps(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            # Create a textured synthetic 128x128 concrete image with a fake bright corner watermark
            rng = np.random.default_rng(42)
            base = np.clip(145 + rng.normal(0, 18, (128, 128, 3)), 40, 220).astype(np.uint8)
            base[116:128, 114:128] = 255  # bright corner watermark
            src = root / "raw_concrete.png"
            Image.fromarray(base).save(src)

            manifest = pbr_synth.derive_pbr_maps(
                albedo_path=src,
                out_dir=root / "pbr",
                stem="concrete_wall",
                material_class="concrete",
                seamless=True,
                remove_watermark=True,
            )
            self.assertEqual(manifest["size"], [128, 128])
            for key in ("albedo", "normal", "roughness", "height", "ao"):
                p = Path(manifest["files"][key])
                self.assertTrue(p.is_file(), f"missing {key} map")

            # Verify roughness is strictly clamped inside concrete matte preset [0.80, 0.94]
            r_arr = np.asarray(Image.open(manifest["files"]["roughness"]), dtype=np.float32) / 255.0
            self.assertGreaterEqual(float(r_arr.min()), 0.79)
            self.assertLessEqual(float(r_arr.max()), 0.95)

            # Verify normal map B channel stays positive (+Z outward tangent space)
            n_arr = np.asarray(Image.open(manifest["files"]["normal"]), dtype=np.uint8)
            self.assertGreater(float(n_arr[..., 2].mean()), 180.0)

    def test_external_image_gen_normal_and_roughness_passthrough(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            alb = Image.new("RGB", (64, 64), (160, 110, 90))
            nrm = Image.new("RGB", (64, 64), (128, 128, 255))
            rgh = Image.new("L", (64, 64), 128)
            alb_p, nrm_p, rgh_p = root / "a.png", root / "n.png", root / "r.png"
            alb.save(alb_p)
            nrm.save(nrm_p)
            rgh.save(rgh_p)

            manifest = pbr_synth.derive_pbr_maps(
                albedo_path=alb_p,
                out_dir=root / "out",
                stem="brick",
                material_class="brick",
                seamless=False,
                remove_watermark=False,
                external_normal_path=nrm_p,
                external_roughness_path=rgh_p,
            )
            self.assertEqual(manifest["sources"]["normal"], "external_image")
            self.assertEqual(manifest["sources"]["roughness"], "external_calibrated")


class TestFidelityAudit(unittest.TestCase):
    def _make_subject(self, size=(256, 256), defect_top_right=False) -> np.ndarray:
        arr = np.full((size[1], size[0], 3), 238, dtype=np.uint8)
        # Centered architectural block with dark windows
        arr[40:220, 64:192] = (180, 175, 165)
        for y in range(60, 200, 32):
            for x in range(80, 176, 32):
                arr[y : y + 18, x : x + 18] = (45, 55, 65)
        if defect_top_right:
            arr[10:90, 170:246] = (220, 30, 30)  # strong localized mismatch in top-right
        return arr

    def test_identical_passes_and_defect_is_localized(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            ref_p = root / "ref.png"
            good_p = root / "good.png"
            bad_p = root / "bad.png"
            heat_p = root / "heatmap.png"

            ref = self._make_subject(defect_top_right=False)
            bad = self._make_subject(defect_top_right=True)
            Image.fromarray(ref).save(ref_p)
            Image.fromarray(ref).save(good_p)
            Image.fromarray(bad).save(bad_p)

            res_good = fidelity_audit.audit_render_vs_ref(ref_p, good_p, pass_threshold=90.0)
            self.assertTrue(res_good["passed"])
            self.assertGreaterEqual(res_good["composite_score"], 99.0)

            res_bad = fidelity_audit.audit_render_vs_ref(
                ref_p, bad_p, out_heatmap_path=heat_p, pass_threshold=90.0
            )
            self.assertLess(res_bad["composite_score"], 90.0)
            self.assertEqual(res_bad["worst_region"], "top-right")
            self.assertTrue(heat_p.is_file())
            self.assertTrue(len(res_bad["actionable_defects"]) >= 1)

    def test_multiframe_sequence_catches_frozen_and_blank(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            f1 = root / "f1.png"
            f2 = root / "f2.png"
            f3 = root / "f3.png"
            base = self._make_subject()
            Image.fromarray(base).save(f1)
            Image.fromarray(base).save(f2)
            # Frozen check
            res_frozen = fidelity_audit.audit_multiframe_sequence([f1, f2], expect_motion=True)
            self.assertFalse(res_frozen["passed"])
            self.assertTrue(any("frozen" in m.lower() for m in res_frozen["issues"]))

            # Moving check
            shifted = np.roll(base, 24, axis=1)
            Image.fromarray(shifted).save(f3)
            res_ok = fidelity_audit.audit_multiframe_sequence([f1, f3], expect_motion=True)
            self.assertTrue(res_ok["passed"])


class TestRenderProgressAndRigDeform(unittest.TestCase):
    def test_ascii_crlf_bat_writer(self):
        with tempfile.TemporaryDirectory() as td:
            bat = Path(td) / "RUN_RENDER.bat"
            render_progress.write_ascii_crlf_bat(bat, "@echo off\necho Ready\n")
            raw = bat.read_bytes()
            self.assertIn(b"\r\n", raw)
            self.assertNotIn(b"\n", raw.replace(b"\r\n", b""))
            with self.assertRaises(ValueError):
                render_progress.write_ascii_crlf_bat(bat, "@echo off\necho bad \u2014 dash\n")

    def test_format_hms(self):
        self.assertEqual(render_progress.format_hms(3661), "01:01:01")

    def test_rig_deform_exports_and_syntax(self):
        src_path = Path(__file__).resolve().parents[2] / "mograph" / "blender" / "rig_deform.py"
        tree = ast.parse(src_path.read_text(encoding="utf-8"), filename=str(src_path))
        defs = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
        expected = {
            "create_organic_terrain_or_pit",
            "apply_lattice_deform",
            "rig_flexural_sway_armature",
            "animate_flexural_sway",
            "add_flexural_bend_modifier",
            "rig_tension_cable",
            "rig_telescoping_damper",
            "setup_shadow_catcher_studio",
            "make_thin_arch_glass",
            "make_animated_load_arrow",
            "make_wind_streamline",
        }
        self.assertTrue(expected.issubset(defs), f"Missing functions: {expected - defs}")


if __name__ == "__main__":
    unittest.main()
