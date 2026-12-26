"""Unit & headless Blender integration tests for organic_sculpt and polyhaven_blender v7 upgrades."""
from __future__ import annotations

import ast
import http.client
import io
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from mograph.blender import organic_sculpt, polyhaven_blender


class TestOrganicSculptBlueprintsAndFolds(unittest.TestCase):
    def test_head_and_torso_blueprints_include_negative_carves(self):
        head = organic_sculpt.build_character_head_blueprint(eye_sockets=True, ear_size=0.04)
        self.assertGreaterEqual(len(head), 12)
        negatives = [p for p in head if p.negative]
        positives = [p for p in head if not p.negative]
        # Must include negative eye sockets + negative ear hollows
        self.assertGreaterEqual(len(negatives), 4)
        self.assertGreaterEqual(len(positives), 8)

        torso = organic_sculpt.build_character_torso_limb_blueprint()
        self.assertGreaterEqual(len(torso), 5)
        self.assertTrue(all(p.radius > 0 for p in torso))

    def test_cloth_fold_displacement_pins_borders_to_zero(self):
        folds = [
            organic_sculpt.FoldSpec(axis="Z", amplitude=0.005, frequency=6.0, phase=0.3, pin_margin=0.10),
            organic_sculpt.FoldSpec(axis="X", amplitude=0.004, frequency=3.0, phase=0.7, pin_margin=0.10),
        ]
        # Borders z_norm=0.0 and z_norm=1.0 must have strictly zero displacement (prevents hem/cuff ballooning)
        for ang in (0.0, 0.7, 1.57, 3.14, 5.2):
            self.assertAlmostEqual(organic_sculpt.compute_cloth_fold_displacement(ang, 0.0, folds), 0.0, places=9)
            self.assertAlmostEqual(organic_sculpt.compute_cloth_fold_displacement(ang, 1.0, folds), 0.0, places=9)
        # Mid-garment should have non-zero sculpted fold variation
        mid_vals = [abs(organic_sculpt.compute_cloth_fold_displacement(a, 0.5, folds)) for a in (0.2, 0.9, 1.8, 2.5)]
        self.assertGreater(max(mid_vals), 0.001)


class TestPolyHavenResumableDownloadAndModes(unittest.TestCase):
    def test_resumable_range_download_recovers_from_truncation(self):
        full_payload = b"POLYHAVEN_HDRI_PAYLOAD_" * 40  # 920 bytes (> 256 min_valid_bytes)
        split_at = 320
        calls: list[dict[str, str]] = []

        class _FakeResp:
            def __init__(self, data: bytes, status: int, content_len: int, truncate: bool = False):
                self._buf = io.BytesIO(data)
                self.status = status
                self.headers = {"Content-Length": str(content_len)}
                self._truncate = truncate

            def read(self, n: int = -1) -> bytes:
                chunk = self._buf.read(n)
                if not chunk and self._truncate:
                    self._truncate = False
                    raise http.client.IncompleteRead(b"", len(full_payload) - split_at)
                return chunk

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        def fake_urlopen(req, timeout=45.0):
            hdrs = {k.lower(): v for k, v in req.header_items()}
            calls.append(hdrs)
            rng = hdrs.get("range")
            if not rng:
                # Attempt 1: deliver partial bytes then truncate
                return _FakeResp(full_payload[:split_at], 200, len(full_payload), truncate=True)
            # Attempt 2: honor Range header with 206 Partial Content
            start = int(rng.split("=")[1].split("-")[0])
            rest = full_payload[start:]
            return _FakeResp(rest, 206, len(rest), truncate=False)

        with tempfile.TemporaryDirectory() as td:
            dest = Path(td) / "studio.hdr"
            with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
                out = polyhaven_blender._download_file("https://example.invalid/studio.hdr", dest, max_retries=3)
            self.assertEqual(out, dest)
            self.assertEqual(dest.read_bytes(), full_payload)
            self.assertEqual(len(calls), 2)
            self.assertEqual(calls[1].get("range"), f"bytes={split_at}-")

    def test_v7_api_exports_and_syntax(self):
        ph_src = Path(__file__).resolve().parents[2] / "mograph" / "blender" / "polyhaven_blender.py"
        ph_tree = ast.parse(ph_src.read_text(encoding="utf-8"), filename=str(ph_src))
        ph_defs = {n.name for n in ph_tree.body if isinstance(n, ast.FunctionDef)}
        self.assertIn("build_normal_only_world_box_material", ph_defs)
        self.assertIn("_download_with_curl", ph_defs)

        os_src = Path(__file__).resolve().parents[2] / "mograph" / "blender" / "organic_sculpt.py"
        os_tree = ast.parse(os_src.read_text(encoding="utf-8"), filename=str(os_src))
        os_defs = {n.name for n in os_tree.body if isinstance(n, ast.FunctionDef)}
        for fn in (
            "build_character_head_blueprint",
            "build_character_torso_limb_blueprint",
            "compute_cloth_fold_displacement",
            "build_metaball_sculpt_mesh",
            "apply_voxel_remesh_and_smooth",
            "carve_eyelids_and_sockets",
            "create_tailored_garment_with_folds",
        ):
            self.assertIn(fn, os_defs)


