"""ve_doctor level 2: built geometry.  Runs inside Blender (or a Python with bpy):

    blender -b --factory-startup --python-exit-code 1 -P doctor_bpy.py -- PROJECT OUT.json
"""
import json
import math
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402
from mathutils.bvhtree import BVHTree  # noqa: E402

from mograph.blender import adapter, speed  # noqa: E402
from mograph.film import camera as C  # noqa: E402

FLOOR_Z = -0.46
COPLANAR, NEAR = 0.0005, 0.004
MIN_AREA = 0.004                    # 40 cm2
findings = {}

def report(check, level, where, message, fix, measured=None, limit=None, key=None):
    """One finding per (check, subject); later sightings only add the place."""
    slot = (check, key or message)
    if slot in findings:
        if len(findings[slot]['seen']) < 6 and where not in findings[slot]['seen']:
            findings[slot]['seen'].append(where)
        return
    findings[slot] = {'id': check, 'level': level, 'where': where, 'measured': measured, 'limit': limit,
                      'message': message, 'fix': fix, 'seen': [where]}

class Item:
    def __init__(self, obj, depsgraph):
        evaluated = obj.evaluated_get(depsgraph)
        mesh = evaluated.to_mesh()
        matrix = evaluated.matrix_world
        self.name = obj.name
        self.verts = [matrix @ v.co for v in mesh.vertices]
        self.faces = [tuple(p.vertices) for p in mesh.polygons]
        self.mats = []
        slots = obj.material_slots
        for p in mesh.polygons:
            mat = slots[p.material_index].material if slots else None
            self.mats.append((mat.name.replace('__ghost', ''), float(mat.get('ve_alpha', 1.0))) if mat else ('', 1.0))
        evaluated.to_mesh_clear()
        self.ghost = float(obj.get('ghost', 0.0))
        self.note = bool(obj.get('ve_note'))
        self.column = bool(obj.get('ve_column'))
        rest = obj.get('ve_rest')
        self.pulled = bool(rest) and math.hypot(obj.location.x - rest[0], obj.location.y - rest[1]) > 0.01
        self.alpha = min((a for _, a in self.mats), default=1.0)
        if self.verts:
            self.lo = Vector(tuple(min(v[i] for v in self.verts) for i in range(3)))
            self.hi = Vector(tuple(max(v[i] for v in self.verts) for i in range(3)))

    @property
    def solid(self):
        return not self.note and self.ghost < 0.3

def visible_items(scene):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    out = []
    for obj in scene.objects:
        if (obj.type not in ('MESH', 'CURVE') or obj.hide_render or obj.name == 'studio_floor'
                or obj.get('ghost', 0.0) >= 0.99 or min(obj.matrix_world.to_scale()) < 0.02):
            continue
        item = Item(obj, depsgraph)
        if item.faces:
            out.append(item)
    return out

def tree_of(items):
    verts, faces, owner = [], [], []
    for item in items:
        base = len(verts)
        verts += item.verts
        faces += [tuple(base + i for i in f) for f in item.faces]
        owner += [item] * len(item.faces)
    return (BVHTree.FromPolygons(verts, faces) if faces else None), owner

def first_hit(tree, owner, origin, target, skip):
    """(item, distance) of the first face not skipped on the way to target; (None, total) if clear."""
    way = target - origin
    total = way.length
    way.normalize()
    start, done = origin.copy(), 0.0
    for _ in range(64):
        hit, _, index, dist = tree.ray_cast(start, way, total - done + 0.05)
        if hit is None:
            return None, total
        if not skip(owner[index]):
            return owner[index], done + dist
        done += dist + 1e-4
        start = origin + way * done
    return None, total

# ------------------------------------------------------------------ G01 G02 G03
def area_and_centre(poly):
    area, cx, cy = 0.0, 0.0, 0.0
    for (x0, y0), (x1, y1) in zip(poly, poly[1:] + poly[:1]):
        w = x0 * y1 - x1 * y0
        area += w
        cx += (x0 + x1) * w
        cy += (y0 + y1) * w
    if abs(area) < 1e-12:
        return 0.0, (0.0, 0.0)
    return abs(area) / 2, (cx / (3 * area), cy / (3 * area))

