"""Small bpy helpers shared by headless VE scenes (Blender 4.2-4.5). World is Z-up, metres."""
import math, os, random
import bpy
from mathutils import Matrix, Vector

FPS = 24
LENS, SENSOR = 80.0, 36.0
SAFE_X, SAFE_BOTTOM, SAFE_TOP = 0.93, 0.215, 0.835   # fraction of frame kept clear of titles/subtitles
_materials = {}


def frame(t):
    return int(round(t * FPS)) + 1


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    _materials.clear()
    bpy.context.scene.render.fps = FPS


def srgb(hex_color):
    def lin(v):
        v /= 255.0
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    h = hex_color.lstrip("#")
    return tuple(lin(int(h[i:i + 2], 16)) for i in (0, 2, 4)) + (1.0,)


def material(name, color, rough=0.6, metal=0.0, noise=0.0, noise_scale=6.0, alpha=1.0, emit=0.0):
    """PBR material. Per-object custom properties drive it: ghost (x-ray) and blink (red highlight)."""
    if name in _materials:
        return _materials[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    base = srgb(color)
    m.diffuse_color = base[:3] + (alpha,)          # FBX / viewport fallback
    m.roughness, m.metallic = rough, metal

    def node(kind, **props):
        n = nt.nodes.new(kind)
        for k, v in props.items():
            setattr(n, k, v)
        return n

    def math_node(op, a, b):
        n = node("ShaderNodeMath", operation=op)
        for i, v in enumerate((a, b)):
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                nt.links.new(v, n.inputs[i])
        return n.outputs[0]

    ghost = node("ShaderNodeAttribute", attribute_type="OBJECT", attribute_name="ghost").outputs["Fac"]
    blink = node("ShaderNodeAttribute", attribute_type="OBJECT", attribute_name="blink").outputs["Fac"]
    mix = node("ShaderNodeMix", data_type="RGBA")
    nt.links.new(blink, mix.inputs[0])
    mix.inputs[6].default_value = base
    mix.inputs[7].default_value = srgb("#e3150a")
    if noise:
        tex = node("ShaderNodeTexNoise")
        tex.inputs["Scale"].default_value = noise_scale
        tex.inputs["Detail"].default_value = 6.0
        nt.links.new(node("ShaderNodeNewGeometry").outputs["Position"], tex.inputs["Vector"])
        ramp = node("ShaderNodeMapRange")
        ramp.inputs[1].default_value, ramp.inputs[2].default_value = 0.3, 0.7
        ramp.inputs[3].default_value, ramp.inputs[4].default_value = 1 - noise, 1 + noise
        nt.links.new(tex.outputs["Fac"], ramp.inputs[0])
        mul = node("ShaderNodeVectorMath", operation="SCALE")
        mul.inputs[0].default_value = base[:3]
        nt.links.new(ramp.outputs[0], mul.inputs["Scale"])
        nt.links.new(mul.outputs[0], mix.inputs[6])
    nt.links.new(mix.outputs[2], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    nt.links.new(math_node("MULTIPLY", math_node("SUBTRACT", 1.0, math_node("MULTIPLY", ghost, 0.9)), alpha),
                 bsdf.inputs["Alpha"])
    bsdf.inputs["Emission Color"].default_value = srgb(color if emit else "#d81005")
    nt.links.new(math_node("ADD", emit, math_node("MULTIPLY", blink, 0.4)), bsdf.inputs["Emission Strength"])
    _materials[name] = m
    return m


def link_object(name, data, mat=None):
    ob = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(ob)
    if mat is not None and data is not None:
        data.materials.append(mat)
    ob["ghost"] = 0.0
    ob["blink"] = 0.0
    return ob


def empty(name, at=(0, 0, 0)):
    ob = link_object(name, None)
    ob.location = at
    return ob


def mesh(name, verts, faces, mat, at=(0, 0, 0)):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], faces)
    me.update()
    ob = link_object(name, me, mat)
    ob.location = at
    return ob


def box(name, size, at, mat, bevel=0.012):
    sx, sy, sz = (v / 2 for v in size)
    v = [(x, y, z) for x in (-sx, sx) for y in (-sy, sy) for z in (-sz, sz)]
    f = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    ob = mesh(name, v, f, mat, at)
    if bevel and min(size) > bevel * 4:
        mod = ob.modifiers.new("bevel", "BEVEL")
        mod.width, mod.segments, mod.limit_method = bevel, 2, "ANGLE"
    return ob


