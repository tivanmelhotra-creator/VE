"""Wireframe geometry, skeleton_3d.obj and the Blender REF_SKELETON loader."""
from __future__ import annotations

import math
from pathlib import Path

CLASS_COLORS = {  # RGB, shared by the overlay and the Blender layers
    'plinth': (170, 130, 80), 'tower': (60, 80, 140), 'slab': (120, 135, 165), 'setback': (150, 60, 200),
    'link': (90, 90, 90), 'penthouse': (225, 50, 215), 'railing': (0, 175, 200), 'panel': (140, 90, 70),
    'pier': (130, 130, 130), 'window': (30, 105, 255), 'balcony': (20, 160, 55), 'louver': (240, 135, 0),
    'door': (225, 25, 25), 'span': (0, 40, 200), 'cradle': (165, 0, 0), 'bearing': (215, 180, 0),
}
FACADE = ('window', 'balcony', 'door', 'louver', 'pier', 'panel')


class _Mesh:
    def __init__(self):
        self.verts: list = []
        self.edges: list = []
        self.faces: list = []

    def loop(self, pts, close=True, face=False) -> list[int]:
        first = len(self.verts)
        self.verts += [tuple(float(c) for c in p) for p in pts]
        ids = list(range(first, len(self.verts)))
        self.edges += list(zip(ids, ids[1:])) + ([(ids[-1], ids[0])] if close and len(ids) > 2 else [])
        if face:
            self.faces.append(ids)
        return ids

    def line(self, a, b):
        self.loop([a, b], close=False)

    def prism(self, bottom, top, face=True):
        a = self.loop(bottom, face=face)
        b = self.loop(top, face=face)
        for i, (p, q) in enumerate(zip(a, b)):
            self.edges.append((p, q))
            if face:
                j = (i + 1) % len(a)
                self.faces.append([a[i], a[j], b[j], b[i]])

    def box(self, x0, x1, y0, y1, z0, z1, face=True):
        ring = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        self.prism([(x, y, z0) for x, y in ring], [(x, y, z1) for x, y in ring], face)


def geometry(el: dict) -> _Mesh:
    """Wireframe of one element (Z-up, metres)."""
    m = _Mesh()
    x0, x1, y0, y1, z0, z1 = el['aabb_m']
    cls = el['class']
    if cls in FACADE:
        along_x = el.get('face', 'front') in ('front', 'back')
        h0, h1, d = (x0, x1, y0) if along_x else (y0, y1, x0)

        def at(h, z):
            return (h, d, z) if along_x else (d, h, z)

        m.loop([at(h0, z0), at(h1, z0), at(h1, z1), at(h0, z1)])
        for h in el.get('mullions_m', []):
            m.line(at(h, z0), at(h, z1))
        if 'rail_z_m' in el:
            m.line(at(h0, el['rail_z_m']), at(h1, el['rail_z_m']))
        for i in range(el.get('fins', 0)):
            h = h0 + (i + 0.5) * (h1 - h0) / el['fins']
            m.line(at(h, z0), at(h, z1))
    elif cls == 'railing':
        for z in (z0, z1):
            m.loop([(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)])
        posts = [(x, y) for x in (x0, x1) for y in (y0, y1)]
        posts += [(x, y) for x in el.get('posts_x_m', []) if x0 < x < x1 for y in (y0, y1)]
        posts += [(x, y) for y in el.get('posts_y_m', []) if y0 < y < y1 for x in (x0, x1)]
        for x, y in posts:
            m.line((x, y, z0), (x, y, z1))
    elif cls == 'bearing':
        cx, cy, r = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2
        ring = [(cx + r * math.cos(a), cy + r * math.sin(a)) for a in (i * math.pi / 8 for i in range(16))]
        m.prism([(x, y, z0) for x, y in ring], [(x, y, z1) for x, y in ring])
    elif cls == 'cradle' and len(el.get('poly_xz_m', [])) >= 3:
        m.prism([(x, y0, z) for x, z in el['poly_xz_m']], [(x, y1, z) for x, z in el['poly_xz_m']])
    else:
        m.box(x0, x1, y0, y1, z0, z1, face=cls not in ('slab', 'setback'))
        if 'water_z_m' in el:
            z = el['water_z_m']
            m.loop([(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)])
    return m


