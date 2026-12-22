# Hybrid 3D pipeline: Sculta -> headless Blender (Three.js v9 stays the light/web engine)

| Layer | Use it for | Entry |
|---|---|---|
| Sculta (`mograph/sculta`) | hardware with holes/profiles, watertight GLB, clearance gate | `python3 -m mograph.sculta.build --out DIR` |
| Headless Blender (`mograph/blender`) | PBR film, .blend, .fbx, MP4 with narration | `blender -b ... -P pipeline.py -- --project DIR --out DIR --mode fast` |
| Three.js (`mograph/three_scene`) | light/web renders | `npm test` in that folder |

A project is a folder with `film.json` (`meta`: id, fps, duration, narration), `scene.py`
(`build(project)`, `DURATION`, `FBX_TIME`, `BEATS`, `QA_FRAMES`) and `assets/` (`parts/*.glb`,
`overlays/overlays.json`, optional `narration.mp3`).

`pipeline.py -- --project DIR --out DIR --mode MODE [--stage all|render|encode|export|bench|probe]`

| Mode | Engine | Render -> video |
|---|---|---|
| `draft` | Workbench | 360x640, every 2nd frame -> 540x960 @12 fps |
| `turbo` | EEVEE, 12 spp | 720x1280 |
| `fast` | Cycles, 24 spp | 720x1280 |
| `final` | Cycles, 64 spp | 1080x1920 |
| `smoke` | EEVEE, 1 spp | 180x320 (tests) |

- Output: `OUT/<id>/<mode>/{frames,job.json,job_result.json}` and `OUT/<id>/<id>_<mode>.mp4`.
  `job_result.json` is the only proof of success.
- Encoding never renders. Old frames are renamed by `--fresh`, never deleted.
- Cycles needs a GPU; CPU only with `--cpu-ok`.
- Blender 3.4 - 5.x; version differences live only in `compat.py`.
- Compiled films (`film.json` with shots): camera, timing and motion are data; `scene.py` only provides
  `build_world(ctx)`. CLI (with `PYTHONPATH=sdk`): `python3 -m mograph.film compile|doctor|sheet|render|package DIR`.
- QA: `python3 -m mograph.film doctor DIR` (L1 data, L2 geometry, L3 draft pixels). Skipped checks are listed
  as SKIPPED, never counted as passed. Set `BLENDER_BIN`, or `VE_BPY_PYTHON` to a Python with `bpy`.
- Windows ZIP: `python3 package_windows.py --project DIR [--out out/name.zip] [--with-narration]` (needs Pillow).
- Tests: `pytest sdk/tests/film` (set `BLENDER_BIN`, or use a Python with `bpy`);
  `Invoke-Pester sdk/tests/film/launcher.Tests.ps1`.

## Sculta notes (npm `sculta-3d@0.4.7`)
GPL-3.0, called as an external CLI and never vendored. 0.4.7 has no `assert`, no `slot2d` and no
two-variable comprehensions; clearance contracts are `# expect a b gap` comments checked against `clearance()`.
Plain boxes are built directly in bpy, since Sculta adds nothing there.
