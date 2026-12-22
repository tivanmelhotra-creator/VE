"""Geometry / framing QA for a Blender project, run inside Blender:

    blender -b --factory-startup --python-exit-code 1 -P test_scene.py -- projects/corner_column

Checks at every QA time: (1) nothing sinks into the studio floor, (2) the narrated subjects are inside
the 9:16 frame, (3) annotation geometry (flows, torsion arc, pins) never intersects solid building parts.
"""
import sys
from pathlib import Path

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils.bvhtree import BVHTree

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from mograph.blender import lib as L          # noqa: E402
from mograph.blender.pipeline import load_scene_module  # noqa: E402

ANNOTATION = ('flow_', 'deflection', 'twist_', 'torsion_arc', 'CR_', 'CM_')
# object-name prefixes that must be fully framed in each beat
SUBJECTS = {'load': ('flow_', 'deflection', 'twist_'), 'torsion': ('torsion_arc', 'CR_', 'CM_', 'penthouse'),
            'rebar': ('front_', 'right_', 'diagonal_'), 'jacket': ('jacket_', 'batten', 'hex_bolt', 'anchor_bolt'),
            'macro': ('macro_plinth', 'rigid_', 'slide_', 'slip_track', 'fracture'),
            'intro': ('plinth', 'penthouse', 'col_', 'pergola'), 'cantilever': ('plinth', 'beam_'),
            'brace': ('plinth', 'brace', 'gusset', 'penthouse'), 'final': ('plinth', 'brace', 'penthouse', 'pergola')}


def world_mesh(obj, depsgraph):
    evaluated = obj.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh()
    verts = [evaluated.matrix_world @ v.co for v in mesh.vertices]
    faces = [tuple(p.vertices) for p in mesh.polygons]
    evaluated.to_mesh_clear()
    return verts, faces


def main():
    project = Path(sys.argv[sys.argv.index('--') + 1]).resolve()
    module = load_scene_module(project)
    scene = module.build(project)
    L.configure(scene, 'smoke')
    failures, checked = [], 0
    frames = list(module.QA_FRAMES)
    if '--sweep' in sys.argv:                     # floor + annotation collisions through the whole film
        frames += [(f'sweep {n}', n + 0.5) for n in range(int(module.DURATION))]
    for label, t in frames:
        scene.frame_set(L.frame(t))
        depsgraph = bpy.context.evaluated_depsgraph_get()
        beat = next(n for n, a, b in module.BEATS if a <= t < b)
        visible = [o for o in scene.objects
                   if o.type in {'MESH', 'CURVE'} and not o.hide_render and o.name != 'studio_floor'
                   and o.scale.length > 0.1 and o.get('ghost', 0) < 0.99]
        meshes = {o.name: world_mesh(o, depsgraph) for o in visible}
        meshes = {k: v for k, v in meshes.items() if v[0]}
        low = [k for k, (v, _) in meshes.items() if min(p.z for p in v) < -0.47]
        if low:
            failures.append(f'{label}: below studio floor: {low[:5]}')
        subjects = [k for k in meshes if k.startswith(SUBJECTS[beat])]
        sweep = label.startswith('sweep')          # elements still arriving: framing is judged on QA frames
        if not subjects and not sweep:
            failures.append(f'{label}: no subject visible')
        outside = []
        for name in subjects:
            for p in meshes[name][0]:
                ndc = world_to_camera_view(scene, scene.camera, p)
                if not (0.005 <= ndc.x <= 0.995 and 0.14 <= ndc.y <= 0.90 and ndc.z > 0):
                    outside.append(f'{name} ({ndc.x:.2f},{ndc.y:.2f})')
                    break
        if outside and not sweep:
            failures.append(f'{label}: subject outside frame: {outside[:5]}')
        notes = [k for k in meshes if k.startswith(ANNOTATION)]
        solids = [o.name for o in visible if o.name in meshes and o.type == 'MESH' and o.get('ghost', 0) < 0.3
                  and not o.name.startswith(ANNOTATION)]
        trees = {k: BVHTree.FromPolygons(*meshes[k]) for k in set(notes + solids)}
        for note in notes:
            hits = [s for s in solids if trees[note].overlap(trees[s])]
            checked += len(solids)
            if hits:
                failures.append(f'{label}: {note} intersects {hits[:4]}')
        if not sweep:
            print(f'[QA] {label:28s} beat={beat:10s} visible={len(meshes):4d} subjects={len(subjects):3d} notes={len(notes)}')
    for f in failures:
        print('[QA FAIL]', f)
    print(f'[QA] {len(frames)} frames, {checked} annotation/solid pairs, {len(failures)} failures')
    if failures:
        raise SystemExit(1)


main()
