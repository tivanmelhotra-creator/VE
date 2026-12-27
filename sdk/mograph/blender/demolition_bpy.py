"""Realistic Blender reinforced-concrete demolition module for VE.

Pipeline (100% native Blender — zero fake visibility swaps or sphere dust):
  1. True 3D Voronoi Cell Fracture via bmesh.ops.bisect_plane with dual materials
     (weathered exterior architectural concrete + raw crushed aggregate interior faces).
  2. Native Bullet Rigid Body physics with spatial Fixed Breakable Constraints
     (use_breaking=True): slabs move as coherent heavy sections and naturally shatter
     into smaller jagged Voronoi chunks when impact stress breaks their internal bonds.
  3. Three physically grounded structural failure modes (`force_mode`):
     - 'gravity' : vertical bottom-up pancake crushing under self-weight overload.
     - 'wind'    : height-graded lateral aerodynamic wind force fields overturning
                   the tower sideways until it slams into the ground and shatters.
     - 'impact'  : high-momentum lateral kinetic impact punching through a target
                   storey and triggering asymmetric tilting collapse & shattering.
  4. Full EEVEE (Blender 3.4 - 5.x via compat.py) + Cycles rendering support with
     unified 3D procedural volumetric concrete dust (`Principled Volume`).
"""
import argparse
import math
import os
import random
import subprocess
import sys
import time
from pathlib import Path

# Allow running both as `blender --background --python sdk/mograph/blender/demolition_bpy.py`
# and as `from sdk.mograph.blender import demolition_bpy`.
_THIS_DIR = Path(__file__).resolve().parent
if str(_THIS_DIR) not in sys.path:
    sys.path.insert(0, str(_THIS_DIR))
import compat, fx_bpy  # noqa: E402