def grid_slab(name, x0, x1, y0, y1, z0, z1, mat, sag=None, nx=16, ny=16):
    """Solid plate with a tessellated top/bottom so it can bend; sag(x, y) -> dz builds a shape key."""
    verts = [(x0 + (x1 - x0) * i / nx, y0 + (y1 - y0) * j / ny, z)
             for z in (z0, z1) for j in range(ny + 1) for i in range(nx + 1)]
    n = (nx + 1) * (ny + 1)
    at = lambda i, j, top: top * n + j * (nx + 1) + i
    faces = []
    for j in range(ny):
        for i in range(nx):
            faces.append((at(i, j, 1), at(i + 1, j, 1), at(i + 1, j + 1, 1), at(i, j + 1, 1)))
            faces.append((at(i, j, 0), at(i, j + 1, 0), at(i + 1, j + 1, 0), at(i + 1, j, 0)))
    for i in range(nx):
        faces.append((at(i, 0, 0), at(i + 1, 0, 0), at(i + 1, 0, 1), at(i, 0, 1)))
        faces.append((at(i + 1, ny, 0), at(i, ny, 0), at(i, ny, 1), at(i + 1, ny, 1)))
    for j in range(ny):
        faces.append((at(0, j + 1, 0), at(0, j, 0), at(0, j, 1), at(0, j + 1, 1)))
        faces.append((at(nx, j, 0), at(nx, j + 1, 0), at(nx, j + 1, 1), at(nx, j, 1)))
    ob = mesh(name, verts, faces, mat)
    if sag:
        ob.shape_key_add(name="Basis")
        key = ob.shape_key_add(name="sag")
        for i, v in enumerate(verts):
            key.data[i].co.z = v[2] + sag(v[0], v[1])
    return ob


def tube(name, points, radius, mat, cyclic=False, caps=True):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth, cu.bevel_resolution, cu.use_fill_caps = radius, 3, caps
    sp = cu.splines.new("POLY")
    sp.points.add(len(points) - 1)
    for p, co in zip(sp.points, points):
        p.co = (co[0], co[1], co[2], 1)
    sp.use_cyclic_u = cyclic
    return link_object(name, cu, mat)


def cylinder(name, a, b, radius, mat):
    return tube(name, [a, b], radius, mat)


def arrow(name, points, radius, mat):
    """Floating tube arrow with a cone head; returns [shaft, head]."""
    pts = [Vector(p) for p in points]
    d = (pts[-1] - pts[-2]).normalized()
    length, r = radius * 6.0, radius * 2.7
    tip = pts[-1]
    shaft = tube(name, pts[:-1] + [tip - d * length * 0.8], radius, mat)
    n = 20
    ring = [(r * math.cos(2 * math.pi * i / n), r * math.sin(2 * math.pi * i / n), 0) for i in range(n)]
    faces = [(i, (i + 1) % n, n) for i in range(n)] + [tuple(range(n - 1, -1, -1))]
    head = mesh(name + "_head", ring + [(0, 0, length)], faces, mat, tip - d * length)
    head.rotation_mode = "QUATERNION"
    head.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(d)
    return [shaft, head]


def rounded_rect(cx, cz, w, h, r, plane, offset, steps=4):
    """Closed stirrup outline in the plane normal to 'x' or 'y' at coordinate offset."""
    out = []
    for qx, qz, start in ((1, 1, 0), (-1, 1, 90), (-1, -1, 180), (1, -1, 270)):
        for i in range(steps + 1):
            a = math.radians(start + 90 * i / steps)
            u = cx + qx * (w / 2 - r) + r * math.cos(a)
            v = cz + qz * (h / 2 - r) + r * math.sin(a)
            out.append((offset, u, v) if plane == "x" else (u, offset, v))
    return out


def import_part(path, mat):
    """Import a Sculta GLB and return a hidden template object (transform baked into the mesh)."""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(path))
    new = [o for o in bpy.data.objects if o not in before]
    meshes = [o for o in new if o.type == "MESH"]
    bpy.context.view_layer.update()
    data = meshes[0].data.copy()
    data.transform(meshes[0].matrix_world)
    for o in new:
        bpy.data.objects.remove(o, do_unlink=True)
    data.materials.clear()
    data.materials.append(mat)
    return data


def instance(name, data, at, rot_z=0.0, scale=(1, 1, 1)):
    ob = link_object(name, data)
    ob.location, ob.rotation_euler.z, ob.scale = at, rot_z, scale
    return ob