def ccw(poly):
    signed = sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(poly, poly[1:] + poly[:1]))
    return poly if signed > 0 else poly[::-1]

def intersect(a, b):
    """Sutherland-Hodgman, convex polygons."""
    out = a
    for (x0, y0), (x1, y1) in zip(b, b[1:] + b[:1]):
        if not out:
            break
        def side(p):
            return (x1 - x0) * (p[1] - y0) - (y1 - y0) * (p[0] - x0)
        source, out = out, []
        for p, q in zip(source, source[1:] + source[:1]):
            sp, sq = side(p), side(q)
            if sp >= 0:
                out.append(p)
            if sp * sq < 0:
                t = sp / (sp - sq)
                out.append((p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t))
    return out

def coplanar_pairs(items):
    """{(item a, item b): {'gap', 'area', 'point', 'normal', 'same'}} for faces within 4 mm of one plane."""
    buckets = {}
    for item in items:
        for face, mat in zip(item.faces, item.mats):
            if len(face) < 3:
                continue
            pts = [item.verts[i] for i in face]
            normal = Vector((0, 0, 0))
            for p, q in zip(pts, pts[1:] + pts[:1]):
                normal += p.cross(q)
            if normal.length < 4e-4:                       # under 2 cm2
                continue
            normal.normalize()
            axis = max(range(3), key=lambda i: abs(normal[i]))
            canon = normal if normal[axis] > 0 else -normal
            buckets.setdefault((round(canon.x, 2), round(canon.y, 2), round(canon.z, 2)), []).append(
                (canon.dot(pts[0]), item, mat, pts, normal, canon))
    pairs = {}
    for faces in buckets.values():
        if len(faces) < 2:
            continue
        ref = faces[0][5]
        u = ref.orthogonal().normalized()
        v = ref.cross(u)
        flat = []
        for offset, item, mat, pts, normal, canon in faces:
            poly = ccw([(p.dot(u), p.dot(v)) for p in pts])
            box = (min(p[0] for p in poly), min(p[1] for p in poly), max(p[0] for p in poly),
                   max(p[1] for p in poly))
            flat.append((offset, item, mat, poly, box, normal, canon, pts[0]))
        flat.sort(key=lambda f: f[4][0])                   # sweep along u
        for i, a in enumerate(flat):
            for b in flat[i + 1:]:
                if b[4][0] >= a[4][2]:
                    break
                gap = abs(a[6].dot(b[7] - a[7]))
                if gap > NEAR or a[1] is b[1] or a[2][0] == b[2][0] or a[6].dot(b[6]) < 0.9999:
                    continue
                if a[4][1] >= b[4][3] or b[4][1] >= a[4][3]:
                    continue
                area, centre = area_and_centre(intersect(a[3], b[3]))
                if area < 2e-4:
                    continue
                same = a[5].dot(b[5]) > 0
                first, second = sorted((a, b), key=lambda f: f[1].name)
                key = (first[1].name, second[1].name, same, gap <= COPLANAR)
                slot = pairs.setdefault(key, {'items': (first[1], second[1]), 'gap': gap, 'area': 0.0, 'best': 0.0,
                                              'glass': min(a[2][1], b[2][1]) < 1, 'same': same})
                slot['area'] += area
                if area > slot['best']:
                    slot['best'] = area
                    point = u * centre[0] + v * centre[1] + a[6] * a[0]
                    slot['point'], slot['normals'] = point, (a[5].copy(), b[5].copy())
    return pairs