def write_obj(path: Path, elements: list[dict]) -> None:
    out = ['# VE orthographic skeleton v2 (Z-up, metres; +Y points away from the FRONT camera)\n',
           '# object name = <semantic class>_<location>; group = semantic class\n']
    offset = 1
    for el in sorted(elements, key=lambda e: list(CLASS_COLORS).index(e['class'])):
        m = geometry(el)
        out.append(f"o {el['id']}\ng {el['class']}\n")
        out += [f'v {x:.4f} {y:.4f} {z:.4f}\n' for x, y, z in m.verts]
        out += [f'l {a + offset} {b + offset}\n' for a, b in m.edges]
        out += ['f ' + ' '.join(str(i + offset) for i in f) + '\n' for f in m.faces]
        offset += len(m.verts)
    path.write_text(''.join(out), encoding='utf-8')


_LOADER = '''"""Load the VE orthographic skeleton into Blender as locked, render-hidden REF_SKELETON layers.

Run:  blender --python load_skeleton_blender.py      (or open it in Blender's text editor and run)
"""
from pathlib import Path

import bpy

try:
    HERE = Path(__file__).resolve().parent
    if not (HERE / "skeleton_3d.obj").is_file():
        HERE = Path(__OUT__)
except NameError:
    HERE = Path(__OUT__)
COLORS = __COLORS__
IMAGES = __IMAGES__


def collection(name, parent):
    col = bpy.data.collections.get(name) or bpy.data.collections.new(name)
    if col.name not in parent.children:
        parent.children.link(col)
    col.hide_render = True
    return col


def lock(obj, col):
    for other in list(obj.users_collection):
        other.objects.unlink(obj)
    col.objects.link(obj)
    obj.hide_render = True
    obj.lock_location = obj.lock_rotation = obj.lock_scale = (True, True, True)


root = collection("REF_SKELETON", bpy.context.scene.collection)
for old in list(root.all_objects):
    bpy.data.objects.remove(old, do_unlink=True)

before = set(bpy.data.objects)
# the OBJ is already Z-up: keep its axes
bpy.ops.wm.obj_import(filepath=str(HERE / "skeleton_3d.obj"), forward_axis="Y", up_axis="Z")
for obj in [o for o in bpy.data.objects if o not in before]:
    cls = obj.name.split("_")[0]
    lock(obj, collection("REF_" + cls.upper(), root))
    obj.display_type = "WIRE"
    obj.color = (*[c / 255 for c in COLORS.get(cls, (128, 128, 128))], 1.0)
    obj.show_in_front = cls in ("bearing", "cradle")

images = collection("REF_IMAGES", root)
for name, info in IMAGES.items():
    path = HERE / info["file"]
    if not path.is_file():
        continue
    empty = bpy.data.objects.new("REF_IMAGE_" + name, None)
    images.objects.link(empty)
    empty.empty_display_type = "IMAGE"
    empty.data = bpy.data.images.load(str(path), check_existing=True)
    empty.empty_display_size = info["size"]
    empty.location = info["location"]
    empty.rotation_euler = info["rotation"]
    empty.use_empty_image_alpha = True
    empty.color[3] = 0.4
    empty.hide_render = True

if bpy.context.screen:
    for area in bpy.context.screen.areas:
        if area.type == "VIEW_3D":
            area.spaces.active.shading.wireframe_color_type = "OBJECT"
print("REF_SKELETON loaded:", len(root.all_objects), "objects from", HERE)
'''


def write_blender_loader(path: Path, images: dict) -> None:
    text = (_LOADER.replace('__OUT__', repr(str(path.parent.resolve())))
            .replace('__COLORS__', repr(CLASS_COLORS)).replace('__IMAGES__', repr(images)))
    path.write_text(text, encoding='utf-8')


def image_plane(name: str, axis, width: int, height: int, k: int, bounds: tuple) -> dict:
    """Blender placement of one view image so its pixels line up with the model (behind it)."""
    x0, x1, y0, y1, z0, _ = bounds
    h = axis.sign * (width / 2 - axis.u0) / axis.s
    w = (axis.v0 - height / 2) / axis.sv
    half = math.pi / 2
    if name == 'TOP':
        loc, rot = (h, w, z0 - 0.5), (0.0, 0.0, 0.0)
    elif axis.h_axis == 0:
        loc = (h, y1 + 1.0 if name == 'FRONT' else y0 - 1.0, w)
        rot = (half, 0.0, 0.0 if axis.sign > 0 else math.pi)
    else:
        loc = (x0 - 1.0 if name == 'RIGHT' else x1 + 1.0, h, w)
        rot = (half, 0.0, half if axis.sign > 0 else -half)
    return {'file': f'ref_{name}.png', 'size': round(max(width, height) / axis.s, 4),
            'location': [round(float(q), 4) for q in loc], 'rotation': [round(q, 6) for q in rot]}
