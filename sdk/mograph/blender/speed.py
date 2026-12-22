"""Render-time speed-ups and the Draft look. Nothing here changes what the saved studio files contain,
except the opaque/ghost material split, which renders identically."""
import bmesh
import bpy
from mathutils import Matrix

from . import compat

RED = (0.69, 0.023, 0.014)          # linear '#d93a2b'


# ------------------------------------------------------------------ opaque / ghost material split
def _ghost_values(obj):
    values = [obj.get('ghost', 0.0)]
    for curve in compat.fcurves(obj):
        if curve.data_path == '["ghost"]':
            values += [k.co.y for k in curve.keyframe_points]
    return values


def _opaque_copy(mat):
    """`name` = Principled straight to the output; the ghost mix is renamed to `name__ghost`."""
    name = mat.name
    mat.name = f'{name}__ghost'
    solid = mat.copy()
    solid.name = name
    tree = solid.node_tree
    for node in [n for n in tree.nodes if n.type in ('MIX_SHADER', 'BSDF_TRANSPARENT')]:
        tree.nodes.remove(node)
    tree.links.new(tree.nodes['Principled BSDF'].outputs[0], tree.nodes['Material Output'].inputs['Surface'])
    compat.set_if(solid, use_transparent_shadow=False)
    return solid


def split_materials():
    """Objects that never ghost get an opaque material; ghosting ones an object-linked ghost slot."""
    ghosts = {m: _opaque_copy(m) for m in list(bpy.data.materials) if m.get('ve_alpha', 0) >= 1}
    users = [o for o in bpy.data.objects if o.type in ('MESH', 'CURVE') and o.data.materials]
    mats = {o: list(o.data.materials) for o in users}
    for obj in users:
        for index, mat in enumerate(mats[obj]):
            if mat in ghosts:
                obj.data.materials[index] = ghosts[mat]
    for obj in users:
        if max(_ghost_values(obj)) <= 0:
            continue
        for index, mat in enumerate(mats[obj]):
            if mat in ghosts:
                slot = obj.material_slots[index]
                slot.link = 'OBJECT'
                slot.material = mat
    return len(ghosts)


# ------------------------------------------------------------------ static batching
def _signature(obj):
    """Objects with equal signatures look and behave identically, so their meshes can be one object."""
    if (obj.type != 'MESH' or obj.children or obj.data.shape_keys or obj.constraints
            or any(m.type != 'BEVEL' for m in obj.modifiers)):
        return None
    curves = compat.fcurves(obj)
    if any(c.data_path not in ('hide_render', 'hide_viewport', '["ghost"]', '["blink"]') for c in curves):
        return None
    animation = tuple(sorted((c.data_path, tuple((round(k.co.x, 3), round(k.co.y, 5), k.interpolation)
                                                 for k in c.keyframe_points)) for c in curves))
    materials = tuple(s.material.name if s.material else '' for s in obj.material_slots)
    return (materials, obj.parent.name if obj.parent else '', animation, obj.hide_render,
            round(obj.get('ghost', 0.0), 5), round(obj.get('blink', 0.0), 5))


def _baked_mesh(obj):
    """The object's mesh with its bevel applied, in parent space."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    for mod in obj.modifiers:
        bmesh.ops.bevel(bm, geom=bm.edges[:], offset=mod.width, segments=mod.segments, profile=mod.profile,
                        affect='EDGES', clamp_overlap=True)
    matrix = (obj.matrix_parent_inverse @ obj.matrix_basis) if obj.parent else obj.matrix_basis.copy()
    bm.transform(matrix)
    if matrix.determinant() < 0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
    mesh = bpy.data.meshes.new('part')
    bm.to_mesh(mesh)
    bm.free()
    return mesh


def batch_static(scene):
    bpy.context.view_layer.update()
    groups = {}
    for obj in list(scene.collection.all_objects):
        key = _signature(obj)
        if key is not None:
            groups.setdefault(key, []).append(obj)
    for members in groups.values():
        if len(members) < 2:
            continue
        keeper = members[0]
        joined = bmesh.new()
        for obj in members:
            part = _baked_mesh(obj)
            joined.from_mesh(part)
            bpy.data.meshes.remove(part)
        mesh = bpy.data.meshes.new(f'{keeper.name}_batch')
        joined.to_mesh(mesh)
        joined.free()
        for slot in keeper.material_slots:
            mesh.materials.append(slot.material)
        for slot in keeper.material_slots:
            slot.link = 'DATA'
        keeper.modifiers.clear()
        keeper.data = mesh
        keeper.matrix_parent_inverse = Matrix()
        if 'tex_off' in keeper:                  # the joined mesh is in parent space now
            keeper['tex_off'] = tuple(keeper.parent.matrix_world.translation) if keeper.parent else (0.0, 0.0, 0.0)
        keeper.location, keeper.rotation_euler, keeper.scale = (0, 0, 0), (0, 0, 0), (1, 1, 1)
        for obj in members[1:]:
            bpy.data.objects.remove(obj)
    return len(scene.collection.all_objects)


# ------------------------------------------------------------------ draft look
def paint_draft(scene, *_):
    """Workbench ignores shader nodes, so blink and x-ray are written into the object colour."""
    for obj in scene.objects:
        if obj.type not in ('MESH', 'CURVE') or obj.hide_render or not obj.material_slots:
            continue
        mat = obj.material_slots[0].material
        if mat is None:
            continue
        blink, ghost = obj.get('blink', 0.0), obj.get('ghost', 0.0)
        r, g, b, alpha = mat.diffuse_color
        obj.color = (r + (RED[0] - r) * blink, g + (RED[1] - g) * blink, b + (RED[2] - b) * blink,
                     max(0.06, alpha * (1 - 0.93 * ghost)))


def enable_draft():
    floor = bpy.data.objects.get('studio_floor')     # flat Workbench light turns it grey; show the backdrop
    if floor:
        floor.hide_render = True
    bpy.app.handlers.frame_change_post.append(paint_draft)


def disable_draft():
    """Must run before exit: the bpy 4.5 module never terminates with a Python handler registered."""
    if paint_draft in bpy.app.handlers.frame_change_post:
        bpy.app.handlers.frame_change_post.remove(paint_draft)
