"""bpy helpers shared by headless VE scenes (Blender 3.4 - 5.x, see compat.py).

Everything animated is stored as real keyframes (no Python handlers), so the saved
.blend stays fully editable.  Two object properties drive every PBR material:
  ghost  0..1  fade to x-ray
  blink  0..1  red semantic emission
"""
import math
import random

import bpy
from mathutils import Matrix, Vector

from . import compat

FPS = 24


def frame(t):
    """Blender frame of time t: floor(t * fps + 0.5) + 1, the same rule as mograph.film.timing."""
    return int(math.floor(t * FPS + 0.5 + 1e-9)) + 1


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    _CUBES.clear()                      # cached meshes die with the old file
    scene = bpy.context.scene
    scene.render.fps = FPS
    return scene


# ------------------------------------------------------------------ materials
def srgb(hexcolor, alpha=1.0):
    def lin(c):
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    h = hexcolor.lstrip('#')
    return tuple(lin(int(h[i:i + 2], 16) / 255) for i in (0, 2, 4)) + (alpha,)


def _attr(nodes, name):
    node = nodes.new('ShaderNodeAttribute')
    node.attribute_type = 'OBJECT'
    node.attribute_name = name
    return node


def material(name, color, rough=0.6, metal=0.0, noise=0.0, noise_scale=6.0, grain=None,
             alpha=1.0, glow='#ff2a1f', emit=0.0, transmission=0.0, ior=1.45, veins=None, ao=0.0,
             clearcoat=0.0, clearcoat_rough=0.08, subsurface=0.0, anisotropic=0.0,
             iridescence=0.0, edge_wear=0.0, wear_color='#c9ccd1',
             dirt=0.0, dirt_color='#2a2621', triplanar_image=None, fresnel_rim=0.0, rim_color='#ffffff',
             clearcoat_flake=0.0, flake_scale=140.0, leaf_translucency=0.0, translucency_color=None):
    """Principled PBR with procedural variation + ghost/blink object controls."""
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = srgb(color, alpha)         # viewport + FBX fallback for the node graph
    mat.roughness, mat.metallic = rough, metal
    mat['ve_alpha'] = float(alpha)                 # marks a ghostable material for split_materials()
    nt = compat.node_tree(mat)
    nodes, link = nt.nodes, nt.links.new
    bsdf = nodes['Principled BSDF']
    out = nodes['Material Output']
    bsdf.inputs['Base Color'].default_value = srgb(color)
    bsdf.inputs['Roughness'].default_value = rough
    bsdf.inputs['Metallic'].default_value = metal
    if transmission > 0.0:
        for sock_name in ('Transmission Weight', 'Transmission'):
            if sock_name in bsdf.inputs:
                bsdf.inputs[sock_name].default_value = float(transmission)
                break
        if 'IOR' in bsdf.inputs:
            bsdf.inputs['IOR'].default_value = float(ior)
    eff_coat = max(float(clearcoat), 0.7 if clearcoat_flake > 0.0 else 0.0)
    if eff_coat > 0.0:
        for sock_name in ('Coat Weight', 'Clearcoat'):
            if sock_name in bsdf.inputs:
                bsdf.inputs[sock_name].default_value = eff_coat
                break
        for sock_name in ('Coat Roughness', 'Clearcoat Roughness'):
            if sock_name in bsdf.inputs:
                bsdf.inputs[sock_name].default_value = float(clearcoat_rough)
                break
    if clearcoat_flake > 0.0:
        fl_tc = nodes.new('ShaderNodeTexCoord')
        fl_vor = nodes.new('ShaderNodeTexVoronoi')
        fl_vor.feature = 'F1'
        fl_vor.inputs['Scale'].default_value = float(flake_scale)
        link(fl_tc.outputs['Object'], fl_vor.inputs['Vector'])
        fl_bump = nodes.new('ShaderNodeBump')
        fl_bump.inputs['Strength'].default_value = min(0.35, float(clearcoat_flake) * 0.25)
        fl_bump.inputs['Distance'].default_value = 0.008
        link(fl_vor.outputs['Distance'], fl_bump.inputs['Height'])
        for sock_name in ('Coat Normal', 'Clearcoat Normal', 'Normal'):
            if sock_name in bsdf.inputs and not bsdf.inputs[sock_name].links:
                link(fl_bump.outputs['Normal'], bsdf.inputs[sock_name])
                break
    if subsurface > 0.0:
        for sock_name in ('Subsurface Weight', 'Subsurface'):
            if sock_name in bsdf.inputs:
                bsdf.inputs[sock_name].default_value = float(subsurface)
                break
    if anisotropic > 0.0 and 'Anisotropic' in bsdf.inputs:
        bsdf.inputs['Anisotropic'].default_value = float(anisotropic)
    if triplanar_image:
        img = bpy.data.images.load(str(triplanar_image), check_existing=True)
        tc = nodes.new('ShaderNodeTexCoord')
        tex_img = nodes.new('ShaderNodeTexImage')
        tex_img.image = img
        tex_img.projection = 'BOX'
        tex_img.projection_blend = 0.25
        link(tc.outputs['Object'], tex_img.inputs['Vector'])
        link(tex_img.outputs['Color'], bsdf.inputs['Base Color'])
    if noise or grain:
        # object space + rest position (tex_off): the grain stays on the part when it moves
        coord = nodes.new('ShaderNodeTexCoord')
        rest = nodes.new('ShaderNodeVectorMath')
        link(coord.outputs['Object'], rest.inputs[0])
        link(_attr(nodes, 'tex_off').outputs['Vector'], rest.inputs[1])
        scale = nodes.new('ShaderNodeVectorMath')
        scale.operation = 'MULTIPLY'
        scale.inputs[1].default_value = grain or (1, 1, 1)
        link(rest.outputs[0], scale.inputs[0])
        tex = nodes.new('ShaderNodeTexNoise')
        tex.inputs['Scale'].default_value = noise_scale
        tex.inputs['Detail'].default_value = 10
        if 'Roughness' in tex.inputs:
            tex.inputs['Roughness'].default_value = 0.65
        link(scale.outputs[0], tex.inputs['Vector'])
        ramp = nodes.new('ShaderNodeMapRange')
        ramp.inputs['From Min'].default_value = 0.28
        ramp.inputs['From Max'].default_value = 0.72
        ramp.inputs['To Min'].default_value = 1 - noise
        ramp.inputs['To Max'].default_value = 1 + noise * 0.55
        link(tex.outputs['Fac'], ramp.inputs['Value'])
        # Multi-scale macro weathering blended with fine grain for realistic architectural concrete/wood
        val_out = ramp.outputs['Result']
        if noise >= 0.10:
            macro = nodes.new('ShaderNodeTexNoise')
            macro.inputs['Scale'].default_value = max(0.8, noise_scale * 0.18)
            macro.inputs['Detail'].default_value = 5
            link(scale.outputs[0], macro.inputs['Vector'])
            mramp = nodes.new('ShaderNodeMapRange')
            mramp.inputs['From Min'].default_value = 0.25
            mramp.inputs['From Max'].default_value = 0.75
            mramp.inputs['To Min'].default_value = 1 - noise * 0.75
            mramp.inputs['To Max'].default_value = 1 + noise * 0.35
            link(macro.outputs['Fac'], mramp.inputs['Value'])
            comb = nodes.new('ShaderNodeMath')
            comb.operation = 'MULTIPLY'
            link(val_out, comb.inputs[0])
            link(mramp.outputs['Result'], comb.inputs[1])
            val_out = comb.outputs['Value']
        mul = nodes.new('ShaderNodeVectorMath')
        mul.operation = 'SCALE'
        mul.inputs[0].default_value = srgb(color)[:3]
        link(val_out, mul.inputs['Scale'])
        base_out = mul.outputs[0]
        if ao > 0.0:
            ao_node = nodes.new('ShaderNodeAmbientOcclusion')
            ao_node.samples = 8
            ao_node.inputs['Distance'].default_value = 0.90
            ao_ramp = nodes.new('ShaderNodeMapRange')
            ao_ramp.inputs['From Min'].default_value = 0.15
            ao_ramp.inputs['From Max'].default_value = 1.0
            ao_ramp.inputs['To Min'].default_value = max(0.35, 1.0 - float(ao))
            ao_ramp.inputs['To Max'].default_value = 1.0
            link(ao_node.outputs['AO'], ao_ramp.inputs['Value'])
            ao_mul = nodes.new('ShaderNodeVectorMath')
            ao_mul.operation = 'SCALE'
            link(base_out, ao_mul.inputs[0])
            link(ao_ramp.outputs['Result'], ao_mul.inputs['Scale'])
            base_out = ao_mul.outputs[0]
        link(base_out, bsdf.inputs['Base Color'])
        # Tactile roughness micro-variation (prevents smooth/soapy plastic look on concrete & stone)
        r_var = nodes.new('ShaderNodeMapRange')
        r_var.inputs['From Min'].default_value = 0.25
        r_var.inputs['From Max'].default_value = 0.75
        r_var.inputs['To Min'].default_value = max(0.04, rough - noise * 0.6)
        r_var.inputs['To Max'].default_value = min(0.98, rough + noise * 0.5)
        link(tex.outputs['Fac'], r_var.inputs['Value'])
        link(r_var.outputs['Result'], bsdf.inputs['Roughness'])
        bump = nodes.new('ShaderNodeBump')
        bump.inputs['Strength'].default_value = min(0.55, 0.28 + noise * 1.4)
        bump.inputs['Distance'].default_value = 0.035
        link(tex.outputs['Fac'], bump.inputs['Height'])
        link(bump.outputs['Normal'], bsdf.inputs['Normal'])
    if veins:                                         # organic domain-warped caustic network
        coord = nodes.new('ShaderNodeTexCoord')
        warp = nodes.new('ShaderNodeTexNoise')
        warp.inputs['Scale'].default_value = 1.2
        warp.inputs['Detail'].default_value = 4
        link(coord.outputs['Object'], warp.inputs['Vector'])
        mix_v = nodes.new('ShaderNodeMix')
        mix_v.data_type = 'VECTOR'
        mix_v.inputs[0].default_value = 0.22
        link(coord.outputs['Object'], mix_v.inputs[4])
        link(warp.outputs['Color'], mix_v.inputs[5])
        cells = nodes.new('ShaderNodeTexVoronoi')
        cells.feature = 'DISTANCE_TO_EDGE'
        cells.inputs['Scale'].default_value = 1.8
        link(mix_v.outputs[1], cells.inputs['Vector'])
        line = nodes.new('ShaderNodeMapRange')
        line.inputs['From Max'].default_value = 0.09
        line.inputs['To Min'].default_value = 0.75
        line.inputs['To Max'].default_value = 0.0
        link(cells.outputs['Distance'], line.inputs['Value'])
        light = nodes.new('ShaderNodeMix')
        light.data_type = 'RGBA'
        light.inputs[6].default_value = srgb(color)
        light.inputs[7].default_value = srgb(veins)
        link(line.outputs['Result'], light.inputs[0])
        link(light.outputs[2], bsdf.inputs['Base Color'])
    # Optional curvature-based convex edge wear, concave crevice dirt, and thin-film iridescence
    if edge_wear > 0.0:
        geom = nodes.new('ShaderNodeNewGeometry')
        wear_ramp = nodes.new('ShaderNodeMapRange')
        wear_ramp.inputs['From Min'].default_value = 0.515
        wear_ramp.inputs['From Max'].default_value = 0.62
        wear_ramp.inputs['To Min'].default_value = 0.0
        wear_ramp.inputs['To Max'].default_value = min(1.0, float(edge_wear))
        link(geom.outputs['Pointiness'], wear_ramp.inputs['Value'])
        wear_mix = nodes.new('ShaderNodeMix')
        wear_mix.data_type = 'RGBA'
        base_sock = bsdf.inputs['Base Color']
        if base_sock.links:
            link(base_sock.links[0].from_socket, wear_mix.inputs[6])
        else:
            wear_mix.inputs[6].default_value = base_sock.default_value
        wear_mix.inputs[7].default_value = srgb(wear_color)
        link(wear_ramp.outputs['Result'], wear_mix.inputs[0])
        link(wear_mix.outputs[2], base_sock)
    if dirt > 0.0:
        ao_d = nodes.new('ShaderNodeAmbientOcclusion')
        ao_d.samples = 8
        ao_d.inputs['Distance'].default_value = 1.1
        dirt_ramp = nodes.new('ShaderNodeMapRange')
        dirt_ramp.inputs['From Min'].default_value = 0.25
        dirt_ramp.inputs['From Max'].default_value = 0.85
        dirt_ramp.inputs['To Min'].default_value = min(1.0, float(dirt))
        dirt_ramp.inputs['To Max'].default_value = 0.0
        link(ao_d.outputs['AO'], dirt_ramp.inputs['Value'])
        dirt_mix = nodes.new('ShaderNodeMix')
        dirt_mix.data_type = 'RGBA'
        base_sock = bsdf.inputs['Base Color']
        if base_sock.links:
            link(base_sock.links[0].from_socket, dirt_mix.inputs[6])
        else:
            dirt_mix.inputs[6].default_value = base_sock.default_value
        dirt_mix.inputs[7].default_value = srgb(dirt_color)
        link(dirt_ramp.outputs['Result'], dirt_mix.inputs[0])
        link(dirt_mix.outputs[2], base_sock)
    if iridescence > 0.0:
        lw = nodes.new('ShaderNodeLayerWeight')
        lw.inputs['Blend'].default_value = 0.35
        irid_ramp = nodes.new('ShaderNodeValToRGB')
        elems = irid_ramp.color_ramp.elements
        elems[0].position, elems[0].color = 0.15, (0.35, 0.72, 0.95, 1.0)
        elems[1].position, elems[1].color = 0.85, (0.85, 0.48, 0.88, 1.0)
        link(lw.outputs['Facing'], irid_ramp.inputs['Fac'])
        irid_mix = nodes.new('ShaderNodeMix')
        irid_mix.data_type = 'RGBA'
        irid_mix.inputs[0].default_value = min(0.45, float(iridescence) * 0.45)
        base_sock = bsdf.inputs['Base Color']
        if base_sock.links:
            link(base_sock.links[0].from_socket, irid_mix.inputs[6])
        else:
            irid_mix.inputs[6].default_value = base_sock.default_value
        link(irid_ramp.outputs['Color'], irid_mix.inputs[7])
        link(irid_mix.outputs[2], base_sock)
    if fresnel_rim > 0.0:
        fr_lw = nodes.new('ShaderNodeLayerWeight')
        fr_lw.inputs['Blend'].default_value = 0.25
        fr_pow = nodes.new('ShaderNodeMath')
        fr_pow.operation = 'POWER'
        fr_pow.inputs[1].default_value = 3.2
        fr_mul = nodes.new('ShaderNodeMath')
        fr_mul.operation = 'MULTIPLY'
        fr_mul.inputs[1].default_value = min(0.65, float(fresnel_rim))
        link(fr_lw.outputs['Fresnel'], fr_pow.inputs[0])
        link(fr_pow.outputs['Value'], fr_mul.inputs[0])
        fr_mix = nodes.new('ShaderNodeMix')
        fr_mix.data_type = 'RGBA'
        base_sock = bsdf.inputs['Base Color']
        if base_sock.links:
            link(base_sock.links[0].from_socket, fr_mix.inputs[6])
        else:
            fr_mix.inputs[6].default_value = base_sock.default_value
        fr_mix.inputs[7].default_value = srgb(rim_color)
        link(fr_mul.outputs['Value'], fr_mix.inputs[0])
        link(fr_mix.outputs[2], base_sock)
    # blink: tint the surface red and add a modest glow, both controlled per object
    blink = _attr(nodes, 'blink')
    tint = nodes.new('ShaderNodeMix')
    tint.data_type = 'RGBA'
    base = bsdf.inputs['Base Color']
    if base.links:
        link(base.links[0].from_socket, tint.inputs[6])
    else:
        tint.inputs[6].default_value = base.default_value
    tint.inputs[7].default_value = srgb(glow)
    link(blink.outputs['Fac'], tint.inputs[0])
    link(tint.outputs[2], base)
    compat.emission_color(bsdf).default_value = srgb(glow if emit == 0 else color)
    strength = nodes.new('ShaderNodeMath')
    strength.operation = 'MULTIPLY_ADD'
    strength.inputs[1].default_value = 0.55
    strength.inputs[2].default_value = emit
    link(blink.outputs['Fac'], strength.inputs[0])
    link(strength.outputs[0], bsdf.inputs['Emission Strength'])
    # ghost / constant alpha: mix with a transparent shader
    ghost = _attr(nodes, 'ghost')
    fac = nodes.new('ShaderNodeMath')
    fac.operation = 'MULTIPLY_ADD'
    fac.use_clamp = True
    fac.inputs[1].default_value = 0.93 * alpha
    fac.inputs[2].default_value = 1 - alpha
    link(ghost.outputs['Fac'], fac.inputs[0])
    surf_sock = bsdf.outputs[0]
    if leaf_translucency > 0.0:
        transl = nodes.new('ShaderNodeBsdfTranslucent')
        transl.inputs['Color'].default_value = srgb(translucency_color or color)
        lmix = nodes.new('ShaderNodeMixShader')
        lmix.inputs['Fac'].default_value = min(0.65, float(leaf_translucency))
        link(surf_sock, lmix.inputs[1])
        link(transl.outputs[0], lmix.inputs[2])
        surf_sock = lmix.outputs[0]
    clear = nodes.new('ShaderNodeBsdfTransparent')
    mix = nodes.new('ShaderNodeMixShader')
    link(fac.outputs[0], mix.inputs['Fac'])
    link(surf_sock, mix.inputs[1])
    link(clear.outputs[0], mix.inputs[2])
    link(mix.outputs[0], out.inputs['Surface'])
    return mat