def cracks(name, origin, width, height, mat, seed=7):
    """Branching cracks on an XZ pane face, clipped to the pane."""
    rng = random.Random(seed)
    ox, oy, oz = origin
    out = []

    def clip(x, z):
        return (max(-width / 2, min(width / 2, x)), max(-height / 2, min(height / 2, z)))

    def walk(x, z, angle, length, depth):
        pts = [(x, z)]
        for _ in range(length):
            angle += rng.uniform(-0.35, 0.35)
            x, z = clip(x + math.cos(angle) * 0.13, z + math.sin(angle) * 0.13)
            pts.append((x, z))
            if depth and rng.random() < 0.35:
                walk(x, z, angle + rng.choice((-1, 1)) * rng.uniform(0.6, 1.1), length // 2 + 1, depth - 1)
        out.append(tube(f"{name}_{len(out)}", [(ox + px, oy, oz + pz) for px, pz in pts],
                        0.004 + 0.003 * depth, mat))

    for i in range(9):
        walk(0.0, 0.0, 2 * math.pi * i / 9 + rng.uniform(-0.2, 0.2), rng.randint(5, 9), 2)
    return out


# ---- animation -------------------------------------------------------------

def _linear(ob_or_data, constant_paths=("hide_render", "hide_viewport", '["ghost"]')):
    ad = ob_or_data.animation_data
    if not ad or not ad.action:
        return
    curves = list(getattr(ad.action, "fcurves", []))
    for layer in getattr(ad.action, "layers", []):
        for strip in layer.strips:
            for bag in strip.channelbags:
                curves += list(bag.fcurves)
    for fc in curves:
        if fc.data_path in constant_paths:
            for k in fc.keyframe_points:
                k.interpolation = "CONSTANT"


def key(ob, path, value, t, index=-1):
    if path.startswith('["'):
        ob[path[2:-2]] = value
    elif index >= 0:
        getattr(ob, path)[index] = value
    else:
        setattr(ob, path, value)
    ob.keyframe_insert(data_path=path, frame=frame(t), index=index)
    _linear(ob)


def show(ob, visible, t):
    key(ob, "hide_render", not visible, t)
    key(ob, "hide_viewport", not visible, t)


def grow(objects, t0, t1):
    """Draw a curve progressively (arrow heads are scaled in at the end)."""
    for ob in objects:
        if ob.type == "CURVE":
            ob.data.bevel_factor_end = 0.0
            ob.data.keyframe_insert("bevel_factor_end", frame=frame(t0))
            ob.data.bevel_factor_end = 1.0
            ob.data.keyframe_insert("bevel_factor_end", frame=frame(t1))
        else:
            for t, s in ((t0, 0.001), (t1 - 0.2, 0.001), (t1, 1.0)):
                ob.scale = (s, s, s)
                ob.keyframe_insert("scale", frame=frame(t))


# ---- camera, lights, render -------------------------------------------------

def direction(az, el):
    a, e = math.radians(az), math.radians(el)
    return Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))


def fit(points, az, el):
    """Camera (location, rotation) that keeps every point inside the safe area of a 9:16 frame."""
    pts = [Vector(p) for p in points]
    center = sum(pts, Vector()) / len(pts)
    f = -direction(az, el)
    right = f.cross(Vector((0, 0, 1))).normalized()
    up = right.cross(f)
    ty = SENSOR / 2 / LENS
    tx = ty * 9 / 16
    top, bottom = 2 * SAFE_TOP - 1, 1 - 2 * SAFE_BOTTOM
    local = [((p - center).dot(right), (p - center).dot(up), (p - center).dot(f)) for p in pts]

    def solve(d):
        xl = max(x - SAFE_X * tx * (d + z) for x, _, z in local)
        xh = min(x + SAFE_X * tx * (d + z) for x, _, z in local)
        yl = max(y - top * ty * (d + z) for _, y, z in local)
        yh = min(y + bottom * ty * (d + z) for _, y, z in local)
        if xl <= xh and yl <= yh and all(d + z > 0.5 for *_, z in local):
            return (xl + xh) / 2, (yl + yh) / 2
        return None

    lo, hi = 0.0, 600.0
    for _ in range(50):
        mid = (lo + hi) / 2
        lo, hi = (lo, mid) if solve(mid) else (mid, hi)
    ox, oy = solve(hi)
    loc = center + right * ox + up * oy - f * hi
    rot = Matrix((right, up, -f)).transposed().to_euler()
    return loc, rot


def camera():
    cam = bpy.data.cameras.new("cam")
    cam.lens, cam.sensor_fit, cam.sensor_height = LENS, "VERTICAL", SENSOR
    cam.clip_end = 1000
    ob = link_object("Camera", cam)
    bpy.context.scene.camera = ob
    return ob


