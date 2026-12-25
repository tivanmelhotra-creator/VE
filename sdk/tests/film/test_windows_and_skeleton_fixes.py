"""Regression tests for Windows ZIP dynamic packaging + AST import check, Blender 5.x compositor_grade, and skeleton --layers Axis dataclass."""
import tempfile
import types
import unittest
import zipfile
from dataclasses import dataclass
from pathlib import Path
from unittest import mock

import cv2
import numpy as np

import film_fixtures as F
from mograph.blender import package_windows
from mograph.film.skeleton import layers as sk_layers


@dataclass
class _FakeAxis:
    scale: float = 0.05
    u0: float = 64.0
    v0: float = 128.0


class WindowsAndSkeletonFixesTests(unittest.TestCase):
    def test_windows_zip_packs_fx_bpy_skeleton_and_passes_ast_import_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            out_zip = Path(tmp) / 've_test.zip'
            package_windows.build(F.CORNER, out=out_zip, with_narration=False)
            with zipfile.ZipFile(out_zip, 'r') as z:
                names = set(z.namelist())
            for required in (
                've_test/mograph/blender/fx_bpy.py',
                've_test/mograph/blender/demolition_bpy.py',
                've_test/mograph/blender/doctor_bpy.py',
                've_test/mograph/film/skeleton/layers.py',
            ):
                self.assertIn(required, names)
            self.assertEqual(package_windows.verify_zip_imports(out_zip), [])

    def test_blender_52_compositor_node_group_without_scene_node_tree(self):
        class _FakeNode:
            def __init__(self, kind):
                self.kind = kind
                # Blender 5.2 CompositorNodeGlare: no .glare_type/.quality attrs; uses input sockets
                self.inputs = {
                    'Image': object(),
                    'Type': types.SimpleNamespace(default_value=''),
                    'Quality': types.SimpleNamespace(default_value=''),
                    'Threshold': types.SimpleNamespace(default_value=0.0),
                    'Mix': types.SimpleNamespace(default_value=0.0),
                    'Dispersion': types.SimpleNamespace(default_value=0.0),
                }
                self.outputs = {'Image': object()}

        class _FakeNodes(list):
            def new(self, kind):
                if kind == 'CompositorNodeComposite':
                    raise RuntimeError('Blender 5.2 removed CompositorNodeComposite')
                n = _FakeNode(kind)
                self.append(n)
                return n

        class _FakeLinks(list):
            def new(self, a, b):
                self.append((a, b))

        class _FakeTree:
            def __init__(self):
                self.nodes = _FakeNodes()
                self.links = _FakeLinks()

        created_tree = _FakeTree()
        fake_bpy = types.SimpleNamespace(
            data=types.SimpleNamespace(
                node_groups=types.SimpleNamespace(new=lambda name, kind: created_tree)
            )
        )
        # Blender 5.2 Scene: has compositing_node_group=None and NO node_tree attribute
        scene = types.SimpleNamespace(compositing_node_group=None)
        fake_mu = types.SimpleNamespace(Vector=tuple, Euler=tuple, Matrix=object)
        import importlib
        import sys
        orig_compat = sys.modules.get('mograph.blender.compat')
        orig_fx = sys.modules.get('mograph.blender.fx_bpy')
        try:
            with mock.patch.dict('sys.modules', {'bpy': fake_bpy, 'mathutils': fake_mu}):
                sys.modules.pop('mograph.blender.compat', None)
                sys.modules.pop('mograph.blender.fx_bpy', None)
                from mograph.blender import compat as _c, fx_bpy as _fx
                importlib.reload(_c)
                importlib.reload(_fx)
                nt = _fx.compositor_grade(scene, bloom=True)
                self.assertIs(nt, created_tree)
                self.assertIs(scene.compositing_node_group, created_tree)
                self.assertGreaterEqual(len(nt.nodes), 3)
                glare = next(n for n in nt.nodes if n.kind == 'CompositorNodeGlare')
                self.assertEqual(glare.inputs['Type'].default_value, 'FOG_GLOW')
        finally:
            if orig_compat is not None:
                sys.modules['mograph.blender.compat'] = orig_compat
            else:
                sys.modules.pop('mograph.blender.compat', None)
            if orig_fx is not None:
                sys.modules['mograph.blender.fx_bpy'] = orig_fx
            else:
                sys.modules.pop('mograph.blender.fx_bpy', None)

    def test_skeleton_layers_accepts_axis_dataclass(self):
        with tempfile.TemporaryDirectory() as tmp:
            ldir = Path(tmp) / 'layers'
            ldir.mkdir()
            rgba = np.zeros((128, 128, 4), dtype=np.uint8)
            rgba[20:100, 30:90] = [180, 140, 110, 255]
            cv2.imwrite(str(ldir / '01_core_4views.png'), rgba)
            manifest = sk_layers.extract_layer_masks(ldir, front_axis=_FakeAxis(), img_scale=1.0)
            self.assertEqual(manifest['layer_count'], 1)
            self.assertIn('xz_m', manifest['layers'][0])


if __name__ == '__main__':
    unittest.main()