# ------------------------------------------------------------------ geometry
def link_object(obj, parent=None, collection=None):
    (collection or bpy.context.scene.collection).objects.link(obj)
    if parent is not None:
        obj.parent = parent
        obj.matrix_parent_inverse = parent.matrix_basis.inverted()
    return obj


def empty(name, at=(0, 0, 0), parent=None):
    obj = bpy.data.objects.new(name, None)
    obj.location = at
    return link_object(obj, parent)


_CUBES = {}


def _box_mesh(size, bevel, mat):
    key = (tuple(round(v, 4) for v in size), bevel, mat.name)
    if key in _CUBES:
        return _CUBES[key]
    sx, sy, sz = (v / 2 for v in size)
    verts = [(x, y, z) for x in (-sx, sx) for y in (-sy, sy) for z in (-sz, sz)]
    faces = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    mesh = bpy.data.meshes.new('box')
    mesh.from_pydata(verts, [], faces)
    mesh.materials.append(mat)
    _CUBES[key] = mesh
    return mesh


def box(name, at, size, mat, parent=None, bevel=0.012):
    obj = bpy.data.objects.new(name, _box_mesh(size, bevel, mat))
    obj.location = at
    link_object(obj, parent)
    if bevel and min(size) > bevel * 3:
        mod = obj.modifiers.new('chamfer', 'BEVEL')
        mod.width = bevel
        mod.segments = 1
    return obj


