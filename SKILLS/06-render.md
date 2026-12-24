# 06 — Rendering & Packaging (Cloud vs Windows)

## When
Step 8: after `doctor` has 0 errors and contact sheets pass `05-review.md`.

## Inputs
- Verified `projects/<id>/film.json`, `assets/narration.mp3`, and `meta.engine` chosen in Step 0.

## Steps
**Path A — Cloud / Sandbox (`meta.engine == "three"`):**
1. Compile `film.json` to `build/film.compiled.json` and `build/plates/`.
2. Render frames via `sdk/mograph/three_scene/film.mjs` + `worker.mjs`.
3. Composite plates and narration using `sdk/mograph/blender/encode.py`.

**Path B — Native Blender Studio (`meta.engine == "blender"`):**
Blender is a full-capability production engine (EEVEE & Cycles, Blender 3.4–5.x), not a limited Three.js mirror:
1. Declare native VFX in `film.json` under `world.fx` (`wind_streamlines`, `blowing_dust`, `wind_debris`, `rain`, `snow`, `clouds`, `fog`, `lightning`, `water`, `fire`, `smoke`, `steam`, `force_field`, `cloth_flag`, `camera_dof`, `camera_shake`, `compositor_grade`).
2. For custom Geometry Nodes, modifiers, shaders, Bullet destruction (`demolition_bpy.py`), or any native `bpy` setup, add `build_blender_fx(scene, ctx, data)` in `world.py` — `adapter.py` runs it automatically after camera/channel baking.
3. Run Draft first (`draft`: 12 fps, fast EEVEE preview) for user approval.
4. Build the self-contained Windows ZIP (`package` bundles `mograph/blender/`, `mograph/film/`, `film.compiled.json`, and pre-rendered PNG plates). On Windows, extract next to `narration.mp3` and run `run_render.bat` (Draft -> Turbo -> Final).

## One good example
```bash
PYTHONPATH=sdk python3 -m mograph.film package projects/<id> --out dist/ve_<id>.zip
```

## One bad example
Restricting a Blender project to flat Three.js primitives when native Blender physics, volumetrics, water, weather, or compositor FX are needed.

## Check command
```bash
PYTHONPATH=sdk python3 -m mograph.film render projects/<id> --mode draft --out out
```
