# Rigging, Organic Deformation & Zero-Defect Delivery (Blender 5.2+)

Never limit 3D explainers to rigid boxes or static camera orbits. Use Blender's full organic modeling, deformation, rigging, and visual storytelling toolkit, and enforce zero-defect multi-frame QA before delivery.

## 1. Organic / Clay-Like Modeling (No Blocky Primitives for Terrain or Pits)
- Excavations, pits, soil cuts, cliffs, and natural earth MUST use subdivided meshes (`Subsurf` / grid density) with smooth multi-frequency `Displace` / procedural sculpting falloff — never jagged stacked cubes.
- Above-ground buildings and foundation cutaways MUST use full-scale real structural frames grounded on `Z = 0` (`is_shadow_catcher = True` in Cycles, zero horizon seam, `42mm–65mm` architectural lenses, `dof.use_dof = False` — never toy tilt-shift blur or stubby maquette cages).

## 2. Real Rigging, Flexural Deformation & Articulated Kinematics
- **Wind / Seismic Building Sway:** NEVER tilt a stiff building block around its origin with bare `rotation_euler`. Rig tall structures with an **Armature (`ARMATURE` modifier + smooth vertical vertex weights)** or **`LATTICE` / `SIMPLE_DEFORM` (`BEND`)** so the structure flexes organically in a true cantilever / S-curve!
- **Structural Bending & Buckling:** Use synchronized **Shape Keys** (e.g., Euler-Bernoulli deflection across concrete + rebar + stirrups) or `LATTICE` bulging for overloaded walls.
- **Articulated Mechanisms:** Cables, telescoping hydraulic dampers/pistons, cranes, and hinges MUST use native Blender mechanical constraints (`STRETCH_TO` for cables, paired `DAMPED_TRACK` for telescoping cylinder barrels & piston rods) with `bpy.context.view_layer.update()` before parenting so ZERO parts ever detach at peak motion!

## 3. Story-Driven Visual Physics (Every Narration Beat Has Live 3D Action)
- Every spoken concept MUST be visually demonstrated in 3D: animated 3D load-transfer arrows, wind streamlines (`Curve` + animated bevel factor), color-coded stress zones (Blue Compression vs. Orange Tension + opening cracks), sequential structural system highlights (Shear Wall → Moment Frame → X-Bracing → Core), exploded roof layers, hydrostatic pressure columns (`ΔP = ρgh`), and active MEP/elevator/fire/exit systems.

## 4. Mandatory Multi-Frame Transition QA (START + MID + END)
- NEVER judge an animated beat from 1 frame! Visually render and inspect **3 frames per animated transition (`start`, `mid-motion`, `peak/end`)** before delivery.
- Always read and preserve `Vector(obj.location)` BEFORE keyframing (never reset a roof or part to `(0, 0, 0)`).
- Verify base plinths/slabs remain visible at `Z = 0` across every visibility swap (zero floating buildings, zero premature floating rubble, zero floor-stacking z-fighting).

## 5. Zero-Dependency Turnkey Windows Delivery
- **Zero external pip/CLI dependencies:** Use native `bpy.data.images` + `numpy` for contact sheets (never import `PIL` inside Blender) and **Blender's built-in VSE FFmpeg H.264/AAC encoder** to mux PNG frames + audio MP3 automatically (never depend on external `ffmpeg.exe`).
- **Live Terminal Progress + ETA:** Suppress noisy per-sample stdout and print `[Frame X/N | XX.X% | X.XXs/f | Elapsed | ETA]` after every frame.
- **Single Interactive `RUN_RENDER.bat`:** Deliver ONE pure 7-bit ASCII, strict Windows `CRLF` (`\r\n`) launcher (no UTF-8 em-dashes, no unescaped `&`) prompting step-by-step: Mode (Preview / Draft / Final / `.blend` / Encode Existing PNGs→MP4) → Engine (Cycles GPU OPTIX/CUDA+OIDN vs EEVEE Raytraced) → Resolution (`720p`/`1080p`/`4K`), with resume-safe frame skipping.

## 6. Built-In Reusable SDK Modules (Use Instead of Reinventing)
- **`mograph.blender.rig_deform`**: `create_organic_terrain_or_pit`, `apply_lattice_deform`, `rig_flexural_sway_armature`, `animate_flexural_sway`, `add_flexural_bend_modifier`, `rig_tension_cable`, `rig_telescoping_damper`, `setup_shadow_catcher_studio`, `make_thin_arch_glass`, `make_animated_load_arrow`, `make_wind_streamline`.
- **`mograph.blender.pbr_synth`**: `derive_pbr_maps` (2K Albedo → Watermark Patch + Seamless Tile + Multi-Scale/DeepBump Normal + Calibrated Matte Roughness + Height + AO, or direct pass-through of image-gen Normal/Roughness/Height maps).
- **`mograph.film.fidelity_audit`**: `audit_render_vs_ref` (Gaussian Color SSIM + Worst-Window Localizer + Silhouette IoU + Edge/Color Parity + 3-panel Visual Defect Heatmap PNG) & `audit_multiframe_sequence` (Start/Mid/End blank/flicker/freeze check).
- **`mograph.blender.render_progress`**: `configure_cycles_gpu`, `render_animation_with_eta`, `mux_frames_to_mp4_vse`, `write_ascii_crlf_bat`.
- **`mograph.blender.polyhaven_blender`** *(non-generative CC0)*: `search_polyhaven`, `fetch_polyhaven_texture`, `fetch_polyhaven_hdri`, `fetch_polyhaven_model`, `build_world_box_material` (triplanar real-world-meter PBR, zero UV stretch), `setup_polyhaven_hdri_world`.
- **`mograph.blender.mapanything_bridge`** *(non-generative metric 3D)*: `opencv_to_blender_pose`, `intrinsics_to_blender_lens`, `export_mapanything_bundle`, `import_mapanything_into_blender` (imports Meta MapAnything metric point clouds & exact calibrated Blender cameras).
- **`mograph.blender.shader_critic`** *(zero-GPU ShaderAgent pattern)*: `analyze_reference_material`, `propose_shader_adjustments` (closed-loop tint, roughness, normal & exposure calibration against reference crops).