def sag_box(name, at, size, mat, field, parent=None, cuts=14):
    """Subdivided box with a 'sag' shape key; field(x, y, z) -> vertical drop in world units."""
    import bmesh
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1)
    bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=cuts, use_grid_fill=True)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh)
    obj.location = at
    link_object(obj, parent)
    obj.shape_key_add(name='Basis')
    key = obj.shape_key_add(name='sag')
    for point in key.data:
        point.co.z -= field(at[0] + point.co.x, at[1] + point.co.y, at[2] + point.co.z)
    return obj


def cylinder(name, a, b, radius, mat, parent=None, sides=20, radius_end=None):
    """Cylinder / cone between two points."""
    a, b = Vector(a), Vector(b)
    d = b - a
    length = d.length
    r2 = radius if radius_end is None else radius_end
    ring = [(math.cos(i * math.tau / sides), math.sin(i * math.tau / sides)) for i in range(sides)]
    verts = [(c * radius, s * radius, -length / 2) for c, s in ring]
    verts += [(c * r2, s * r2, length / 2) for c, s in ring]
    faces = [(i, (i + 1) % sides, sides + (i + 1) % sides, sides + i) for i in range(sides)]
    faces += [tuple(range(sides - 1, -1, -1)), tuple(range(sides, sides * 2))]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh)
    obj.location = (a + b) / 2
    obj.rotation_euler = d.to_track_quat('Z', 'Y').to_euler()
    return link_object(obj, parent)


def tube(name, points, radius, mat, parent=None, closed=False):
    """Real round bar: a bevelled poly curve (editable in the .blend)."""
    curve = bpy.data.curves.new(name, 'CURVE')
    curve.dimensions = '3D'
    curve.bevel_depth = radius
    curve.bevel_resolution = 3
    curve.use_fill_caps = True
    spline = curve.splines.new('POLY')
    spline.points.add(len(points) - 1)
    for point, co in zip(spline.points, points):
        point.co = (*co, 1)
    spline.use_cyclic_u = closed
    curve.materials.append(mat)
    obj = bpy.data.objects.new(name, curve)
    return link_object(obj, parent)


def arrow(name, points, radius, mat, parent=None, head=3.6):
    """Tube + cone head that ends exactly at the last point."""
    pts = [Vector(p) for p in points]
    direction = (pts[-1] - pts[-2]).normalized()
    head_len = radius * head * 1.5
    body = pts[:-1] + [pts[-1] - direction * head_len * 0.9]
    stem = tube(name, [tuple(p) for p in body], radius, mat, parent)
    tip = cylinder(name + '_head', pts[-1] - direction * head_len, pts[-1], radius * head, mat,
                   parent, radius_end=0.001)
    tip['ve_tip'] = 1
    if len(body) == 2:
        delta = body[-1] - body[0]
        tip['ve_tip_delta'] = (float(delta.x), float(delta.y), float(delta.z))
    return stem, tip


def rounded_rect(cx, cz, w, h, r, plane):
    """Closed stirrup path. plane(u, v) maps section coordinates to 3D."""
    pts = []
    for (sx, sz, a0) in ((1, 1, 0), (-1, 1, 90), (-1, -1, 180), (1, -1, 270)):
        for i in range(6):
            a = math.radians(a0 + i * 18)
            pts.append(plane(cx + sx * (w / 2 - r) + r * math.cos(a), cz + sz * (h / 2 - r) + r * math.sin(a)))
    return pts