def check_coplanar(where, items, tree, owner, eye):
    for (a, b, same, touching), pair in coplanar_pairs(items).items():
        if pair['area'] <= MIN_AREA:
            continue
        point = pair['point']
        if not any(n.dot(eye - point) > 0 for n in pair['normals']):
            continue
        # visible = nothing opaque clearly in front; glass and x-ray surfaces (the pair's too) do not hide it
        hit, dist = first_hit(tree, owner, eye, point, lambda o: o.alpha < 1 or o.ghost > 0.3)
        ray = (point - eye).normalized()
        slack = 0.002 + pair['gap'] / max(0.1, max(abs(n.dot(ray)) for n in pair['normals']))
        if hit is not None and dist < (point - eye).length - slack:
            continue
        family = re.sub(r'[._]\d+', '', f'{a}|{b}')
        label = f'{a} / {b}'
        cm2 = round(pair['area'] * 1e4)
        if touching and pair['glass']:
            report('G02', 'error', where, f'glass contact: {label}', 'recess the glass at least 4 mm',
                   f'{cm2} cm2', '0 visible contact', family)
        elif touching and same:
            report('G01', 'error', where, f'coplanar faces fight: {label}', 'offset one face by at least 4 mm',
                   f'{cm2} cm2', '<= 40 cm2', family)
        elif not touching and same:
            report('G03', 'warning', where, f'near-coplanar ({pair["gap"] * 1000:.1f} mm): {label}',
                   'separate the faces by more than 4 mm', f'{cm2} cm2', 'gap > 4 mm', family)

# ------------------------------------------------------------------ G04 .. G08
def check_floor(where, items):
    for item in items:
        if item.lo.z < FLOOR_Z - 0.01:
            report('G04', 'error', where, f'{item.name} goes below the floor', 'raise it above the studio floor',
                   round(item.lo.z, 3), f'>= {FLOOR_Z - 0.01}', re.sub(r'[._]\d+', '', item.name))

def check_notes(where, items):
    solids = [i for i in items if i.solid and i.alpha >= 1]
    trees = {}

    def tree(item):
        if item.name not in trees:
            trees[item.name] = BVHTree.FromPolygons(item.verts, item.faces)
        return trees[item.name]

    for note in (i for i in items if i.note):
        for other in solids:
            if any(note.lo[k] > other.hi[k] or other.lo[k] > note.hi[k] for k in range(3)):
                continue
            if tree(note).overlap(tree(other)):
                report('G05', 'error', where, f'annotation {note.name} intersects {other.name}',
                       'move the annotation clear of the solid', key=re.sub(r'[._]\d+', '', f'{note.name}|{other.name}'))

def check_occlusion(where, shot, tree, owner, eye, pose):
    pts = shot['points']
    lo = Vector(tuple(min(p[i] for p in pts) for i in range(3)))
    hi = Vector(tuple(max(p[i] for p in pts) for i in range(3)))
    pad = 0.35
    total = clear = 0
    blockers = {}
    steps = (0.12, 0.5, 0.88)
    for fx in steps:
        for fy in steps:
            for fz in steps:
                p = Vector((lo.x + (hi.x - lo.x) * fx, lo.y + (hi.y - lo.y) * fy, lo.z + (hi.z - lo.z) * fz))
                total += 1
                way = p - eye
                hit, dist = first_hit(tree, owner, eye, p, lambda o: o.note or o.alpha < 1 or o.ghost > 0.3)
                if hit is None:
                    clear += 1
                    continue
                at = eye + way.normalized() * dist
                if all(lo[k] - pad <= at[k] <= hi[k] + pad for k in range(3)):
                    clear += 1
                else:
                    blockers[hit.name] = blockers.get(hit.name, 0) + 1
    share = clear / total
    if share < 0.70:
        worst = sorted(blockers, key=blockers.get, reverse=True)[:3]
        report('G06', 'error', where, f'{where}: target hidden behind {", ".join(worst)}',
               'turn the camera (az/el) or hide the blocker in this shot', f'{share:.0%} clear', '>= 70%', shot['id'])

def check_cropped(where, items, pose):
    for item in (i for i in items if i.note):
        samples = list(item.verts)
        for a, b in {tuple(sorted(e)) for f in item.faces for e in zip(f, f[1:] + f[:1])}:
            p, q = item.verts[a], item.verts[b]
            steps = int((q - p).length / 0.25)
            samples += [p.lerp(q, i / steps) for i in range(1, steps)]
        pts = [C.project(pose, v) for v in samples]
        inside = sum(1 for x, y, d in pts if d > 0 and 0 <= x <= 1080 and 0 <= y <= 1920)
        if 0 < inside < len(pts):
            report('G07', 'error', where, f'annotation {item.name} is cut off by the frame',
                   'hide it in this shot or widen the target', f'{inside / len(pts):.0%} inside', '100%',
                   re.sub(r'[._]\d+$', '', item.name) + where.split()[0])

