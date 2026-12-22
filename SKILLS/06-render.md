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

**Path B — Windows PC (`meta.engine == "blender"`):**
1. Run Draft first (`draft`: 12 fps, fast preview) for user approval.
2. Build the self-contained Windows ZIP (`package` bundles `mograph/blender/`, `mograph/film/`, `film.compiled.json`, and pre-rendered PNG plates — no Pillow required on Windows).
3. On Windows, user extracts the ZIP, places `narration.mp3` next to `run_render.bat`, and runs `run_render.bat` (Draft → Turbo → Final).

## One good example
```bash
PYTHONPATH=sdk python3 -m mograph.film package projects/<id> --out dist/ve_<id>.zip
```

## One bad example
Switching `meta.engine` silently mid-project or shipping a ZIP without precompiled plates (`build/plates/`).

## Check command
```bash
PYTHONPATH=sdk python3 -m mograph.film render projects/<id> --mode draft --out out
```