def import_part(path, mat=None, keep_materials=False):
    """Import a GLB/glTF once; return its mesh datablock (transforms applied) for instancing.
    Set keep_materials=True to preserve original photoscanned PBR textures."""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(path))
    new = [o for o in bpy.data.objects if o not in before]
    meshes = [o for o in new if o.type == 'MESH']
    if not meshes:
        raise RuntimeError(f'No mesh in {path}')
    obj = meshes[0]
    mesh = obj.data.copy()
    mesh.transform(obj.matrix_world)
    if not keep_materials and mat is not None:
        mesh.materials.clear()
        mesh.materials.append(mat)
    for o in new:
        bpy.data.objects.remove(o)
    return mesh


def import_fitted(path, mat=None, size=(1.0, 1.0, 1.0), keep_materials=False):
    """Every mesh of a GLB/glTF as one datablock, scaled uniformly to fit size (w, d, h), centred on its
    origin and resting on the floor of that box. Set keep_materials=True to retain scanned PBR materials."""
    import bmesh
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(path))
    new = [o for o in bpy.data.objects if o not in before]
    bpy.context.view_layer.update()
    bm = bmesh.new()
    preserved_mats = []
    for o in new:
        if o.type == 'MESH':
            part = o.data.copy()
            part.transform(o.matrix_world)
            if keep_materials:
                for m in part.materials:
                    if m is not None and m not in preserved_mats:
                        preserved_mats.append(m)
            bm.from_mesh(part)
            bpy.data.meshes.remove(part)
    for o in new:
        bpy.data.objects.remove(o)
    if not bm.verts:
        bm.free()
        return None
    lo = [min(v.co[i] for v in bm.verts) for i in range(3)]
    hi = [max(v.co[i] for v in bm.verts) for i in range(3)]
    s = min((size[i] / (hi[i] - lo[i]) for i in range(3) if hi[i] - lo[i] > 1e-9), default=1.0)
    for v in bm.verts:
        v.co = ((v.co.x - (lo[0] + hi[0]) / 2) * s, (v.co.y - (lo[1] + hi[1]) / 2) * s,
                (v.co.z - lo[2]) * s - size[2] / 2)
    if not keep_materials:
        for face in bm.faces:
            face.material_index = 0
    mesh = bpy.data.meshes.new('glb_fit')
    bm.to_mesh(mesh)
    bm.free()
    if keep_materials and preserved_mats:
        for m in preserved_mats:
            mesh.materials.append(m)
    elif mat is not None:
        mesh.materials.append(mat)
    return mesh


def weighted_normals(obj, keep_sharp=True):
    """Enable smooth shading + WeightedNormal modifier for clean curved/beveled speculars."""
    if getattr(obj, 'type', None) != 'MESH' or not obj.data:
        return obj
    for p in obj.data.polygons:
        p.use_smooth = True
    compat.set_if(obj.data, use_auto_smooth=True)
    try:
        mod = obj.modifiers.new('WeightedNormal', 'WEIGHTED_NORMAL')
        mod.keep_sharp = bool(keep_sharp)
    except Exception:
        pass
    return obj


def displace_surface(obj, strength=0.04, scale=1.5, detail=4):
    """Apply procedural vertex displacement (rough concrete, gravel, soil, rock)."""
    if getattr(obj, 'type', None) != 'MESH':
        return obj
    tex = bpy.data.textures.new(f'{obj.name}_DispTex', 'CLOUDS')
    tex.noise_scale = float(scale)
    tex.noise_depth = int(detail)
    mod = obj.modifiers.new('VE_Displace', 'DISPLACE')
    mod.texture = tex
    mod.texture_coords = 'OBJECT'
    mod.strength = float(strength)
    return obj


def area_light(name, at, rot=(0.0, 0.0, 0.0), size=(3.0, 3.0), energy=150.0,
               color='#fff5e6', shape='RECTANGLE', parent=None):
    """Soft architectural Area Light (skylight, bounce fill, or interior practical)."""
    data = bpy.data.lights.new(name, 'AREA')
    data.shape = shape
    data.size = float(size[0])
    if shape == 'RECTANGLE' and len(size) > 1:
        data.size_y = float(size[1])
    data.energy = float(energy)
    data.color = srgb(color)[:3] if isinstance(color, str) else tuple(color[:3])
    obj = bpy.data.objects.new(name, data)
    obj.location = at
    obj.rotation_euler = [math.radians(v) for v in rot]
    return link_object(obj, parent=parent)


def instanced_scatter(name, mesh, positions, parent=None,
                      scale_range=(0.88, 1.14), rot_z_range=(0.0, 360.0),
                      tint_jitter=0.08, seed=17):
    """GPU-instanced scatter sharing one mesh data-block with seeded scale/rotation/tint jitter."""
    rng = random.Random(int(seed))
    root = empty(name, (0.0, 0.0, 0.0), parent=parent)
    out = []
    for idx, pos in enumerate(positions):
        s = rng.uniform(float(scale_range[0]), float(scale_range[1]))
        rz = math.radians(rng.uniform(float(rot_z_range[0]), float(rot_z_range[1])))
        obj = bpy.data.objects.new(f'{name}_{idx:03d}', mesh)
        obj.location = pos
        obj.rotation_euler = (0.0, 0.0, rz)
        obj.scale = (s, s, s)
        if tint_jitter > 0.0:
            jt = lambda: max(0.0, min(1.0, 1.0 + rng.uniform(-tint_jitter, tint_jitter)))
            obj.color = (jt(), jt(), jt(), 1.0)
        out.append(link_object(obj, parent=root))
    return out


def sdf_terrain(name, center=(0.0, 0.0, 0.0), size=(30.0, 30.0, 6.0),
                resolution=36, erosion=0.45, strata=0.25, mat=None,
                parent=None, seed=29):
    """Implicit height/SDF eroded rock/cliff/excavation mesh with terraced strata."""
    res = max(8, int(resolution))
    sx, sy, sz = float(size[0]), float(size[1]), float(size[2])
    cx, cy, cz = float(center[0]), float(center[1]), float(center[2])

    def _h(u, v):
        # Multi-octave ridged + terraced procedural field
        p1 = math.sin(u * 4.3 + seed) * math.cos(v * 3.9 - seed * 0.7)
        p2 = math.sin((u * 9.1 + v * 7.3) + seed * 1.3) * 0.5
        p3 = math.cos((u * 17.7 - v * 15.1) + seed * 2.1) * 0.25
        raw = 0.5 + 0.35 * p1 + 0.22 * p2 + 0.12 * p3
        ridge = 1.0 - abs(2.0 * raw - 1.0)
        h_val = (1.0 - erosion) * raw + erosion * (ridge * ridge)
        if strata > 0.0:
            steps = 5.0
            terr = math.floor(h_val * steps) / steps + ((h_val * steps) % 1.0) ** 2.2 / steps
            h_val = (1.0 - strata) * h_val + strata * terr
        return h_val * sz

    verts, faces = [], []
    for iy in range(res + 1):
        v = iy / float(res)
        y = cy + (v - 0.5) * sy
        for ix in range(res + 1):
            u = ix / float(res)
            x = cx + (u - 0.5) * sx
            verts.append((x, y, cz + _h(u, v)))
    stride = res + 1
    for iy in range(res):
        for ix in range(res):
            a = iy * stride + ix
            faces.append((a, a + 1, a + stride + 1, a + stride))

    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    if mat is not None:
        mesh.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh)
    weighted_normals(obj)
    return link_object(obj, parent=parent)


