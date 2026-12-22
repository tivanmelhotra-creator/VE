# Hybrid 3D pipeline: Sculta -> headless Blender (Three.js v9 stays the light/web engine)

| Layer | Use it for | Entry |
|---|---|---|
| Sculta (`mograph/sculta`) | hardware with holes/profiles, watertight GLB, clearance gate | `python3 -m mograph.sculta.build --out DIR` |
| Headless Blender (`mograph/blender`) | PBR film, .blend, .fbx, MP4 with narration | `blender -b ... -P pipeline.py -- --project DIR --out DIR --mode fast` |
| Three.js (`mograph/three_scene`) | light/web renders | `npm test` in that folder |

A project is a folder with `scene.py` (`build(project)`, `DURATION`, `FBX_TIME`, `QA_FRAMES`) and
`assets/` (`parts/*.glb`, `overlays/overlays.json`, optional `narration.mp3`).

- QA without rendering: `blender -b --factory-startup --python-exit-code 1 -P test_scene.py -- DIR --sweep`
- Modes: `turbo` (EEVEE 720p), `fast` (Cycles 720p), `final` (Cycles 1080p), `preview`, `smoke`.
- Frames are resumable. Blender API: 4.2 - 4.5.
- Windows ZIP: `python3 package_windows.py --project DIR --out out/name.zip`
  (launcher file names and `corner_column_*` output names are specific to the first project).

## Sculta notes (npm `sculta-3d@0.4.7`)
GPL-3.0, called as an external CLI and never vendored. 0.4.7 has no `assert`, no `slot2d` and no
two-variable comprehensions; clearance contracts are `# expect a b gap` comments checked against `clearance()`.
Plain boxes are built directly in bpy, since Sculta adds nothing there.