def check_floating(where, items, tree, owner):
    for item in (i for i in items if i.column and not i.pulled):
        centre = (item.lo + item.hi) / 2
        hit, gap = None, 0.5
        for fx, fy in ((0, 0), (-.3, -.3), (.3, -.3), (.3, .3), (-.3, .3)):
            x = centre.x + fx * (item.hi.x - item.lo.x)
            y = centre.y + fy * (item.hi.y - item.lo.y)
            found, dist = first_hit(tree, owner, Vector((x, y, item.lo.z + 0.002)), Vector((x, y, item.lo.z - 0.5)),
                                    lambda o, own=item: o is own or o.note)
            if found is not None and (hit is None or dist - 0.002 < gap):
                hit, gap = found, dist - 0.002
        if hit is None and item.lo.z - (-0.01) <= 0.011:     # sits on the plinth level
            continue
        if hit is None or gap > 0.011:
            report('G08', 'error', where, f'{item.name} floats (nothing carries it)',
                   'keep the column continuous (joint fill) or hide it too', 'open' if hit is None else f'{gap * 100:.1f} cm',
                   '<= 1 cm', re.sub(r'[._]\d+', '', item.name))

def check_materials(scene, ctx):
    for obj in scene.objects:
        if obj.type not in ('MESH', 'CURVE') or obj.name == 'studio_floor':
            continue
        if max(speed._ghost_values(obj)) > 0:
            continue
        for slot in obj.material_slots:
            mat = slot.material
            if mat and mat.get('ve_alpha', 0) >= 1 and any(n.type == 'BSDF_TRANSPARENT' for n in mat.node_tree.nodes):
                report('M01', 'error', obj.name, f'{mat.name} keeps a Transparent node but is never ghosted',
                       'run speed.split_materials() before rendering', key=mat.name)

def main(project, out):
    scene, ctx, data = adapter.build(project)
    speed.split_materials()
    check_materials(scene, ctx)
    checked = []
    for shot in data['render']['shots']:
        span = shot['f1'] - shot['f0']
        frames = sorted({shot['f0'], shot['f0'] + span // 4, shot['f0'] + span // 2,
                         shot['f0'] + 3 * span // 4, shot['f1'] - 1})
        for f in frames:
            scene.frame_set(f + 1)
            bpy.context.view_layer.update()
            where = f"{shot['id']} f{f}"
            items = visible_items(scene)
            tree, owner = tree_of(items)
            if tree is None:
                continue
            row = data['render']['camera'][f]
            eye = Vector(row[0:3])
            rot = scene.camera.matrix_world.to_3x3()
            pose = C.Pose(tuple(eye), tuple(row[3:7]), row[7], tuple(rot.col[0]), tuple(rot.col[1]),
                          tuple(-rot.col[2]))
            check_floor(where, items)
            check_notes(where, items)
            check_cropped(where, items, pose)
            check_floating(where, items, tree, owner)
            if f in (shot['f0'], shot['f0'] + span // 2, shot['f1'] - 1):
                check_coplanar(where, items, tree, owner, eye)
            if f == shot['f0'] + span // 2:
                check_occlusion(shot['id'], shot, tree, owner, eye, pose)
            checked.append(f)
        print(f"[doctor] L2 {shot['id']} checked", flush=True)
    bpy.context.scene.frame_set(1)
    count = speed.batch_static(scene)
    if count > 600:
        report('P01', 'warning', 'scene', f'{count} render objects after batching', 'join static parts', count, '<= 600')
    Path(out).write_text(json.dumps({'findings': list(findings.values()), 'frames_checked': len(checked),
                                     'render_objects': count, 'blender': bpy.app.version_string},
                                    ensure_ascii=False, indent=1), encoding='utf-8')

if __name__ == '__main__':
    args = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
    main(Path(args[0]).resolve(), args[1])