def world_dressing(name, props, parent=None, mat_dark=None, mat_accent=None, mat_wood=None):
    """Build believable human-scale architectural storytelling props under one group.
    `props` is a list of dicts: {'kind': 'human_figure'|'street_lamp'|'bench'|'planter'|
    'barrier'|'brick_pallet'|'scaffolding', 'at': (x, y, z), 'rot_z': deg, 'scale': 1.0}."""
    root = empty(name, (0.0, 0.0, 0.0), parent=parent)
    m_dark = mat_dark or material(f'{name}_DarkSteel', '#34383d', rough=0.42, metal=0.75)
    m_acc = mat_accent or material(f'{name}_Accent', '#d97b29', rough=0.45, metal=0.1, clearcoat=0.3)
    m_wood = mat_wood or material(f'{name}_Wood', '#b98c5f', rough=0.68, noise=0.12)
    m_fol = material(f'{name}_Foliage', '#4b6b45', rough=0.72, subsurface=0.22, noise=0.14)
    m_lamp = material(f'{name}_LampGlow', '#fff1d6', rough=0.2, emit=3.2)
    created = []
    for idx, spec in enumerate(props or []):
        kind = spec.get('kind', 'human_figure')
        at = tuple(spec.get('at', (0.0, 0.0, 0.0)))
        sc = float(spec.get('scale', 1.0))
        rz = math.radians(float(spec.get('rot_z', 0.0)))
        holder = empty(f'{name}_{kind}_{idx:02d}', at, parent=root)
        holder.rotation_euler = (0.0, 0.0, rz)
        holder.scale = (sc, sc, sc)
        if kind == 'human_figure':
            box('legs', (0, 0, 0.45), (0.34, 0.18, 0.90), m_dark, parent=holder, bevel=0.03)
            box('torso', (0, 0, 1.18), (0.42, 0.22, 0.56), m_dark, parent=holder, bevel=0.04)
            cylinder('head', (0, 0, 1.50), (0, 0, 1.74), 0.11, m_dark, parent=holder, sides=14)
        elif kind == 'street_lamp':
            cylinder('pole', (0, 0, 0.0), (0, 0, 4.4), 0.07, m_dark, parent=holder, sides=12, radius_end=0.045)
            box('arm', (0.45, 0, 4.35), (0.95, 0.08, 0.08), m_dark, parent=holder, bevel=0.01)
            box('luminaire', (0.85, 0, 4.28), (0.38, 0.18, 0.08), m_lamp, parent=holder, bevel=0.015)
        elif kind == 'bench':
            box('seat', (0, 0, 0.45), (1.8, 0.48, 0.07), m_wood, parent=holder, bevel=0.01)
            box('leg_l', (-0.75, 0, 0.22), (0.08, 0.44, 0.44), m_dark, parent=holder, bevel=0.008)
            box('leg_r', (0.75, 0, 0.22), (0.08, 0.44, 0.44), m_dark, parent=holder, bevel=0.008)
        elif kind == 'planter':
            box('pot', (0, 0, 0.35), (1.4, 0.65, 0.70), m_dark, parent=holder, bevel=0.02)
            box('bush', (0, 0, 0.88), (1.25, 0.55, 0.52), m_fol, parent=holder, bevel=0.14)
        elif kind == 'barrier':
            box('rail', (0, 0, 0.85), (2.0, 0.08, 0.26), m_acc, parent=holder, bevel=0.01)
            box('post_l', (-0.85, 0, 0.5), (0.08, 0.08, 1.0), m_dark, parent=holder, bevel=0.008)
            box('post_r', (0.85, 0, 0.5), (0.08, 0.08, 1.0), m_dark, parent=holder, bevel=0.008)
        elif kind == 'brick_pallet':
            box('pallet', (0, 0, 0.07), (1.2, 1.0, 0.14), m_wood, parent=holder, bevel=0.008)
            box('bricks', (0, 0, 0.56), (1.12, 0.92, 0.84), m_acc, parent=holder, bevel=0.02)
        elif kind == 'scaffolding':
            for sx_i in (-1.2, 1.2):
                for sy_i in (-0.55, 0.55):
                    cylinder(f'p_{sx_i}_{sy_i}', (sx_i, sy_i, 0), (sx_i, sy_i, 3.2), 0.03, m_dark, parent=holder, sides=10)
            box('deck_1', (0, 0, 1.6), (2.45, 1.05, 0.06), m_wood, parent=holder, bevel=0.008)
            box('deck_2', (0, 0, 3.15), (2.45, 1.05, 0.06), m_wood, parent=holder, bevel=0.008)
        created.append(holder)
    return created


def instance(name, mesh, at, parent=None, rot=(0, 0, 0), scale=(1, 1, 1)):
    obj = bpy.data.objects.new(name, mesh)
    obj.location, obj.rotation_euler, obj.scale = at, rot, scale
    return link_object(obj, parent)


def cracks(name, origin, plane, mat, seed=7, rays=13, reach=1.25, bounds=None):
    """Branching spider-web fracture drawn on a pane. plane(u, v) -> 3D point."""
    rng = random.Random(seed)
    u0, v0 = origin
    umin, umax, vmin, vmax = bounds

    def clip(u, v):
        return max(umin, min(umax, u)), max(vmin, min(vmax, v))

    out, rings = [], {0.14: [], 0.30: [], 0.52: []}
    for i in range(rays):
        ang = math.pi + (i + 0.5) / rays * math.pi + rng.uniform(-0.1, 0.1)
        length = reach * rng.uniform(0.55, 1.25) * (1 + 0.7 * max(0, -math.sin(ang)) ** 3)
        u, v, travelled, path = u0, v0, 0.0, [(u0, v0)]
        a = ang
        while travelled < length:
            step = rng.uniform(0.09, 0.17)
            a = ang + rng.uniform(-0.28, 0.28)
            u, v = clip(u + step * math.cos(a), v + step * math.sin(a))
            travelled += step
            path.append((u, v))
            for r in rings:
                if travelled - step < r <= travelled:
                    rings[r].append((u, v))
            if rng.random() < 0.17:
                b = a + rng.choice((-1, 1)) * rng.uniform(0.5, 0.9)
                branch = [(u, v), clip(u + 0.13 * math.cos(b), v + 0.13 * math.sin(b)),
                          clip(u + 0.27 * math.cos(b + 0.2), v + 0.27 * math.sin(b + 0.2))]
                out.append(tube(f'{name}_branch', [plane(*p) for p in branch], 0.0045, mat))
        out.append(tube(f'{name}_ray', [plane(*p) for p in path], 0.007, mat))
    for r, pts in rings.items():
        if len(pts) > 2:
            out.append(tube(f'{name}_web', [plane(*p) for p in pts], 0.0045, mat))
    return out


def ribbon_arc(name, centre, radius, a0, a1, width, thick, mat, parent=None, head_deg=13.0, steps=48):
    """Flat horizontal curved arrow. Returns [body, head]; the body carries a 'grow' build modifier."""
    cx, cy, z = centre

    def solid(label, rows):
        verts, faces = [], []
        for ang, r_in, r_out in rows:
            c, s = math.cos(math.radians(ang)), math.sin(math.radians(ang))
            for r, dz in ((r_in, 0), (r_out, 0), (r_out, thick), (r_in, thick)):
                verts.append((cx + r * c, cy + r * s, z + dz))
        for i in range(len(rows) - 1):
            a, b = i * 4, i * 4 + 4
            faces += [(a + k, a + (k + 1) % 4, b + (k + 1) % 4, b + k) for k in range(4)]
        n = len(verts)
        faces += [(0, 3, 2, 1), (n - 4, n - 3, n - 2, n - 1)]
        mesh = bpy.data.meshes.new(label)
        mesh.from_pydata(verts, [], faces)
        mesh.materials.append(mat)
        return link_object(bpy.data.objects.new(label, mesh), parent)

    end = a1 - head_deg
    body = solid(name, [(a0 + (end - a0) * i / steps, radius - width / 2, radius + width / 2)
                        for i in range(steps + 1)])
    head = solid(name + '_head', [(end + head_deg * i / 6, radius - width * 1.15 * (1 - i / 6.02),
                                   radius + width * 1.15 * (1 - i / 6.02)) for i in range(7)])
    return [body, head]