class TestHeadlessBlenderV7Integration(unittest.TestCase):
    @unittest.skipUnless(shutil.which("blender"), "Blender binary not available on PATH")
    def test_blender_metaball_sculpt_cloth_folds_and_normal_only_shader(self):
        sdk_root = str(Path(__file__).resolve().parents[2])
        script = f"""
import sys, tempfile
from pathlib import Path
import bpy, bmesh
sys.path.insert(0, {sdk_root!r})

from mograph.blender import organic_sculpt, polyhaven_blender

bpy.ops.wm.read_factory_settings(use_empty=True)

# 1. Build sculpted metaball character head with negative eye sockets & voxel remesh
head_prims = organic_sculpt.build_character_head_blueprint()
head = organic_sculpt.build_metaball_sculpt_mesh(
    "TestClayHead", head_prims, resolution=0.02, voxel_size=0.015, smooth_iterations=3
)
assert len(head.data.vertices) > 50, f"Too few head verts: {{len(head.data.vertices)}}"
mod_types = [m.type for m in head.modifiers]
assert "REMESH" in mod_types and "SMOOTH" in mod_types and "DISPLACE" in mod_types, mod_types

# 2. Build sculpted eyelids
lids = organic_sculpt.carve_eyelids_and_sockets("TestLid", [(-0.03, -0.07, 1.63), (0.03, -0.07, 1.63)])
assert len(lids) == 4, len(lids)

# 3. Build tailored garment cylinder & apply pinned cloth folds
bm = bmesh.new()
bmesh.ops.create_cone(bm, cap_ends=False, segments=24, radius1=0.14, radius2=0.13, depth=0.45)
gmesh = bpy.data.meshes.new("ShirtMesh")
bm.to_mesh(gmesh)
bm.free()
shirt = bpy.data.objects.new("TestShirt", gmesh)
bpy.context.scene.collection.objects.link(shirt)
organic_sculpt.create_tailored_garment_with_folds(shirt, solidify_thickness=0.004, subsurf_levels=1)
assert "PinBorder" in shirt.vertex_groups
assert any(m.type == "SOLIDIFY" for m in shirt.modifiers)
assert any(m.type == "SUBSURF" for m in shirt.modifiers)

# 4. Build Normal/Roughness-Only Poly Haven shader (verify zero albedo TexImage node)
with tempfile.TemporaryDirectory() as td:
    img = bpy.data.images.new("dummy_nor", width=8, height=8)
    nor_p = Path(td) / "nor.png"
    img.filepath_raw = str(nor_p)
    img.file_format = "PNG"
    img.save()
    # Deliberately pass an albedo path too — normal_roughness_only MUST ignore it
    mat = polyhaven_blender.build_normal_only_world_box_material(
        "CleanCharcoalTrousers",
        map_paths={{"albedo": nor_p, "normal": nor_p, "roughness": nor_p}},
        base_color_rgba=(0.14, 0.16, 0.19, 1.0),
        color_variation=0.04,
        subsurface_weight=0.05,
        subsurface_color_rgba=(0.18, 0.20, 0.23, 1.0),
    )
    tex_nodes = [n for n in mat.node_tree.nodes if n.type == "TEX_IMAGE"]
    rgb_nodes = [n for n in mat.node_tree.nodes if n.type == "RGB"]
    # Only normal + roughness loaded (2), NOT albedo (would be 3)
    assert len(tex_nodes) == 2, f"Expected 2 TexImage nodes, got {{len(tex_nodes)}}"
    assert len(rgb_nodes) == 1, f"Expected 1 RGB node, got {{len(rgb_nodes)}}"

print("BLENDER_V7_SMOKE_OK")
"""
        with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as tf:
            tf.write(script)
            script_path = tf.name
        try:
            res = subprocess.run(
                ["blender", "--background", "--python-exit-code", "1", "--python", script_path],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=90,
                check=False,
            )
            self.assertEqual(res.returncode, 0, msg=f"Blender failed:\nSTDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}")
            self.assertIn("BLENDER_V7_SMOKE_OK", res.stdout)
        finally:
            Path(script_path).unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()


class TestMetaballRadiusCompensation(unittest.TestCase):
    def test_metaball_influence_radius_compensation(self):
        r_inf = organic_sculpt.metaball_influence_radius(0.10, threshold=0.6, stiffness=2.0)
        self.assertGreater(r_inf, 0.165)
        self.assertLess(r_inf, 0.185)
