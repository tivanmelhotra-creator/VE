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
1. **Geometry & World Building:** `city_context` (`makeCityContext`) surrounding skyline+roads+trees, bevels + `weighted_normals()`, `displace_surface()`, `sdf_terrain()` cliffs/rock, `instanced_scatter()` foliage/louvers/rebar, `world_dressing()` human-scale props, photoscanned GLB/glTF assets (`import_fitted(..., keep_materials=True)`).
2. **PBR Surface Detail:** multi-scale noise + roughness/bump/POM (`makePOMBrickMaterial`), `clearcoat` + `clearcoat_flake` (`makeClearcoatFlakeMaterial`), `transmission`+`ior` (glass `1.52`, acrylic `1.49`, water `1.33`), `subsurface` + `leaf_translucency` (`makeLeafTranslucencyMaterial`), `anisotropic`, `iridescence`, `edge_wear`+`dirt`, `triplanar_image`, `fresnel_rim`, `editorial_highlight_material` (90% neutral clay + 10% gold/cyan/red/green active accent).
3. **Lighting & Shadows:** HDRI/IBL + `daylight_city` / `golden_hour` mood + `physical_sky` (Rayleigh/Mie), GI/bounce `area_light`, soft PCSS/CSM + contact shadows, 3-point lighting, `god_rays`.
4. **Water, Glass & Reflections:** `water(..., absorption_depth=4.0, caustics=True)` (Beer-Lambert + swell), `ripple_splash` interactive impact rings/droplets, `flow_mist` spillways, `planar_reflection`, `reflection_probe` / `createCubeReflectionProbe` (`CubeCamera`) for curved glossy surfaces.
5. **Atmosphere & Heat:** `clouds`, `smoke` / `steam` volumetric plumes (`Principled Volume`), `fog` / `height_fog`, aerial perspective, `heat_haze` refractive exhaust/asphalt distortion, `blowing_dust` / `wind_debris`.
6. **Camera & Motion Finish:** AgX/ACES tone mapping, AO/GTAO, `compositor_grade(bloom, vignette, grain, saturation, contrast)`, `motion_blur(shutter, include_objects, exclude_objects)` per-object velocity blur, `camera_dof`, `camera_shake`, `hud_style: "editorial"` (borderless titles+eyebrow, leader-line callouts, oscilloscope/formula widgets).

## Steps
**Path A — Cloud / Sandbox (`meta.engine == "three"`):**
1. Compile `film.json` -> `build/film.compiled.json`, render via `film.mjs` (`makePhysicalMaterial`, `makePOMBrickMaterial`, `makeClearcoatFlakeMaterial`, `makeLeafTranslucencyMaterial`, `createCubeReflectionProbe`, `makeInstancedScatter`, `makeFlowMapTexture`), composite via `encode.py`.

**Path B — Native Blender Studio (`meta.engine == "blender"`):**
1. Declare native VFX in `world.fx` (`wind_streamlines`, `blowing_dust`, `wind_debris`, `rain`, `snow`, `clouds`, `fog`, `height_fog`, `god_rays`, `physical_sky`, `lightning`, `water`, `ripple_splash`, `flow_mist`, `planar_reflection`, `reflection_probe`, `fire`, `smoke`, `steam`, `heat_haze`, `force_field`, `cloth_flag`, `city_context`, `motion_blur`, `camera_dof`, `camera_shake`, `compositor_grade`).
2. Add custom `build_blender_fx(scene, ctx, data)` in `world.py` for Geometry Nodes, photoscanned assets (`keep_materials=True`), `world_dressing()`, `sdf_terrain()`, or `demolition_bpy.py`.
3. Run Draft (`draft`, 12 fps) for user approval, then package the Windows ZIP (`package`).

## Adaptive Selection Guide
- **Architectural Exterior:** bevels, PBR roughness+`dirt`, `makePOMBrickMaterial`, `instanced_scatter()` + `leaf_translucency`, `world_dressing()`, `area_light`, `physical_sky`, AgX.
- **Construction / Machinery / Vehicles:** photoscanned GLB (`keep_materials=True`), `edge_wear`+`dirt`, `clearcoat_flake`, `reflection_probe`, `anisotropic`, `smoke` / `blowing_dust`, `heat_haze`, `motion_blur`, `world_dressing()`.
- **Pool / Acrylic / Coastal:** `sdf_terrain()`, `water` (`absorption_depth`, `caustics`), `ripple_splash`, `flow_mist`, `planar_reflection`, `transmission`/`ior`, `height_fog`, `god_rays`, `compositor_grade`.

## One good example
```bash
PYTHONPATH=sdk python3 -m mograph.film package projects/<id> --out dist/ve_<id>.zip
```

## One bad example
Enabling `god_rays`, `heat_haze`, `motion_blur`, `grain`, and `caustics` on a clean daylight structural cutaway where readability matters most.

## Check command
```bash
PYTHONPATH=sdk python3 -m mograph.film render projects/<id> --mode draft --out out
```
- Schema rule: `world.fx` options must be flat keys on each entry (never nested under `"params": {...}`), and `bloom` is a boolean (`true`/`false`).