def flat_arrow(name, start, end, width, thick, mat, parent=None, double_headed=False, face='auto'):
    """Extruded 2D architectural block arrow oriented cleanly in 3D (horizontal, vertical, or diagonal)."""
    a, b = Vector(start), Vector(end)
    d = b - a
    length = max(0.1, d.length)
    u = d.normalized() if d.length > 1e-6 else Vector((1.0, 0.0, 0.0))
    if face == 'front':
        ref = Vector((0.0, -1.0, 0.0))
    elif face == 'up':
        ref = Vector((0.0, 0.0, 1.0))
    else:
        ref = Vector((0.0, 0.0, 1.0)) if abs(u.z) < 0.7 else Vector((0.0, -1.0, 0.0))
    side = ref.cross(u)
    if side.length < 1e-6:
        side = Vector((1.0, 0.0, 0.0)).cross(u)
    side.normalize()
    normal = u.cross(side).normalized()
    w, hw = width * 0.5, width * 1.15
    if double_headed:
        head = min(length * 0.34, width * 1.8)
        n0, n1 = head, max(head + 0.01, length - head)
        outline = [(0.0, 0.0), (n0, -hw), (n0, -w), (n1, -w), (n1, -hw),
                   (length, 0.0), (n1, hw), (n1, w), (n0, w), (n0, hw)]
    else:
        head = min(length * 0.42, width * 2.0)
        n = max(0.02, length - head)
        outline = [(0.0, -w), (n, -w), (n, -hw), (length, 0.0), (n, hw), (n, w), (0.0, w)]
    k = len(outline)
    hz = thick * 0.5
    verts = [(x, y, -hz) for x, y in outline] + [(x, y, hz) for x, y in outline]
    faces = [tuple(range(k - 1, -1, -1)), tuple(range(k, 2 * k))]
    faces += [(i, (i + 1) % k, (i + 1) % k + k, i + k) for i in range(k)]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh)
    obj.location = a
    obj.rotation_euler = Matrix((u, side, normal)).transposed().to_euler()
    return link_object(obj, parent)



# ------------------------------------------------------------------ camera
def camera(name='VE_Camera', lens=80.0):
    """A vertical-fit camera; its motion is baked by adapter.py from the compiled film."""
    data = bpy.data.cameras.new(name)
    data.lens = lens
    data.sensor_fit = 'VERTICAL'
    data.sensor_height = 36
    data.clip_end = 2000
    obj = bpy.data.objects.new(name, data)
    link_object(obj)
    bpy.context.scene.camera = obj
    return obj

# ------------------------------------------------------------------ studio
def floor_material(backdrop):
    """Lit floor near the subject, the backdrop colour far from it, so there is no horizon line.

    'cyc_centre' is an Empty placed on the shot target and scaled by its radius: object coordinates
    are therefore measured in target radii (0 at 1.5 radii, 1 at 5 radii)."""
    centre = bpy.data.objects.get('cyc_centre') or empty('cyc_centre')
    centre.scale = (8.0, 8.0, 8.0)
    mat = bpy.data.materials.new('studio_floor')
    mat.diffuse_color = srgb('#dbd8d2')
    tree = compat.node_tree(mat)
    nodes, link = tree.nodes, tree.links.new
    bsdf = nodes['Principled BSDF']
    bsdf.inputs['Base Color'].default_value = srgb('#dbd8d2')
    bsdf.inputs['Roughness'].default_value = 1.0
    coord = nodes.new('ShaderNodeTexCoord')
    coord.object = centre
    flat = nodes.new('ShaderNodeVectorMath')
    flat.operation = 'MULTIPLY'
    flat.inputs[1].default_value = (1, 1, 0)
    link(coord.outputs['Object'], flat.inputs[0])
    length = nodes.new('ShaderNodeVectorMath')
    length.operation = 'LENGTH'
    link(flat.outputs[0], length.inputs[0])
    fade = nodes.new('ShaderNodeMapRange')
    fade.interpolation_type = 'SMOOTHSTEP'
    fade.inputs['From Min'].default_value = 1.5
    fade.inputs['From Max'].default_value = 5.0
    link(length.outputs['Value'], fade.inputs['Value'])
    glow = nodes.new('ShaderNodeEmission')
    glow.inputs['Color'].default_value = srgb(backdrop)
    mix = nodes.new('ShaderNodeMixShader')
    link(fade.outputs['Result'], mix.inputs['Fac'])
    link(bsdf.outputs[0], mix.inputs[1])
    link(glow.outputs[0], mix.inputs[2])
    link(mix.outputs[0], nodes['Material Output'].inputs['Surface'])
    return mat

def _load_mood_preset(mood):
    if not mood or mood == 'studio':
        return {}
    import json
    from pathlib import Path
    cfg = Path(__file__).resolve().parent.parent / 'film' / 'studio_lighting.json'
    if not cfg.is_file():
        return {}
    return (json.loads(cfg.read_text(encoding='utf-8')).get('mood_presets') or {}).get(mood, {})


def studio(backdrop='#f3f0e9', floor_z=-0.46, look=None):
    look = look or {}
    mood = look.get('mood', 'studio')
    preset = _load_mood_preset(mood)
    backdrop = (look.get('backdrop') or {}).get('bottom', preset.get('background', backdrop))
    scene = bpy.context.scene
    world = bpy.data.worlds.new('studio')
    scene.world = world
    world.color = srgb(backdrop)[:3]                  # what Workbench shows behind the model
    tree = compat.node_tree(world)
    nodes, link = tree.nodes, tree.links.new
    out = nodes['World Output']
    ambient = nodes['Background']
    hemi = preset.get('hemisphere') or {}
    ambient.inputs['Color'].default_value = srgb(hemi.get('sky', '#dfe4ea'))
    ambient.inputs['Strength'].default_value = float(hemi.get('intensity', 0.46)) if preset else 0.46
    seen = nodes.new('ShaderNodeBackground')
    seen.inputs['Color'].default_value = srgb(backdrop)
    path = nodes.new('ShaderNodeLightPath')
    mix = nodes.new('ShaderNodeMixShader')
    link(path.outputs['Is Camera Ray'], mix.inputs['Fac'])
    link(ambient.outputs[0], mix.inputs[1])
    link(seen.outputs[0], mix.inputs[2])
    link(mix.outputs[0], out.inputs['Surface'])

    def sun(name, energy, color, rot, angle):
        data = bpy.data.lights.new(name, 'SUN')
        data.energy, data.color, data.angle = energy, color, math.radians(angle)
        obj = bpy.data.objects.new(name, data)
        obj.rotation_euler = [math.radians(v) for v in rot]
        return link_object(obj)

    # style.light uses the camera convention (az 0 = from the front, negative = from the left)
    light = look.get('light')
    pk = preset.get('key') or {}
    if light:
        key_rot = (90 - light.get('elevation', 45), 0, light.get('azimuth', 42))
    elif 'elevation' in pk or 'azimuth' in pk:
        key_rot = (90 - pk.get('elevation', 45), 0, pk.get('azimuth', 42))
    else:
        key_rot = (48, 0, -18)
    key_col = srgb(pk['color'])[:3] if 'color' in pk else (1.0, 0.93, 0.84)
    key_energy = float(pk['intensity']) * 1.45 if 'intensity' in pk else 2.7
    pf = preset.get('fill') or {}
    fill_col = srgb(pf['color'])[:3] if 'color' in pf else (0.82, 0.89, 1.0)
    fill_energy = float(pf['intensity']) * 1.25 if 'intensity' in pf else 0.55
    sun('key_warm', key_energy, key_col, key_rot, 9)
    sun('fill_cool', fill_energy, fill_col, (62, 0, 76), 30)
    sun('rim', 0.45 if mood in ('twilight', 'night') else 0.7, (1.0, 0.97, 0.93), (55, 0, 168), 12)
    plane = box('studio_floor', (0, 0, floor_z - 0.01), (900, 900, 0.02), floor_material(backdrop), bevel=0)
    grade = look.get('grade', 'filmic' if mood != 'studio' else 'none')
    if grade == 'filmic':
        for vt in ('AgX', 'Filmic', 'Standard'):
            try:
                scene.view_settings.view_transform = vt
                break
            except (TypeError, ValueError, RuntimeError):
                continue
    else:
        scene.view_settings.view_transform = 'Standard'
    scene.view_settings.look = 'None'
    scene.view_settings.exposure = -0.04
    return plane


