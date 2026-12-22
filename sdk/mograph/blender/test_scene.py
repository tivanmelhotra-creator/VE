"""Geometry and framing QA for a VE Blender project (no rendering).

    blender -b --factory-startup --python-exit-code 1 -P test_scene.py -- projects/corner_column [--sweep]

At each QA frame: nothing sinks below the studio floor, the narrated subjects are inside the frame and
annotations do not cut through solid parts. --sweep also checks floor/collisions once per second.
"""
import sys
from pathlib import Path

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector
from mathutils.bvhtree import BVHTree

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from mograph.blender import lib, pipeline  # noqa: E402

ANNOTATIONS = ("flow", "deflection", "twist", "torsion_arc", "CR_", "CM_", "load_rig", "torsion_rig")
SUBJECTS = {"1a": ("corner_col",), "1c": ("pano_outline",), "1d": ("corner_beam",), "2": ("load_rig",),
            "3": ("torsion_rig",), "4": ("rebar_rig",), "5a": ("jacket_rig",), "5b": ("brace_rig",),
            "6a": ("macro_rig",), "6b": ("macro_rig",), "6c": ("brace_rig", "jacket_rig")}


def visible():
    deps = bpy.context.evaluated_depsgraph_get()
    for ob in bpy.context.scene.objects:
        if ob.type in ("MESH", "CURVE") and not ob.hide_render and ob.name != "floor" and min(ob.scale) > 0.01:
            ev = ob.evaluated_get(deps)
            me = ev.to_mesh()
            if me and me.polygons:
                pts = [ev.matrix_world @ v.co for v in me.vertices]
                yield ob.name, pts, [tuple(p.vertices) for p in me.polygons]
            ev.to_mesh_clear()


def box(pts):
    return [min(p[i] for p in pts) for i in range(3)], [max(p[i] for p in pts) for i in range(3)]


def check(t, label=None):
    scene = bpy.context.scene
    scene.frame_set(lib.frame(t))
    notes, solids, failures, subjects, pairs = [], [], [], [], 0
    for name, pts, faces in visible():
        lo, hi = box(pts)
        if lo[2] < -0.47:
            failures.append(f"{name} below floor ({lo[2]:.2f})")
        if name.startswith(ANNOTATIONS):
            notes.append((name, lo, hi, pts, faces))
        elif not name.startswith(("rebar_shell",)):
            solids.append((name, lo, hi, pts, faces))
        if label and name.startswith(SUBJECTS.get(label.split()[0], ("\0",))):
            subjects += pts
    for n, lo, hi, pts, faces in notes:
        tree = None
        for s, slo, shi, spts, sfaces in solids:
            pairs += 1
            if all(lo[i] <= shi[i] and hi[i] >= slo[i] for i in range(3)):
                tree = tree or BVHTree.FromPolygons(pts, faces)
                if tree.overlap(BVHTree.FromPolygons(spts, sfaces)):
                    failures.append(f"{n} cuts {s}")
    if label and label.split()[0] in SUBJECTS:
        uv = [world_to_camera_view(scene, scene.camera, Vector(p)) for p in subjects]
        if not uv:
            failures.append("subject not visible")
        else:
            x0, x1 = min(p.x for p in uv), max(p.x for p in uv)
            y0, y1 = min(p.y for p in uv), max(p.y for p in uv)
            if x0 < 0.005 or x1 > 0.995 or y0 < 0.14 or y1 > 0.90:
                failures.append(f"subject out of frame x {x0:.2f}-{x1:.2f} y {y0:.2f}-{y1:.2f}")
    return failures, pairs


def main(argv):
    project = Path(argv[0]).resolve()
    module = pipeline.load_scene(project)
    module.build(project)
    lib.configure(bpy.context.scene, "preview")
    samples = [(label, t) for label, t in module.QA_FRAMES]
    if "--sweep" in argv:
        samples += [(None, n + 0.5) for n in range(int(module.DURATION))]
    total, bad = 0, 0
    for label, t in samples:
        failures, pairs = check(t, label)
        total += pairs
        bad += len(failures)
        if label or failures:
            print(f"VE QA {label or t} t={t}: {'ok' if not failures else failures[:4]}")
    print(f"VE QA: {len(samples)} frames, {total} annotation/solid pairs, {bad} failures")
    if bad:
        raise SystemExit(1)


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:])