def shot(cam, points, t0, t1, az, el, push=1.03):
    """Hard cut at t0, then a slow orbit/push that always stays inside the fitted framing."""
    prev = None
    for i in range(5):
        u = i / 4
        t = t0 + (t1 - 1 / FPS - t0) * u
        a = az[0] + (az[1] - az[0]) * u
        e = el[0] + (el[1] - el[0]) * u
        loc, rot = fit(points, a, e)
        loc = loc + direction(a, e) * ((push - 1) * (1 - u) * 20)
        if prev:
            rot.make_compatible(prev)
        prev = rot
        cam.location, cam.rotation_euler = loc, rot
        cam.keyframe_insert("location", frame=frame(t))
        cam.keyframe_insert("rotation_euler", frame=frame(t))


def studio(backdrop="#dfddd8", floor_z=-0.46):
    scene = bpy.context.scene
    world = bpy.data.worlds.new("studio")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    bg = nt.nodes["Background"]
    bg.inputs[0].default_value = srgb("#e8e6e2")
    bg.inputs[1].default_value = 0.46
    seen = nt.nodes.new("ShaderNodeBackground")
    seen.inputs[0].default_value = srgb(backdrop)
    path = nt.nodes.new("ShaderNodeLightPath")
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(path.outputs["Is Camera Ray"], mix.inputs[0])
    nt.links.new(bg.outputs[0], mix.inputs[1])
    nt.links.new(seen.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], nt.nodes["World Output"].inputs[0])
    floor = box("floor", (600, 600, 0.02), (0, 0, floor_z - 0.01), material("floor", "#d6d5d2", 0.9), bevel=0)
    for name, rot, power, angle, color in (("key", (48, 0, 32), 2.4, 12, "#fff8ef"),
                                           ("fill", (58, 0, -55), 0.8, 40, "#dce8ff"),
                                           ("rim", (40, 0, 165), 1.1, 20, "#ffffff")):
        light = bpy.data.lights.new(name, "SUN")
        light.energy, light.angle, light.color = power, math.radians(angle), srgb(color)[:3]
        ob = link_object(name, light)
        ob.rotation_euler = [math.radians(v) for v in rot]
    scene.view_settings.view_transform = "Standard"
    return floor


def pick_device():
    scene = bpy.context.scene
    if not os.environ.get("VE_FORCE_CPU"):
        try:
            prefs = bpy.context.preferences.addons["cycles"].preferences
        except KeyError:
            prefs = None
        for kind in ("OPTIX", "CUDA", "HIP", "ONEAPI", "METAL") if prefs else ():
            try:
                prefs.compute_device_type = kind
                prefs.get_devices()
                found = [d for d in prefs.devices if d.type == kind]
                if found:
                    for d in prefs.devices:
                        d.use = d.type == kind
                    scene.cycles.device = "GPU"
                    return kind
            except (TypeError, RuntimeError):
                continue
    scene.cycles.device = "CPU"
    return "CPU"


def set_denoiser():
    scene = bpy.context.scene
    for name in ("OPENIMAGEDENOISE", "OPTIX"):
        try:
            scene.cycles.denoiser = name
            scene.cycles.use_denoising = True
            return name
        except TypeError:
            continue
    scene.cycles.use_denoising = False
    return "none"


MODES = {"turbo": ("EEVEE", 720, 1280, 24), "fast": ("CYCLES", 720, 1280, 24),
         "final": ("CYCLES", 1080, 1920, 64), "preview": ("CYCLES", 432, 768, 16),
         "smoke": ("CYCLES", 216, 384, 2)}


def configure(scene, mode):
    engine, w, h, samples = MODES[mode]
    r = scene.render
    r.resolution_x, r.resolution_y, r.resolution_percentage = w, h, 100
    r.image_settings.file_format = "PNG"
    if engine == "EEVEE":
        r.engine = "BLENDER_EEVEE_NEXT"
        scene.eevee.taa_render_samples = samples
        scene.eevee.use_shadows = True
        return "EEVEE"
    r.engine = "CYCLES"
    device = pick_device()
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.transparent_max_bounces = 24
    r.use_persistent_data = True
    return f"CYCLES/{device}/denoise={set_denoiser()}"


def export_fbx(path):
    """Static mesh export of what is visible on the current frame (no animation bake, so it cannot hang)."""
    bpy.ops.export_scene.fbx(filepath=str(path), use_visible=True, bake_anim=False,
                             object_types={"MESH", "OTHER", "EMPTY", "CAMERA", "LIGHT"},
                             apply_unit_scale=True, path_mode="STRIP")