# ------------------------------------------------------------------ render / export
class GpuError(RuntimeError):
    pass


def pick_device(scene, cpu_ok=False):
    """OPTIX -> CUDA -> HIP -> ONEAPI -> METAL. CPU only when the user asked for it."""
    try:
        prefs = bpy.context.preferences.addons['cycles'].preferences
        for kind in ('OPTIX', 'CUDA', 'HIP', 'ONEAPI', 'METAL'):
            try:
                prefs.compute_device_type = kind
                devices = list(prefs.get_devices_for_type(kind))
            except (TypeError, ValueError, RuntimeError):
                continue
            if not devices:
                continue
            for dev in prefs.devices:
                dev.use = dev.type == kind
            scene.cycles.device = 'GPU'
            return kind
    except (KeyError, AttributeError, RuntimeError) as exc:
        print(f'[VE] GPU probe failed: {exc}')
    if not cpu_ok:
        raise GpuError('Cycles found no usable GPU')
    scene.cycles.device = 'CPU'
    return 'CPU'


def set_denoiser(scene, device):
    order = (['OPTIX'] if device == 'OPTIX' else []) + ['OPENIMAGEDENOISE']
    for name in order:
        try:
            scene.cycles.denoiser = name
            scene.cycles.use_denoising = True
            return name
        except (TypeError, ValueError, RuntimeError):
            continue
    scene.cycles.use_denoising = False
    return 'none'


MODES = {
    'draft': {'engine': 'WORKBENCH', 'w': 360, 'h': 640, 'out': (540, 960), 'step': 2, 'samples': 0},
    'turbo': {'engine': 'EEVEE', 'w': 720, 'h': 1280, 'out': (720, 1280), 'step': 1, 'samples': 24, 'raytracing': True, 'fill_shadows': True},
    'eevee_hd': {'engine': 'EEVEE', 'w': 1080, 'h': 1920, 'out': (1080, 1920), 'step': 1, 'samples': 48,
                 'raytracing': True, 'fill_shadows': True, 'transparent_shadows': True},
    'fast': {'engine': 'CYCLES', 'w': 720, 'h': 1280, 'out': (720, 1280), 'step': 1, 'samples': 24},
    'final': {'engine': 'CYCLES', 'w': 1080, 'h': 1920, 'out': (1080, 1920), 'step': 1, 'samples': 64},
    'smoke': {'engine': 'WORKBENCH', 'w': 180, 'h': 320, 'out': (180, 320), 'step': 2, 'samples': 0},  # tests only
}

# the EEVEE switches that --stage bench turns on one at a time
TURBO = {'raytracing': False, 'fill_shadows': False, 'transparent_shadows': False}


def eevee_settings(scene, samples, raytracing=False, fill_shadows=False, transparent_shadows=False):
    scene.eevee.taa_render_samples = samples
    compat.set_if(scene.eevee, use_raytracing=raytracing, use_fast_gi=True, use_gtao=True,
                  gtao_distance=1.2, gtao_factor=1.1,
                  shadow_ray_count=1, shadow_step_count=4, use_shadows=True, use_soft_shadows=True,
                  shadow_cube_size='2048', shadow_cascade_size='2048',
                  use_volumetric_shadows=True, volumetric_tile_size='4', volumetric_samples=48)
    for obj in scene.objects:
        if obj.type == 'LIGHT' and obj.name.startswith(('fill_cool', 'rim')):
            obj.data.use_shadow = fill_shadows
    for mat in bpy.data.materials:
        if 've_alpha' not in mat:
            continue
        glass = mat['ve_alpha'] < 1
        compat.set_if(mat, use_transparent_shadow=transparent_shadows)
        if glass:                                                   # dithered glass crawls at low sample counts
            compat.set_if(mat, surface_render_method='BLENDED')
        if glass and 'shadow_method' in mat.bl_rna.properties:      # legacy EEVEE (3.4 - 4.1)
            compat.set_if(mat, blend_method='HASHED', shadow_method='NONE')


def _scaled_size(mode, target_size):
    cfg = MODES[mode]
    if not target_size or len(target_size) != 2:
        return cfg['w'], cfg['h']
    tw, th = int(target_size[0]), int(target_size[1])
    if mode in ('final', 'eevee_hd'):
        return tw, th
    short_target = {'draft': 360, 'smoke': 180, 'turbo': 720, 'fast': 720}.get(mode, min(tw, th))
    scale = min(1.0, short_target / max(1, min(tw, th)))
    w = max(2, int(round(tw * scale / 2.0)) * 2)
    h = max(2, int(round(th * scale / 2.0)) * 2)
    return w, h


def configure(scene, mode, cpu_ok=False, target_size=None):
    cfg = MODES[mode]
    r = scene.render
    rw, rh = _scaled_size(mode, target_size)
    r.resolution_x, r.resolution_y, r.resolution_percentage = rw, rh, 100
    compat.output_format(r, 'PNG')
    r.use_sequencer = False
    device = 'GPU-raster'
    compat.engine(scene, cfg['engine'])
    if cfg['engine'] == 'EEVEE':
        switches = {k: cfg.get(k, TURBO[k]) for k in TURBO}
        eevee_settings(scene, cfg['samples'], **switches)
    elif cfg['engine'] == 'WORKBENCH':
        shading = scene.display.shading
        shading.light, shading.color_type = 'STUDIO', 'MATERIAL'
        compat.set_if(shading, show_cavity=True, show_shadows=False, background_type='VIEWPORT',
                      background_color=srgb('#f3f0e9')[:3])
        compat.try_enum(scene.display, 'render_aa', 'FXAA')
    else:
        device = pick_device(scene, cpu_ok)
        scene.cycles.samples = cfg['samples']
        scene.cycles.use_adaptive_sampling = True
        scene.cycles.adaptive_threshold = 0.03
        scene.cycles.max_bounces = 6
        scene.cycles.transparent_max_bounces = 24
        r.use_persistent_data = True
        print(f'[VE] denoiser: {set_denoiser(scene, device)}')
    print(f"[VE] mode={mode} engine={r.engine} device={device} {rw}x{rh}", flush=True)
    return device