def _make_concrete_material(name, base_rgb, roughness, bump_scale, bump_strength):
    import bpy
    mat = bpy.data.materials.new(name=name)
    nt = compat.node_tree(mat)
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = roughness
    if "Specular" in bsdf.inputs:
        bsdf.inputs["Specular"].default_value = 0.25
    elif "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.25

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    noise1 = nt.nodes.new("ShaderNodeTexNoise")
    noise1.inputs["Scale"].default_value = bump_scale
    noise1.inputs["Detail"].default_value = 10.0
    noise1.inputs["Roughness"].default_value = 0.72

    noise2 = nt.nodes.new("ShaderNodeTexNoise")
    noise2.inputs["Scale"].default_value = bump_scale * 0.22
    noise2.inputs["Detail"].default_value = 6.0

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.25
    ramp.color_ramp.elements[0].color = (base_rgb[0] * 0.72, base_rgb[1] * 0.72, base_rgb[2] * 0.72, 1.0)
    ramp.color_ramp.elements[1].position = 0.78
    ramp.color_ramp.elements[1].color = (min(1.0, base_rgb[0] * 1.12), min(1.0, base_rgb[1] * 1.12), min(1.0, base_rgb[2] * 1.12), 1.0)

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = bump_strength
    bump.inputs["Distance"].default_value = 0.03

    nt.links.new(tex_coord.outputs["Object"], noise1.inputs["Vector"])
    nt.links.new(tex_coord.outputs["Object"], noise2.inputs["Vector"])
    nt.links.new(noise2.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(noise1.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def _make_steel_material(name="VE_ImpactorSteel"):
    import bpy
    mat = bpy.data.materials.new(name=name)
    nt = compat.node_tree(mat)
    bsdf = nt.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (0.14, 0.16, 0.19, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.32
        if "Metallic" in bsdf.inputs:
            bsdf.inputs["Metallic"].default_value = 0.88
    return mat


def _make_dust_volume_material(name="VE_ConcreteDustVolume", base_density=2.6):
    """True 3D turbulent Principled Volume concrete-dust cloud (works in Cycles & EEVEE)."""
    import bpy
    mat = bpy.data.materials.new(name=name)
    nt = compat.node_tree(mat)
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    vol = nt.nodes.new("ShaderNodeVolumePrincipled")
    vol.inputs["Color"].default_value = (0.58, 0.55, 0.50, 1.0)
    vol.inputs["Anisotropy"].default_value = 0.25

    tex = nt.nodes.new("ShaderNodeTexCoord")
    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.inputs["Location"].default_value = (-1.0, -1.0, -1.0)
    mapping.inputs["Scale"].default_value = (2.0, 2.0, 2.0)

    vlen = nt.nodes.new("ShaderNodeVectorMath")
    vlen.operation = "LENGTH"

    rad_map = nt.nodes.new("ShaderNodeMapRange")
    rad_map.clamp = True
    rad_map.interpolation_type = "SMOOTHERSTEP"
    rad_map.inputs["From Min"].default_value = 0.20
    rad_map.inputs["From Max"].default_value = 0.92
    rad_map.inputs["To Min"].default_value = 1.0
    rad_map.inputs["To Max"].default_value = 0.0

    noise_map = nt.nodes.new("ShaderNodeMapping")
    noise_map.name = "DustScroll"
    noise_map.inputs["Scale"].default_value = (1.6, 1.6, 1.3)

    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 2.8
    noise.inputs["Detail"].default_value = 8.0
    noise.inputs["Roughness"].default_value = 0.68
    noise.inputs["Distortion"].default_value = 0.45

    noise_ramp = nt.nodes.new("ShaderNodeMapRange")
    noise_ramp.clamp = True
    noise_ramp.inputs["From Min"].default_value = 0.36
    noise_ramp.inputs["From Max"].default_value = 0.74
    noise_ramp.inputs["To Min"].default_value = 0.0
    noise_ramp.inputs["To Max"].default_value = 1.0

    mul1 = nt.nodes.new("ShaderNodeMath")
    mul1.operation = "MULTIPLY"

    mul2 = nt.nodes.new("ShaderNodeMath")
    mul2.name = "DustDensity"
    mul2.operation = "MULTIPLY"
    mul2.inputs[1].default_value = base_density

    nt.links.new(tex.outputs["Generated"], mapping.inputs["Vector"])
    nt.links.new(mapping.outputs["Vector"], vlen.inputs[0])
    nt.links.new(vlen.outputs["Value"], rad_map.inputs["Value"])

    nt.links.new(tex.outputs["Object"], noise_map.inputs["Vector"])
    nt.links.new(noise_map.outputs["Vector"], noise.inputs["Vector"])
    nt.links.new(noise.outputs["Fac"], noise_ramp.inputs["Value"])

    nt.links.new(rad_map.outputs["Result"], mul1.inputs[0])
    nt.links.new(noise_ramp.outputs["Result"], mul1.inputs[1])
    nt.links.new(mul1.outputs["Value"], mul2.inputs[0])
    nt.links.new(mul2.outputs["Value"], vol.inputs["Density"])
    nt.links.new(vol.outputs["Volume"], out.inputs["Volume"])
    return mat


def _configure_render_and_lighting(scene, engine_family, res, samples):
    """Configure Cycles or EEVEE (3.4 - 5.x) with matched architectural daylight & Filmic color."""
    import bpy

    engine_family = engine_family.upper()
    resolved_engine = compat.engine(scene, engine_family)
    scene.render.resolution_x = res[0]
    scene.render.resolution_y = res[1]
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = "Filmic"
    scene.view_settings.look = "Medium High Contrast"

    world = bpy.data.worlds.new("VE_Daylight")
    scene.world = world
    wnt = compat.node_tree(world)
    wnt.nodes.clear()
    wout = wnt.nodes.new("ShaderNodeOutputWorld")
    bg = wnt.nodes.new("ShaderNodeBackground")

    if engine_family == "EEVEE":
        scene.view_settings.exposure = -0.15
        scene.eevee.taa_render_samples = max(16, samples)
        compat.set_if(
            scene.eevee,
            use_gtao=True,
            gtao_distance=1.4,
            gtao_factor=1.15,
            use_shadows=True,
            use_soft_shadows=True,
            shadow_cube_size="2048",
            shadow_cascade_size="2048",
            use_volumetric_shadows=True,
            volumetric_tile_size="4",
            volumetric_samples=64,
            volumetric_start=0.5,
            volumetric_end=140.0,
            use_raytracing=True,
            use_fast_gi=True,
        )
        # Soft sky-horizon gradient world (Nishita is Cycles-only in Blender 3.4 - 4.1)
        tex_coord = wnt.nodes.new("ShaderNodeTexCoord")
        sep = wnt.nodes.new("ShaderNodeSeparateXYZ")
        ramp = wnt.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].position = 0.0
        ramp.color_ramp.elements[0].color = (0.36, 0.35, 0.33, 1.0)
        e_mid = ramp.color_ramp.elements.new(0.08)
        e_mid.color = (0.58, 0.63, 0.70, 1.0)
        ramp.color_ramp.elements[-1].position = 0.45
        ramp.color_ramp.elements[-1].color = (0.32, 0.46, 0.68, 1.0)
        bg.inputs["Strength"].default_value = 0.75
        wnt.links.new(tex_coord.outputs["Generated"], sep.inputs["Vector"])
        wnt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
        wnt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
        wnt.links.new(bg.outputs["Background"], wout.inputs["Surface"])

        # Crisp architectural Sun Lamp matching Nishita elevation=34 deg, azimuth=52 deg
        sun_data = bpy.data.lights.new("VE_Sun", type="SUN")
        sun_data.energy = 3.8
        sun_data.color = (1.0, 0.96, 0.90)
        sun_data.angle = math.radians(1.2)
        compat.set_if(
            sun_data,
            use_shadow=True,
            use_contact_shadow=True,
            contact_shadow_distance=0.45,
            contact_shadow_thickness=0.18,
            shadow_cascade_max_distance=95.0,
            shadow_cascade_fade=0.15,
        )
        sun_ob = bpy.data.objects.new("VE_Sun", sun_data)
        sun_ob.rotation_euler = (math.radians(56.0), 0.0, math.radians(-128.0))
        scene.collection.objects.link(sun_ob)
    else:
        scene.view_settings.exposure = -0.35
        scene.cycles.device = "CPU"
        scene.cycles.samples = samples
        scene.cycles.use_denoising = False
        scene.cycles.use_adaptive_sampling = True
        scene.cycles.adaptive_threshold = 0.035
        scene.cycles.max_bounces = 4
        scene.cycles.diffuse_bounces = 2
        scene.cycles.glossy_bounces = 1
        scene.cycles.volume_bounces = 0
        scene.cycles.volume_step_rate = 4.5
        scene.cycles.volume_max_steps = 36

        bg.inputs["Strength"].default_value = 0.13
        sky = wnt.nodes.new("ShaderNodeTexSky")
        _sky_enums = [it.identifier for it in sky.bl_rna.properties["sky_type"].enum_items]
        sky.sky_type = next((k for k in ("MULTIPLE_SCATTERING", "NISHITA", "SINGLE_SCATTERING", "PREETHAM") if k in _sky_enums), _sky_enums[0])
        sky.sun_elevation = math.radians(34.0)
        sky.sun_rotation = math.radians(52.0)
        sky.air_density = 1.2
        sky.dust_density = 1.5
        wnt.links.new(sky.outputs["Color"], bg.inputs["Color"])
        wnt.links.new(bg.outputs["Background"], wout.inputs["Surface"])

    print(f"[VE-Blender] Engine={resolved_engine} ({engine_family}) {res[0]}x{res[1]} samples={samples}")
    return resolved_engine


def _voronoi_fracture_box(name_prefix, center, size, n_cells, rng, ext_mat, int_mat, collection, z_split=False):
    """Cut an axis-aligned box into `n_cells` exact watertight 3D Voronoi convex cells.

    Exterior faces keep `material_index = 0` (`ext_mat`); newly bisected interior fracture
    planes receive `material_index = 1` (`int_mat`). Returns list of `(bpy.types.Object, volume)`.
    """
    import bpy
    import bmesh
    from mathutils import Vector

    cx, cy, cz = center
    sx, sy, sz = size
    hx, hy, hz = sx * 0.5, sy * 0.5, sz * 0.5

    seeds = []
    for _ in range(n_cells):
        px = rng.uniform(-hx * 0.92, hx * 0.92)
        py = rng.uniform(-hy * 0.92, hy * 0.92)
        pz = rng.uniform(-hz * 0.85, hz * 0.85) if z_split else rng.uniform(-hz * 0.15, hz * 0.15)
        seeds.append(Vector((px, py, pz)))

    created = []
    for i, si in enumerate(seeds):
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.scale(bm, vec=(sx, sy, sz), verts=bm.verts)
        for f in bm.faces:
            f.material_index = 0

        neighbors = sorted(
            ((si - sj).length_squared, sj) for j, sj in enumerate(seeds) if j != i
        )
        valid = True
        for _, sj in neighbors[: min(14, len(neighbors))]:
            mid = (si + sj) * 0.5
            normal = (sj - si)
            if normal.length_squared < 1e-8:
                continue
            normal.normalize()
            geom = bm.verts[:] + bm.edges[:] + bm.faces[:]
            if not geom:
                valid = False
                break
            res = bmesh.ops.bisect_plane(
                bm,
                geom=geom,
                dist=1e-4,
                plane_co=mid,
                plane_no=normal,
                use_snap_center=False,
                clear_outer=True,
                clear_inner=False,
            )
            cut_edges = [e for e in res["geom_cut"] if isinstance(e, bmesh.types.BMEdge) and e.is_valid]
            if cut_edges:
                cap = bmesh.ops.contextual_create(bm, geom=cut_edges)
                for f in cap.get("faces", []):
                    if f.is_valid:
                        f.material_index = 1

        if not valid or len(bm.verts) < 4 or len(bm.faces) < 4:
            bm.free()
            continue

        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        vol = abs(bm.calc_volume())
        if vol < 0.015:
            bm.free()
            continue

        centroid = sum((v.co for v in bm.verts), Vector((0.0, 0.0, 0.0))) / len(bm.verts)
        for v in bm.verts:
            v.co -= centroid
            v.co *= 0.992

        mesh = bpy.data.meshes.new(f"{name_prefix}_{i}")
        bm.to_mesh(mesh)
        bm.free()

        ob = bpy.data.objects.new(f"{name_prefix}_{i}", mesh)
        ob.location = (cx + centroid.x, cy + centroid.y, cz + centroid.z)
        ob.data.materials.append(ext_mat)
        ob.data.materials.append(int_mat)
        collection.objects.link(ob)
        created.append((ob, vol))

    return created


def _setup_force_mode(
    scene,
    force_mode,
    all_shards,
    col_shards,
    col_cons,
    storeys,
    storey_h,
    W,
    D,
    frames,
    wind_strength=280.0,
    impact_storey=2,
    show_impactor=True,
):
    """Attach Breakable FIXED constraints + mode-specific physical forcing (gravity / wind / impact)."""
    import bpy

    hw = W * 0.5
    total_h = storeys * storey_h

    for ob, s, role, vol in all_shards:
        rb = ob.rigid_body
        rb.collision_shape = "CONVEX_HULL"
        rb.mass = max(150.0, vol * 2400.0)  # Real concrete density: 2400 kg/m^3
        rb.friction = 0.94
        rb.restitution = 0.02
        rb.linear_damping = 0.05
        rb.angular_damping = 0.12
        rb.use_margin = True
        rb.collision_margin = 0.012

        if force_mode == "wind":
            # Keep leeward (+X) ground base piers anchored briefly as an overturning hinge
            # while windward (-X) columns crack open in tension and upper storeys lean & topple!
            if s == 0 and role == "pier" and ob.location.x > 0:
                rb.kinematic = True
                rb.keyframe_insert("kinematic", frame=1)
                rb.keyframe_insert("kinematic", frame=32)
                rb.kinematic = False
                rb.keyframe_insert("kinematic", frame=33)
            else:
                rb.kinematic = True
                rb.keyframe_insert("kinematic", frame=1)
                rb.keyframe_insert("kinematic", frame=7)
                rb.kinematic = False
                rb.keyframe_insert("kinematic", frame=8)
        elif force_mode == "impact":
            if s == 0 and role in ("pier", "core"):
                rb.kinematic = True
                rb.keyframe_insert("kinematic", frame=1)
                rb.keyframe_insert("kinematic", frame=26)
                rb.kinematic = False
                rb.keyframe_insert("kinematic", frame=27)
            else:
                rb.kinematic = True
                rb.keyframe_insert("kinematic", frame=1)
                rb.keyframe_insert("kinematic", frame=8)
                rb.kinematic = False
                rb.keyframe_insert("kinematic", frame=9)
        else:
            if s == 0 and role == "pier" and ob.location.x < 0:
                rb.kinematic = True
                rb.keyframe_insert("kinematic", frame=1)
                rb.keyframe_insert("kinematic", frame=24)
                rb.kinematic = False
                rb.keyframe_insert("kinematic", frame=25)
            else:
                rb.kinematic = True
                rb.keyframe_insert("kinematic", frame=1)
                rb.keyframe_insert("kinematic", frame=9)
                rb.kinematic = False
                rb.keyframe_insert("kinematic", frame=10)

    # Connect neighboring shards with Breakable FIXED Bullet Constraints
    con_count = 0
    max_cons = 520 if force_mode in ("wind", "impact") else 420
    for i in range(len(all_shards)):
        ob_a, sa, ra, va = all_shards[i]
        pa = ob_a.location
        for j in range(i + 1, len(all_shards)):
            ob_b, sb, rb_role, vb = all_shards[j]
            if abs(sa - sb) > 1:
                continue
            dist = (pa - ob_b.location).length
            if dist > 2.65:
                continue

            if force_mode == "gravity":
                if sa in (0, 1) and sb in (0, 1) and (pa.x > 0.5 or ob_b.location.x > 0.5):
                    continue
                thresh = 4200.0 if (sa == sb and ra == "slab") else 2600.0
            elif force_mode == "wind":
                if sa == 0 and sb in (0, 1) and (pa.x < -0.5 or ob_b.location.x < -0.5):
                    continue
                if sa >= 2 and sb >= 2:
                    thresh = 24000.0 if (sa == sb and ra == "slab") else 16000.0
                else:
                    thresh = 6800.0
            else:  # impact
                if sa == impact_storey and sb == impact_storey and (pa.x < 0.0 or ob_b.location.x < 0.0):
                    thresh = 2200.0
                else:
                    thresh = 14000.0 if (sa == sb and ra == "slab") else 9500.0

            c_ob = bpy.data.objects.new(f"con_{i}_{j}", None)
            c_ob.location = (pa + ob_b.location) * 0.5
            col_cons.objects.link(c_ob)
            bpy.context.view_layer.objects.active = c_ob
            bpy.ops.rigidbody.constraint_add(type="FIXED")
            rbc = c_ob.rigid_body_constraint
            rbc.object1 = ob_a
            rbc.object2 = ob_b
            rbc.use_breaking = True
            rbc.breaking_threshold = thresh
            con_count += 1
            if con_count >= max_cons:
                break
        if con_count >= max_cons:
            break

    print(f"[VE-Blender] mode={force_mode}: added {con_count} breakable FIXED constraints")

    # Apply physical forcing per mode
    if force_mode == "wind":
        # Pure height-graded aerodynamic WIND force fields pushing along +X.
        # Concrete shards weigh 1,500-4,000 kg each (2400 kg/m^3), so real hurricane overturning
        # load scales with mass.
        f_scale = wind_strength * 1650.0
        wind_specs = [
            ("VE_WindUpper", (-hw - 6.0, 0.0, total_h * 0.80), f_scale * 1.55),
            ("VE_WindMid",   (-hw - 6.0, 0.0, total_h * 0.48), f_scale * 0.65),
        ]
        for wname, wloc, peak_str in wind_specs:
            bpy.ops.object.effector_add(type="WIND", location=wloc)
            wob = bpy.context.active_object
            wob.name = wname
            wob.rotation_euler = (0.0, math.radians(90.0), 0.0)
            f = wob.field
            f.flow = 0.0
            f.noise = 1.6
            compat.set_if(f, falloff_type="TUBE", use_radial_max=True, radial_max=total_h * 0.36)
            f.use_max_distance = False
            f.strength = 0.0
            f.keyframe_insert("strength", frame=1)
            f.keyframe_insert("strength", frame=7)
            f.strength = peak_str
            f.keyframe_insert("strength", frame=14)
            f.strength = peak_str * 1.1
            f.keyframe_insert("strength", frame=30)
            # Ease wind once tower passes tipping angle so gravity + ground smash dominate cleanly
            f.strength = peak_str * 0.10
            f.keyframe_insert("strength", frame=42)
            f.strength = 0.0
            f.keyframe_insert("strength", frame=54)

    elif force_mode == "impact":
        z_hit = (impact_storey + 0.5) * storey_h
        bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=16, radius=2.1, location=(-hw - 9.0, 0.0, z_hit))
        ram = bpy.context.active_object
        ram.name = "VE_KineticImpactor"
        ram.data.materials.append(_make_steel_material())
        bpy.ops.rigidbody.object_add(type="PASSIVE")
        ram.hide_render = not show_impactor
        ram.rigid_body.kinematic = True
        ram.rigid_body.friction = 0.6
        ram.rigid_body.restitution = 0.05
        if ram.name not in col_shards.objects:
            col_shards.objects.link(ram)
        if ram.name in scene.collection.objects:
            scene.collection.objects.unlink(ram)
        ram.location = (-hw - 10.5, 0.0, z_hit)
        ram.keyframe_insert("location", frame=1)
        ram.location = (-hw - 3.5, 0.0, z_hit)
        ram.keyframe_insert("location", frame=9)
        ram.location = (hw * 0.55, 0.0, z_hit - 0.6)
        ram.keyframe_insert("location", frame=18)
        ram.location = (hw * 0.35, 0.0, z_hit - 1.2)
        ram.keyframe_insert("location", frame=28)
        ram.location = (-hw - 18.0, 0.0, z_hit)
        ram.keyframe_insert("location", frame=34)

    else:
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(hw + 1.8, 0.0, storey_h * 1.15))
        kicker = bpy.context.active_object
        kicker.name = "VE_BuckleTrigger"
        kicker.scale = (1.5, 4.0, 2.2)
        bpy.ops.object.transform_apply(scale=True)
        bpy.ops.rigidbody.object_add(type="PASSIVE")
        kicker.hide_render = True
        kicker.rigid_body.kinematic = True
        if kicker.name not in col_shards.objects:
            col_shards.objects.link(kicker)
        if kicker.name in scene.collection.objects:
            scene.collection.objects.unlink(kicker)
        kicker.location = (hw + 2.0, 0.0, storey_h * 1.15)
        kicker.keyframe_insert("location", frame=9)
        kicker.location = (hw - 2.6, 0.0, storey_h * 1.15)
        kicker.keyframe_insert("location", frame=16)
        kicker.location = (hw + 6.0, 0.0, storey_h * 1.15)
        kicker.keyframe_insert("location", frame=20)

