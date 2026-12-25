# 06 — Rendering, Lookdev & Packaging (Cloud vs Windows)

## When
Step 8: after `doctor` has 0 errors and contact sheets pass `05-review.md`.

## Inputs
- Verified `projects/<id>/film.json`, `assets/narration.mp3`, and `meta.engine` chosen in Step 0.

## Lookdev Execution Protocol (Mandatory Before 3D Coding)
1. Analyze scene subject, architectural scale, and lighting mood.
2. Explicitly pick **6 to 12 techniques** from the 6 pillars below that physically belong in the scene (never overload readability).
3. Implement cleanly across geometry, PBR imperfections, grounding shadows, atmosphere, and AgX/ACES finish.

## 6-Pillar Lookdev Checklist
1. **Geometry & World Building:** bevels + `weighted_normals()`, `displace_surface()`, `sdf_terrain()` cliffs/rock, `instanced_scatter()` foliage/louvers/rebar, `world_dressing()` human-scale props.
2. **PBR Surface Detail:** multi-scale noise + roughness/bump/POM (`makePOMBrickMaterial`), `clearcoat`, `transmission`+`ior` (glass `1.52`, acrylic `1.49`, water `1.33`), `subsurface`, `anisotropic`, `iridescence`, `edge_wear`+`dirt`, `triplanar_image`, `fresnel_rim`.
3. **Lighting & Shadows:** HDRI/IBL + `physical_sky` (Rayleigh/Mie), GI/bounce `area_light`, soft PCSS/CSM + contact shadows, 3-point lighting, `god_rays`.
4. **Water, Glass & Reflections:** `water(..., absorption_depth=4.0, caustics=True)` (Beer-Lambert + swell), `flow_mist` spillways, `planar_reflection` / SSR.
5. **Atmosphere & Scale:** `clouds`, `fog` / `height_fog`, aerial perspective, `blowing_dust` / `wind_debris`.
6. **Camera & Finish:** AgX/ACES tone mapping, AO/GTAO, `compositor_grade(bloom, vignette, grain, saturation, contrast)`, `camera_dof`, `camera_shake`.

## Steps
**Path A — Cloud / Sandbox (`meta.engine == "three"`):**
1. Compile `film.json` -> `build/film.compiled.json`, render via `film.mjs` (`makePhysicalMaterial`, `makePOMBrickMaterial`, `makeInstancedScatter`, `makeFlowMapTexture`), composite via `encode.py`.

**Path B — Native Blender Studio (`meta.engine == "blender"`):**
1. Declare native VFX in `world.fx` (`wind_streamlines`, `blowing_dust`, `wind_debris`, `rain`, `snow`, `clouds`, `fog`, `height_fog`, `god_rays`, `physical_sky`, `lightning`, `water`, `flow_mist`, `planar_reflection`, `fire`, `smoke`, `steam`, `force_field`, `cloth_flag`, `camera_dof`, `camera_shake`, `compositor_grade`).
2. Add custom `build_blender_fx(scene, ctx, data)` in `world.py` for Geometry Nodes, `world_dressing()`, `sdf_terrain()`, or `demolition_bpy.py`.
3. Run Draft (`draft`, 12 fps) for user approval, then package the Windows ZIP (`package`).

## Adaptive Selection Guide
- **Architectural Exterior:** bevels, PBR roughness+`dirt`, `makePOMBrickMaterial`, `instanced_scatter()`, `world_dressing()`, `area_light`, `physical_sky`, AgX.
- **Construction / Machinery:** `edge_wear`+`dirt`, `clearcoat`, `anisotropic`, `displace_surface()`, `world_dressing()` barriers/pallets/scaffolding, `blowing_dust`.
- **Pool / Acrylic / Coastal:** `sdf_terrain()`, `water` (`absorption_depth`, `caustics`), `flow_mist`, `planar_reflection`, `transmission`/`ior`, `height_fog`, `god_rays`, `compositor_grade`.

## One good example
```bash
PYTHONPATH=sdk python3 -m mograph.film package projects/<id> --out dist/ve_<id>.zip
```

## One bad example
Enabling `god_rays`, `grain`, `flow_mist`, and `caustics` on a clean daylight structural cutaway where readability matters most.

## Check command
```bash
PYTHONPATH=sdk python3 -m mograph.film render projects/<id> --mode draft --out out
```