def export_fbx(path):
    """Static, fast FBX (animation stays in the .blend; baking thousands of frames would stall)."""
    bpy.ops.export_scene.fbx(filepath=str(path), object_types={'MESH', 'EMPTY', 'OTHER'}, use_mesh_modifiers=True,
                             bake_anim=False, use_visible=True, apply_scale_options='FBX_SCALE_ALL',
                             axis_forward='-Z', axis_up='Y')


def load_studio_lighting():
    """Load shared studio lighting parameters from sdk/mograph/film/studio_lighting.json."""
    import json
    cfg_path = Path(__file__).resolve().parents[1] / 'film' / 'studio_lighting.json'
    return json.loads(cfg_path.read_text(encoding='utf-8'))


EDITORIAL_ACCENTS = {
    'neutral': ('#d8dde4', 0.62, 0.0, 0.0),
    'gold': ('#f5b82e', 0.34, 0.18, 0.12),
    'cyan': ('#2fa4e7', 0.28, 0.08, 0.10),
    'red': ('#e53935', 0.36, 0.05, 0.14),
    'green': ('#2ecc71', 0.38, 0.05, 0.14),
}


def editorial_highlight_material(name, role='neutral', ao=0.25):
    """90% neutral architectural concrete + 10% saturated accent hierarchy (gold/cyan/red/green)."""
    col, rough, metal, emit = EDITORIAL_ACCENTS.get(role, EDITORIAL_ACCENTS['neutral'])
    return material(name, col, rough=rough, metal=metal, noise=0.06 if role == 'neutral' else 0.02, ao=ao, emit=emit)


def pbr_material_4map(name, tex_dir, stem, r_min=0.78, r_max=0.94, spec=0.10, metallic=0.0,
                      normal_strength=0.85, bump_strength=0.30, bump_dist=0.025,
                      tint=None, tint_fac=0.35, ao_fac=0.45, ao_dist=1.25, weather_fac=0.14):
    """Broadcast 4-Map PBR shader: Albedo + Clamped Matte Roughness + Normal + Height/Bump
    + Macro Weathering Noise + Physical AO Crevice Darkening + automatic img.pack()."""
    from pathlib import Path
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
    bsdf.inputs['Metallic'].default_value = metallic
    if 'Specular IOR Level' in bsdf.inputs:
        bsdf.inputs['Specular IOR Level'].default_value = spec
    elif 'Specular' in bsdf.inputs:
        bsdf.inputs['Specular'].default_value = spec
    nt.links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])

    tc = nt.nodes.new('ShaderNodeTexCoord')
    tdir = Path(tex_dir)

    def _load(suffix, colorspace):
        fp = tdir / f'{stem}_{suffix}.png'
        if not fp.is_file():
            return None
        img = bpy.data.images.load(str(fp), check_existing=True)
        try:
            img.colorspace_settings.name = colorspace
        except Exception:
            pass
        try:
            img.pack()
        except Exception:
            pass
        return img

    col_sock = None
    alb_img = _load('albedo', 'sRGB')
    if alb_img:
        tex_a = nt.nodes.new('ShaderNodeTexImage')
        tex_a.image = alb_img
        nt.links.new(tc.outputs['UV'], tex_a.inputs['Vector'])
        col_sock = tex_a.outputs['Color']
        if tint is not None and tint_fac > 0.0:
            mix = nt.nodes.new('ShaderNodeMixRGB')
            mix.blend_type = 'MULTIPLY'
            mix.inputs['Fac'].default_value = tint_fac
            mix.inputs['Color2'].default_value = tint
            nt.links.new(col_sock, mix.inputs['Color1'])
            col_sock = mix.outputs['Color']

        # Macro weathering noise (kills clean maquette/toy uniformity)
        if weather_fac > 0.0:
            noise = nt.nodes.new('ShaderNodeTexNoise')
            noise.inputs['Scale'].default_value = 0.24
            noise.inputs['Detail'].default_value = 7.0
            noise.inputs['Roughness'].default_value = 0.65
            nt.links.new(tc.outputs['Object'], noise.inputs['Vector'])
            ramp = nt.nodes.new('ShaderNodeValToRGB')
            ramp.color_ramp.elements[0].position = 0.28
            ramp.color_ramp.elements[0].color = (0.76, 0.74, 0.71, 1.0)
            ramp.color_ramp.elements[1].position = 0.76
            ramp.color_ramp.elements[1].color = (1.03, 1.02, 1.00, 1.0)
            nt.links.new(noise.outputs['Fac'], ramp.inputs['Fac'])
            wmix = nt.nodes.new('ShaderNodeMixRGB')
            wmix.blend_type = 'MULTIPLY'
            wmix.inputs['Fac'].default_value = weather_fac
            nt.links.new(col_sock, wmix.inputs['Color1'])
            nt.links.new(ramp.outputs['Color'], wmix.inputs['Color2'])
            col_sock = wmix.outputs['Color']

        # Physical Ambient Occlusion crevice darkening
        if ao_fac > 0.0:
            ao = nt.nodes.new('ShaderNodeAmbientOcclusion')
            ao.samples = 8
            ao.inputs['Distance'].default_value = ao_dist
            nt.links.new(col_sock, ao.inputs['Color'])
            aomix = nt.nodes.new('ShaderNodeMixRGB')
            aomix.blend_type = 'MULTIPLY'
            aomix.inputs['Fac'].default_value = ao_fac
            nt.links.new(col_sock, aomix.inputs['Color1'])
            nt.links.new(ao.outputs['AO'], aomix.inputs['Color2'])
            col_sock = aomix.outputs['Color']

        nt.links.new(col_sock, bsdf.inputs['Base Color'])

    # Clamped Roughness MapRange (prevents glossy plastic shine)
    r_img = _load('roughness', 'Non-Color')
    if r_img:
        tex_r = nt.nodes.new('ShaderNodeTexImage')
        tex_r.image = r_img
        nt.links.new(tc.outputs['UV'], tex_r.inputs['Vector'])
        mr = nt.nodes.new('ShaderNodeMapRange')
        mr.clamp = True
        mr.inputs['To Min'].default_value = r_min
        mr.inputs['To Max'].default_value = r_max
        nt.links.new(tex_r.outputs['Color'], mr.inputs['Value'])
        nt.links.new(mr.outputs['Result'], bsdf.inputs['Roughness'])
    else:
        bsdf.inputs['Roughness'].default_value = 0.5 * (r_min + r_max)

    # Normal + Height/Bump chain
    norm_sock = None
    n_img = _load('normal', 'Non-Color')
    if n_img:
        tex_n = nt.nodes.new('ShaderNodeTexImage')
        tex_n.image = n_img
        nt.links.new(tc.outputs['UV'], tex_n.inputs['Vector'])
        nm = nt.nodes.new('ShaderNodeNormalMap')
        nm.inputs['Strength'].default_value = normal_strength
        nt.links.new(tex_n.outputs['Color'], nm.inputs['Color'])
        norm_sock = nm.outputs['Normal']

    h_img = _load('height', 'Non-Color')
    if h_img and bump_strength > 0.0:
        tex_h = nt.nodes.new('ShaderNodeTexImage')
        tex_h.image = h_img
        nt.links.new(tc.outputs['UV'], tex_h.inputs['Vector'])
        bmp = nt.nodes.new('ShaderNodeBump')
        bmp.inputs['Strength'].default_value = bump_strength
        bmp.inputs['Distance'].default_value = bump_dist
        nt.links.new(tex_h.outputs['Color'], bmp.inputs['Height'])
        if norm_sock is not None:
            nt.links.new(norm_sock, bmp.inputs['Normal'])
        norm_sock = bmp.outputs['Normal']

    if norm_sock is not None:
        nt.links.new(norm_sock, bsdf.inputs['Normal'])
    return mat