def build_and_render_demolition(
    out_mp4,
    out_sheet=None,
    storeys=7,
    storey_h=3.1,
    footprint=(10.0, 10.0),
    frames=90,
    fps=24,
    res=(480, 854),
    samples=12,
    engine="CYCLES",
    force_mode="gravity",
    wind_strength=280.0,
    impact_storey=2,
    show_impactor=True,
    save_blend=None,
    dry_run=False,
    frames_dir=None,
    seed=42,
):
    """Build a Voronoi-fractured reinforced concrete tower in Blender, bake Bullet
    breakable rigid-body physics under 'gravity', 'wind', or 'impact' forcing, render
    with Cycles or EEVEE, and encode an MP4 (plus optional contact sheet / .blend).
    """
    import bpy
    from mathutils import Vector

    t_start = time.time()
    rng = random.Random(seed)
    W, D = float(footprint[0]), float(footprint[1])
    hw, hd = W * 0.5, D * 0.5
    slab_t = 0.38
    col_h = storey_h - slab_t

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.frame_start = 1
    scene.frame_end = frames
    scene.render.fps = fps

    _configure_render_and_lighting(scene, engine, res, samples)

    # Materials
    ext_conc = _make_concrete_material("VE_ArchConcrete", (0.44, 0.42, 0.39), 0.88, 7.0, 0.28)
    int_conc = _make_concrete_material("VE_CrushedConcrete", (0.22, 0.21, 0.19), 0.97, 26.0, 0.72)
    plinth_mat = _make_concrete_material("VE_StudioPlinth", (0.50, 0.49, 0.46), 0.92, 2.5, 0.08)

    # Rigid body world
    bpy.ops.rigidbody.world_add()
    rbw = scene.rigidbody_world
    rbw.substeps_per_frame = 12
    rbw.solver_iterations = 24
    rbw.point_cache.frame_start = 1
    rbw.point_cache.frame_end = frames

    col_shards = bpy.data.collections.new("VE_Shards")
    col_cons = bpy.data.collections.new("VE_Constraints")
    scene.collection.children.link(col_shards)
    scene.collection.children.link(col_cons)
    rbw.collection = col_shards
    rbw.constraints = col_cons

    # Ground studio floor (PASSIVE rigid body — wider for wind/impact topple reach)
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(4.0, 0.0, -0.5))
    ground = bpy.context.active_object
    ground.name = "VE_Ground"
    ground.scale = (110.0, 110.0, 1.0)
    bpy.ops.object.transform_apply(scale=True)
    ground.data.materials.append(plinth_mat)
    bpy.ops.rigidbody.object_add(type="PASSIVE")
    ground.rigid_body.friction = 0.96
    ground.rigid_body.restitution = 0.02
    if ground.name not in col_shards.objects:
        col_shards.objects.link(ground)
    if ground.name in scene.collection.objects:
        scene.collection.objects.unlink(ground)

    # Build Voronoi-fractured reinforced concrete tower
    all_shards = []  # (ob, storey_idx, role, vol)
    for s in range(storeys):
        z_base = s * storey_h
        z_slab = z_base + storey_h - slab_t * 0.5
        z_col = z_base + col_h * 0.5

        slab_obs = _voronoi_fracture_box(
            f"s{s}_slab", (0.0, 0.0, z_slab), (W, D, slab_t), 12, rng, ext_conc, int_conc, col_shards, z_split=False
        )
        for ob, vol in slab_obs:
            all_shards.append((ob, s, "slab", vol))

        core_obs = _voronoi_fracture_box(
            f"s{s}_core", (0.0, 0.0, z_col), (3.4, 3.4, col_h - 0.04), 4, rng, int_conc, int_conc, col_shards, z_split=True
        )
        for ob, vol in core_obs:
            all_shards.append((ob, s, "core", vol))

        pier_w = 1.25
        for c_idx, (ox, oy) in enumerate((
            (-hw + pier_w * 0.5, -hd + pier_w * 0.5),
            ( hw - pier_w * 0.5, -hd + pier_w * 0.5),
            (-hw + pier_w * 0.5,  hd - pier_w * 0.5),
            ( hw - pier_w * 0.5,  hd - pier_w * 0.5),
        )):
            n_cuts = 3 if (s in (0, 1) and ((force_mode == "gravity" and ox > 0) or (force_mode == "wind" and ox < 0))) else 2
            p_obs = _voronoi_fracture_box(
                f"s{s}_pier{c_idx}", (ox, oy, z_col), (pier_w, pier_w, col_h - 0.04), n_cuts, rng, ext_conc, int_conc, col_shards, z_split=True
            )
            for ob, vol in p_obs:
                all_shards.append((ob, s, "pier", vol))

        sp_h = 0.85
        sp_z = z_slab - slab_t * 0.5 - sp_h * 0.5 - 0.02
        for w_idx, (wx, wy, wsx, wsy) in enumerate((
            (0.0, -hd + 0.18, W - pier_w * 2.1, 0.32),
            (0.0,  hd - 0.18, W - pier_w * 2.1, 0.32),
            (-hw + 0.18, 0.0, 0.32, D - pier_w * 2.1),
            ( hw - 0.18, 0.0, 0.32, D - pier_w * 2.1),
        )):
            w_obs = _voronoi_fracture_box(
                f"s{s}_sp{w_idx}", (wx, wy, sp_z), (wsx, wsy, sp_h), 2, rng, ext_conc, int_conc, col_shards, z_split=False
            )
            for ob, vol in w_obs:
                all_shards.append((ob, s, "spandrel", vol))

    print(f"[VE-Blender] Built {len(all_shards)} Voronoi concrete shards in {time.time() - t_start:.1f}s")

    bpy.ops.object.select_all(action="DESELECT")
    for ob, s, role, vol in all_shards:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = all_shards[0][0]
    bpy.ops.rigidbody.objects_add(type="ACTIVE")

    _setup_force_mode(
        scene,
        force_mode,
        all_shards,
        col_shards,
        col_cons,
        storeys,
        storey_h,
        W,
        D,
        frames,
        wind_strength=wind_strength,
        impact_storey=impact_storey,
        show_impactor=show_impactor,
    )

    # Bake Bullet Rigid Body simulation
    t_rb = time.time()
    override = bpy.context.copy()
    override["point_cache"] = rbw.point_cache
    with bpy.context.temp_override(**override):
        bpy.ops.ptcache.bake(bake=True)
    print(f"[VE-Blender] Baked Bullet physics ({frames} frames, mode={force_mode}) in {time.time() - t_rb:.1f}s")

    # ---------------- 3D Procedural Volumetric Concrete Dust (Cycles + EEVEE) ----------------
    if force_mode == "wind":
        dust_clouds = [
            ("VE_DustVol_Main", (13.5, 0.0, 2.8), (15.0, 12.0, 5.2), (30.0, 22.0, 10.5), 52, 76, 3.2),
        ]
    elif force_mode == "impact":
        dust_clouds = [
            ("VE_DustVol_Main", (4.5, 0.0, 3.5), (12.0, 11.0, 5.5), (25.0, 20.0, 10.5), 14, 48, 3.2),
        ]
    else:
        dust_clouds = [
            ("VE_DustVol_Main", (1.2, 0.0, 2.8), (11.0, 11.0, 4.8), (21.0, 20.0, 9.5), 18, 46, 3.2),
        ]

    for cname, cloc, sc0, sc1, f_start, f_peak, peak_dens in dust_clouds:
        dmat = _make_dust_volume_material(f"Mat_{cname}", base_density=0.0)
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=cloc)
        cob = bpy.context.active_object
        cob.name = cname
        cob.data.materials.append(dmat)
        cob.scale = (0.1, 0.1, 0.1)
        cob.keyframe_insert("scale", frame=1)
        cob.keyframe_insert("scale", frame=f_start - 1)
        cob.scale = sc0
        cob.keyframe_insert("scale", frame=f_start + 12)
        cob.scale = sc1
        cob.keyframe_insert("scale", frame=frames)
        if force_mode == "wind":
            cob.location = cloc
            cob.keyframe_insert("location", frame=f_start)
            cob.location = (cloc[0] + 9.5, cloc[1], cloc[2] + 0.6)
            cob.keyframe_insert("location", frame=frames)
        cob.location = cloc
        cob.keyframe_insert("location", frame=f_start)
        drift_x = 3.2 if force_mode == "wind" else 1.4
        cob.location = (cloc[0] + drift_x, cloc[1] + 0.4, cloc[2] + 1.8)
        cob.keyframe_insert("location", frame=frames)
        dnode = dmat.node_tree.nodes["DustDensity"].inputs[1]
        dnode.default_value = 0.0
        dnode.keyframe_insert("default_value", frame=1)
        dnode.keyframe_insert("default_value", frame=f_start - 1)
        dnode.default_value = peak_dens
        dnode.keyframe_insert("default_value", frame=f_peak)
        dnode.default_value = peak_dens * 0.48
        dnode.keyframe_insert("default_value", frame=frames)
        scroll = dmat.node_tree.nodes["DustScroll"].inputs["Location"]
        scroll.default_value = (0.0, 0.0, 0.0)
        scroll.keyframe_insert("default_value", frame=f_start)
        scroll.default_value = (1.6 if force_mode == "wind" else 0.8, 0.4, -1.6)
        scroll.keyframe_insert("default_value", frame=frames)

    # Camera framed for each failure trajectory (wider lateral framing for wind/impact topple)
    cam_data = bpy.data.cameras.new("VE_Cam")
    cam_data.lens = 34.0 if force_mode == "wind" else (38.0 if force_mode == "impact" else 42.0)
    cam = bpy.data.objects.new("VE_Cam", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam

    if force_mode == "wind":
        target = Vector((9.0, 0.0, 8.0))
        cam_keys = ((1, -82.0, 15.0, 62.0), (frames, -68.0, 16.0, 60.0))
    elif force_mode == "impact":
        target = Vector((3.2, 0.0, 8.8))
        cam_keys = ((1, -68.0, 16.0, 48.0), (frames, -52.0, 15.0, 46.0))
    else:
        target = Vector((1.2, 0.0, 9.2))
        cam_keys = ((1, -44.0, 17.0, 44.0), (frames, -32.0, 15.0, 42.0))

    for f, az_deg, el_deg, dist in cam_keys:
        az = math.radians(az_deg)
        el = math.radians(el_deg)
        loc = target + Vector((
            dist * math.cos(el) * math.cos(az),
            dist * math.cos(el) * math.sin(az),
            dist * math.sin(el),
        ))
        cam.location = loc
        direction = (target - loc).normalized()
        cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        cam.keyframe_insert("location", frame=f)
        cam.keyframe_insert("rotation_euler", frame=f)

    if force_mode == "wind":
        total_h = storeys * storey_h
        # Make wind physically & visually felt: aerodynamic ribbons, blowing dust sheets, wind grit, camera buffet
        fx_bpy.wind_streamlines(
            scene,
            name="VE_WindRibbons",
            direction=(1.0, 0.0, 0.04),
            origin=(-22.0, 0.0, total_h * 0.52),
            span_x=52.0,
            span_y=16.0,
            span_z=total_h * 1.05,
            count=34,
            radius=0.135,
            color=(0.64, 0.85, 1.0, 1.0),
            emission=1.55,
            alpha=0.72,
            f0=1,
            f1=frames,
            speed=1.55,
            seed=seed + 7,
        )
        fx_bpy.blowing_dust(
            scene,
            name="VE_WindHaze",
            center=(4.0, 0.0, 4.5),
            size=(48.0, 26.0, 9.5),
            direction=(1.0, 0.0, 0.0),
            density=0.085,
            color=(0.78, 0.75, 0.70, 1.0),
            speed=1.15,
            f0=1,
            f1=frames,
            peak_frame=min(frames, 52),
        )
        fx_bpy.wind_debris_particles(
            scene,
            name="VE_WindGrit",
            origin=(-22.0, 0.0, total_h * 0.42),
            span_x=52.0,
            span_y=16.0,
            span_z=total_h * 0.85,
            direction=(1.0, 0.0, -0.04),
            count=48,
            size=0.19,
            speed=1.85,
            f0=4,
            f1=frames,
            seed=seed + 19,
        )
        fx_bpy.camera_shake(scene, f0=14, f1=min(frames, 86), amplitude=0.14, rot_amp=0.006, seed=seed + 31)

    if save_blend:
        os.makedirs(os.path.dirname(os.path.abspath(save_blend)), exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(save_blend))
        print(f"[VE-Blender] Saved baked scene -> {save_blend}")

    if dry_run:
        print(f"[VE-Blender] Dry-run complete (engine={engine}, mode={force_mode}, shards={len(all_shards)})")
        return

    # Render PNG sequence
    if frames_dir is None:
        frames_dir = f"/tmp/ve_blender_demo_{force_mode}_{engine.lower()}_frames"
    os.makedirs(frames_dir, exist_ok=True)
    compat.output_format(scene.render, "PNG")
    t_ren = time.time()
    for f in range(1, frames + 1):
        out_fp = os.path.join(frames_dir, f"frame_{f:04d}.png")
        if os.path.exists(out_fp) and os.path.getsize(out_fp) > 1024:
            continue
        scene.frame_set(f)
        scene.render.filepath = out_fp
        bpy.ops.render.render(write_still=True)
        if f == 1 or f % 12 == 0 or f == frames:
            print(f"[VE-Blender] Rendered {f}/{frames} ({time.time() - t_ren:.1f}s)")

    os.makedirs(os.path.dirname(os.path.abspath(out_mp4)), exist_ok=True)
    vf_args = ["-vf", "hqdn3d=3.0:2.5:4.5:4.0"] if engine.upper() == "CYCLES" else []
    subprocess.run(
        [
            "ffmpeg", "-y", "-framerate", str(fps),
            "-i", os.path.join(frames_dir, "frame_%04d.png"),
            *vf_args,
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18",
            out_mp4,
        ],
        check=True,
    )
    print(f"[VE-Blender] Encoded MP4 -> {out_mp4}")

    if out_sheet:
        picks = [1, int(frames * 0.18), int(frames * 0.36), int(frames * 0.56), int(frames * 0.78), frames]
        inputs = []
        for p in picks:
            inputs += ["-i", os.path.join(frames_dir, f"frame_{p:04d}.png")]
        subprocess.run(
            ["ffmpeg", "-y", *inputs, "-filter_complex", "hstack=inputs=6", out_sheet],
            check=True,
        )
        print(f"[VE-Blender] Wrote 6-frame contact sheet -> {out_sheet}")


def _parse_cli(argv):
    p = argparse.ArgumentParser(description="VE native Blender reinforced-concrete demolition renderer")
    p.add_argument("out_mp4", nargs="?", default="/tmp/ve_blender_demolition.mp4")
    p.add_argument("out_sheet", nargs="?", default=None)
    p.add_argument("--engine", choices=["CYCLES", "EEVEE"], default="CYCLES")
    p.add_argument("--mode", dest="force_mode", choices=["gravity", "wind", "impact"], default="gravity")
    p.add_argument("--frames", type=int, default=90)
    p.add_argument("--fps", type=int, default=24)
    p.add_argument("--width", type=int, default=480)
    p.add_argument("--height", type=int, default=854)
    p.add_argument("--samples", type=int, default=12)
    p.add_argument("--wind-strength", type=float, default=280.0)
    p.add_argument("--impact-storey", type=int, default=2)
    p.add_argument("--hide-impactor", action="store_true")
    p.add_argument("--save-blend", default=None)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--seed", type=int, default=42)
    return p.parse_args(argv)


if __name__ == "__main__":
    raw = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    args = _parse_cli(raw)
    build_and_render_demolition(
        out_mp4=args.out_mp4,
        out_sheet=args.out_sheet,
        frames=args.frames,
        fps=args.fps,
        res=(args.width, args.height),
        samples=args.samples,
        engine=args.engine,
        force_mode=args.force_mode,
        wind_strength=args.wind_strength,
        impact_storey=args.impact_storey,
        show_impactor=not args.hide_impactor,
        save_blend=args.save_blend,
        dry_run=args.dry_run,
        seed=args.seed,
    )
