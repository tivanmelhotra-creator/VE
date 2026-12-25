"""Cue channels on grouped block parts (both engines) and fracture_tower debris before / without a demolition."""
import importlib.util
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'sdk'))

from mograph.film import compiler, physics  # noqa: E402

THREE = ROOT / 'sdk' / 'mograph' / 'three_scene'


def film(cues=()):
    return {'schema': 1, 'meta': {'id': 'group_channels', 'engine': 'three', 'fps': 24, 'duration': 4.0},
            'world': {'blocks': [{'id': 'tower', 'type': 'fracture_tower', 'params': {'storeys': 3}}]},
            'beats': [{'id': 'b1', 't0': 0, 't1': 4.0, 'title': 'x'}],
            'shots': [{'id': 'S01', 't0': 0, 't1': 4.0, 'grammar': 'hero_low', 'target': 'tower'}],
            'cues': list(cues)}


class FractureTowerDebris(unittest.TestCase):
    def test_intact_tower_shows_no_rubble_or_dust(self):
        for cues in ([], [{'at': 1.0, 'verb': 'collapse', 'node': 'tower'}]):
            channels = compiler.Film(film(cues)).channels
            for node in ('tower.rubble', 'tower.dust'):
                self.assertEqual(set(channels[node]['visible']), {0}, node)

    @unittest.skipUnless(physics.has_mujoco(), physics.NEEDS_MUJOCO)
    def test_the_demolition_cue_still_shows_them(self):
        channels = compiler.Film(film([{'at': 0.5, 'verb': 'collapse_fracture', 'node': 'tower', 'dur': 3.0}])).channels
        self.assertNotIn('tower.rubble', channels)
        self.assertNotIn('tower.dust', channels)
        self.assertEqual(max(channels['tower.s2_sh0_r0']['visible']), 1)


class ThreeGroupPaint(unittest.TestCase):
    def test_ghost_and_blink_reach_the_meshes_of_a_group_and_recompile(self):
        script = r"""
import * as T from './node_modules/three/build/three.module.js';
import { applyChannelsToObject, rememberBasePose } from './film.mjs';
const mesh = new T.Mesh(new T.BoxGeometry(1, 1, 1), new T.MeshStandardMaterial());
const group = new T.Group();
group.add(mesh);
group.userData.veTags = ['b'];
rememberBasePose(group);
const look = () => ({ transparent: mesh.material.transparent, opacity: mesh.material.opacity,
  glow: mesh.material.emissiveIntensity, version: mesh.material.version });
const out = [];
for (const vals of [{}, { ghost: 1, blink: 1 }, {}]) { applyChannelsToObject(T, group, vals); out.push(look()); }
console.log(JSON.stringify(out));
"""
        res = subprocess.run(['node', '--input-type=module', '-e', script], cwd=str(THREE), capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr)
        before, during, after = json.loads(res.stdout)
        self.assertTrue(during['transparent'])
        self.assertLess(during['opacity'], 0.3)
        self.assertGreater(during['glow'], 1.0)
        self.assertGreater(during['version'], before['version'], 'the shader must be rebuilt for transparency')
        self.assertFalse(after['transparent'])
        self.assertEqual((after['opacity'], after['glow']), (before['opacity'], before['glow']))


@unittest.skipUnless(importlib.util.find_spec('bpy'), 'bpy not installed')
class BlenderGroupChannels(unittest.TestCase):
    def test_hide_and_ghost_reach_unregistered_children(self):
        from mograph.blender import adapter, lib as L
        scene = L.reset()
        ctx = adapter.Context(ROOT)
        group = L.empty('grp')
        child, own = L.empty('child', parent=group), L.empty('own', parent=group)
        ctx.add(group, 'a')
        ctx.add(own, 'b')                                     # registered on its own: keeps its own channels
        adapter.apply_channels(ctx, {'a': {'visible': [1, 0, 0], 'ghost': [0.0, 1.0, 1.0]}}, 3)
        scene.frame_set(2)
        self.assertTrue(child.hide_render)
        self.assertEqual(child['ghost'], 1.0)
        self.assertFalse(own.hide_render)


if __name__ == '__main__':
    unittest.main()
