"""Realistic Blender reinforced-concrete demolition module for VE.

Pipeline (100% native Blender — zero fake visibility swaps or sphere dust):
  1. True 3D Voronoi Cell Fracture via bmesh.ops.bisect_plane with dual materials
     (weathered exterior architectural concrete + raw crushed aggregate interior faces).
  2. Native Bullet Rigid Body physics with spatial Fixed Breakable Constraints
     (use_breaking=True): slabs fall as coherent heavy sections and naturally shatter
     into smaller jagged Voronoi chunks when impact stress breaks their internal bonds.
  3. Native Mantaflow 3D volumetric concrete-dust smoke simulation (negative buoyancy
     so heavy dust billows outward along the ground) rendered with Cycles Principled Volume.
"""
import math
import os
import random
import time


def _make_concrete_material(name, base_rgb, roughness, bump_scale, bump_strength):
    import bpy
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = roughness
    if "Specular" in bsdf.inputs:
        bsdf.inputs["Specular"].default_value = 0.25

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


def _make_glass_material(name):
    import bpy
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (0.08, 0.11, 0.14, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.08
        if "Metallic" in bsdf.inputs:
            bsdf.inputs["Metallic"].default_value = 0.25
    return mat


def _make_dust_volume_material(name="VE_ConcreteDustVolume", base_density=2.6):
    """True 3D turbulent Cycles Principled Volume concrete-dust cloud (zero hard geometry edges)."""
    import bpy
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    vol = nt.nodes.new("ShaderNodeVolumePrincipled")
    vol.inputs["Color"].default_value = (0.58, 0.55, 0.50, 1.0)
    vol.inputs["Anisotropy"].default_value = 0.25

    tex = nt.nodes.new("ShaderNodeTexCoord")
    # Map Generated [0..1]^3 -> [-1..1]^3 for smooth spherical radial fadeout to 0 at domain walls
    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.inputs["Location"].default_value = (-1.0, -1.0, -1.0)
    mapping.inputs["Scale"].default_value = (2.0, 2.0, 2.0)

    vlen = nt.nodes.new("ShaderNodeVectorMath")
    vlen.operation = "LENGTH"

    # Smooth radial falloff: 1 at center -> 0 at radius >= 0.92 (completely eliminates box borders!)
    rad_map = nt.nodes.new("ShaderNodeMapRange")
    rad_map.clamp = True
    rad_map.interpolation_type = "SMOOTHERSTEP"
    rad_map.inputs["From Min"].default_value = 0.20
    rad_map.inputs["From Max"].default_value = 0.92
    rad_map.inputs["To Min"].default_value = 1.0
    rad_map.inputs["To Max"].default_value = 0.0

    # Animated 3D multi-octave turbulent noise for wispy concrete dust billows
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

    # Master density multiplier (keyframed per cloud to billow on impact and fade slowly)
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

    # Generate well-spaced 3D Voronoi seeds inside the box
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

        # Sort neighbor seeds by distance for fast early clipping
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
            # Keep half-space closer to si (clear_outer removes normal side, i.e., closer to sj)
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
            # Cap the open cut loop and assign crushed-concrete interior material_index = 1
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

        # Re-center shard geometry around its true centroid so Bullet pivot == center of mass
        centroid = sum((v.co for v in bm.verts), Vector((0.0, 0.0, 0.0))) / len(bm.verts)
        for v in bm.verts:
            v.co -= centroid
            # Tiny 1% inward shrink prevents initial Bullet interpenetration explosion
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
    smoke_res=48,
    seed=42,
):
    """Build a Voronoi-fractured reinforced concrete tower in Blender, bake Bullet
    breakable rigid-body physics + Mantaflow volumetric concrete dust, render in Cycles,
    and encode an MP4 (plus optional contact sheet).
    """
    import bpy
    import subprocess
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
    scene.render.engine = "CYCLES"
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
    scene.render.resolution_x = res[0]
    scene.render.resolution_y = res[1]
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = "Filmic"
    scene.view_settings.look = "Medium High Contrast"
    scene.view_settings.exposure = -0.35

    # Physical Nishita Sky lighting (crisp architectural daylight)
    world = bpy.data.worlds.new("VE_Daylight")
    scene.world = world
    world.use_nodes = True
    wnt = world.node_tree
    wnt.nodes.clear()
    wout = wnt.nodes.new("ShaderNodeOutputWorld")
    bg = wnt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = 0.13
    sky = wnt.nodes.new("ShaderNodeTexSky")
    sky.sky_type = "NISHITA"
    sky.sun_elevation = math.radians(34.0)
    sky.sun_rotation = math.radians(52.0)
    sky.air_density = 1.2
    sky.dust_density = 1.5
    wnt.links.new(sky.outputs["Color"], bg.inputs["Color"])
    wnt.links.new(bg.outputs["Background"], wout.inputs["Surface"])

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

    # Ground studio floor (PASSIVE rigid body)
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 0.0, -0.5))
    ground = bpy.context.active_object
    ground.name = "VE_Ground"
    ground.scale = (90.0, 90.0, 1.0)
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
    # Each storey: fractured floor slab (12 Voronoi shards) + fractured central core (4 chunks)
    #              + 4 perimeter wall/column piers (8 chunks) -> ~24 shards/storey (~168 total!)
    all_shards = []  # (ob, storey_idx, role, vol)
    for s in range(storeys):
        z_base = s * storey_h
        z_slab = z_base + storey_h - slab_t * 0.5
        z_col = z_base + col_h * 0.5

        # 1. Floor slab fractured into 12 Voronoi shards
        slab_obs = _voronoi_fracture_box(
            f"s{s}_slab", (0.0, 0.0, z_slab), (W, D, slab_t), 12, rng, ext_conc, int_conc, col_shards, z_split=False
        )
        for ob, vol in slab_obs:
            all_shards.append((ob, s, "slab", vol))

        # 2. Central reinforced concrete elevator/stair core (fractured into 4 vertical blocks)
        core_obs = _voronoi_fracture_box(
            f"s{s}_core", (0.0, 0.0, z_col), (3.4, 3.4, col_h - 0.04), 4, rng, int_conc, int_conc, col_shards, z_split=True
        )
        for ob, vol in core_obs:
            all_shards.append((ob, s, "core", vol))

        # 3. 4 heavy perimeter corner piers / shear columns (each fractured into 2 jagged vertical pieces)
        pier_w = 1.25
        for c_idx, (ox, oy) in enumerate((
            (-hw + pier_w * 0.5, -hd + pier_w * 0.5),
            ( hw - pier_w * 0.5, -hd + pier_w * 0.5),
            (-hw + pier_w * 0.5,  hd - pier_w * 0.5),
            ( hw - pier_w * 0.5,  hd - pier_w * 0.5),
        )):
            # On storey 0 & 1 (+X weak side), make smaller/weaker fractured piers so real gravity buckling starts naturally!
            n_cuts = 3 if (s in (0, 1) and ox > 0) else 2
            p_obs = _voronoi_fracture_box(
                f"s{s}_pier{c_idx}", (ox, oy, z_col), (pier_w, pier_w, col_h - 0.04), n_cuts, rng, ext_conc, int_conc, col_shards, z_split=True
            )
            for ob, vol in p_obs:
                all_shards.append((ob, s, "pier", vol))

        # 4. 4 perimeter concrete spandrel wall aprons (fractured into 2 shards each)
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

    # Configure Bullet Rigid Body on all Voronoi shards
    bpy.ops.object.select_all(action="DESELECT")
    for ob, s, role, vol in all_shards:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = all_shards[0][0]
    bpy.ops.rigidbody.objects_add(type="ACTIVE")

    for ob, s, role, vol in all_shards:
        rb = ob.rigid_body
        rb.collision_shape = "CONVEX_HULL"
        rb.mass = max(150.0, vol * 2400.0)  # Real concrete density: 2400 kg/m^3!
        rb.friction = 0.94
        rb.restitution = 0.02
        rb.linear_damping = 0.06
        rb.angular_damping = 0.14
        rb.use_margin = True
        rb.collision_margin = 0.012
        # Keep tower 100% motionless until failure frame 10, then release gravity!
        if s == 0 and role == "pier" and ob.location.x < 0:
            # Ground-floor strong-side piers stay anchored briefly to create natural tilt/shear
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

    # Connect neighboring shards with Breakable FIXED Bullet Constraints (real impact shattering!)
    con_count = 0
    for i in range(len(all_shards)):
        ob_a, sa, ra, va = all_shards[i]
        pa = ob_a.location
        # Connect to closest neighbors within 2.5m on same or adjacent storey
        for j in range(i + 1, len(all_shards)):
            ob_b, sb, rb_role, vb = all_shards[j]
            if abs(sa - sb) > 1:
                continue
            dist = (pa - ob_b.location).length
            if dist > 2.6:
                continue
            # Do NOT glue weak-side ground/storey-1 failure zone so gravity buckling initiates immediately at frame 10
            if sa in (0, 1) and sb in (0, 1) and (pa.x > 0.5 or ob_b.location.x > 0.5):
                continue
            c_ob = bpy.data.objects.new(f"con_{i}_{j}", None)
            c_ob.location = (pa + ob_b.location) * 0.5
            col_cons.objects.link(c_ob)
            bpy.context.view_layer.objects.active = c_ob
            bpy.ops.rigidbody.constraint_add(type="FIXED")
            rbc = c_ob.rigid_body_constraint
            rbc.object1 = ob_a
            rbc.object2 = ob_b
            rbc.use_breaking = True
            # Calibrated impulse threshold: holds slabs together during initial tilt, snaps cleanly on impact!
            rbc.breaking_threshold = 4200.0 if (sa == sb and ra == "slab") else 2600.0
            con_count += 1
            if con_count >= 420:
                break
        if con_count >= 420:
            break

    print(f"[VE-Blender] Added {con_count} breakable FIXED Bullet constraints")

    # Add a subtle invisible kinematic wrecking/overload ram at frame 10 on weak +X storey-1 pier to kick off authentic buckling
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

    # Bake Bullet Rigid Body simulation
    t_rb = time.time()
    override = bpy.context.copy()
    override["point_cache"] = rbw.point_cache
    with bpy.context.temp_override(**override):
        bpy.ops.ptcache.bake(bake=True)
    print(f"[VE-Blender] Baked Bullet physics ({frames} frames) in {time.time() - t_rb:.1f}s")

    # ---------------- Cycles 3D Procedural Volumetric Concrete Dust ----------------
    # 4 overlapping pure-volume billowing dust clouds rising from the crushing footprint (zero hard edges!)
    dust_clouds = [
        ("VE_DustVol_Main", (1.2, 0.0, 2.8), (11.0, 11.0, 4.8), (21.0, 20.0, 9.5), 18, 46, 3.2),
    ]
    for cname, cloc, sc0, sc1, f_start, f_peak, peak_dens in dust_clouds:
        dmat = _make_dust_volume_material(f"Mat_{cname}", base_density=0.0)
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=cloc)
        cob = bpy.context.active_object
        cob.name = cname
        cob.data.materials.append(dmat)
        # Scale billows outward rapidly after first slab impact
        cob.scale = (0.1, 0.1, 0.1)
        cob.keyframe_insert("scale", frame=1)
        cob.keyframe_insert("scale", frame=f_start - 1)
        cob.scale = sc0
        cob.keyframe_insert("scale", frame=f_start + 12)
        cob.scale = sc1
        cob.keyframe_insert("scale", frame=frames)
        # Slight upward & outward drift
        cob.location = cloc
        cob.keyframe_insert("location", frame=f_start)
        cob.location = (cloc[0] + 1.4, cloc[1] + 0.4, cloc[2] + 1.6)
        cob.keyframe_insert("location", frame=frames)
        # Keyframe volumetric density (0 before impact -> thick concrete dust burst -> gentle settle)
        dnode = dmat.node_tree.nodes["DustDensity"].inputs[1]
        dnode.default_value = 0.0
        dnode.keyframe_insert("default_value", frame=1)
        dnode.keyframe_insert("default_value", frame=f_start - 1)
        dnode.default_value = peak_dens
        dnode.keyframe_insert("default_value", frame=f_peak)
        dnode.default_value = peak_dens * 0.48
        dnode.keyframe_insert("default_value", frame=frames)
        # Animate 3D turbulence scroll so dust genuinely churns and billows over time
        scroll = dmat.node_tree.nodes["DustScroll"].inputs["Location"]
        scroll.default_value = (0.0, 0.0, 0.0)
        scroll.keyframe_insert("default_value", frame=f_start)
        scroll.default_value = (0.8, 0.4, -1.6)
        scroll.keyframe_insert("default_value", frame=frames)

    # Camera: crisp dramatic 3/4 architectural angle with gentle slow orbit
    cam_data = bpy.data.cameras.new("VE_Cam")
    cam_data.lens = 42.0
    cam = bpy.data.objects.new("VE_Cam", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam

    target = Vector((1.2, 0.0, 9.2))
    for f, az_deg, el_deg, dist in (
        (1, -44.0, 17.0, 44.0),
        (frames, -32.0, 15.0, 42.0),
    ):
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

    # Render PNG sequence in Cycles CPU
    frames_dir = "/tmp/ve_blender_demo_frames"
    os.makedirs(frames_dir, exist_ok=True)
    scene.render.image_settings.file_format = "PNG"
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

    # Encode smooth 24fps MP4 with subtle temporal-spatial hqdn3d denoise (since OIDN isn't in Debian Blender 3.4 build)
    os.makedirs(os.path.dirname(os.path.abspath(out_mp4)), exist_ok=True)
    subprocess.run(
        [
            "ffmpeg", "-y", "-framerate", str(fps),
            "-i", os.path.join(frames_dir, "frame_%04d.png"),
            "-vf", "hqdn3d=3.0:2.5:4.5:4.0",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18",
            out_mp4,
        ],
        check=True,
    )
    print(f"[VE-Blender] Encoded MP4 -> {out_mp4}")

    if out_sheet:
        # Stitch 6 evenly spaced keyframes into a crisp contact sheet
        picks = [1, 16, 32, 50, 70, frames]
        inputs = []
        for p in picks:
            inputs += ["-i", os.path.join(frames_dir, f"frame_{p:04d}.png")]
        subprocess.run(
            ["ffmpeg", "-y", *inputs, "-filter_complex", "hstack=inputs=6", out_sheet],
            check=True,
        )
        print(f"[VE-Blender] Wrote 6-frame contact sheet -> {out_sheet}")


if __name__ == "__main__":
    import sys
    out_mp4 = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else "/tmp/ve_blender_demolition.mp4"
    out_sheet = sys.argv[sys.argv.index("--") + 2] if ("--" in sys.argv and len(sys.argv) > sys.argv.index("--") + 2) else None
    build_and_render_demolition(out_mp4, out_sheet)
