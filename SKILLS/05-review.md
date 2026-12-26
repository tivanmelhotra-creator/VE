# 05 — Contact-Sheet Visual Review

## When
Step 7: after `ve_doctor` passes with 0 errors, inspect the rendered contact sheets before full render.

## Inputs
- Draft and Turbo contact sheets produced by `python3 -m mograph.film sheet projects/<id>`.

## Steps
Inspect **every shot** (start, mid, end tiles) against these 7 mandatory gates. One "no" blocks delivery:
1. Can you name the subject within one second without reading text?
2. Is the framing visibly different from the previous shot in size or direction?
3. Is every arrow, pin, and ring complete and clear of text?
4. Is every chip placed cleanly beside the thing it names?
5. Is Persian text joined, right-to-left, and unclipped?
6. Zero horizon lines, holes, floating parts, or glass touching walls?
7. Does something visibly move between start, mid, and end?

## One good example
Spotting subtitle overlap on a macro shot (e.g. S21/S23), adjusting the target box upward by 0.25 m, re-running `doctor` and `sheet`, and confirming clearance.

## One bad example
Viewing a tiny 400 px thumbnail and declaring "looks great" without checking close-up framing, horizon edge, or Persian joining.

## Check command
```bash
PYTHONPATH=sdk python3 -m mograph.film sheet projects/<id> --modes draft,turbo
```

## Measure an orthographic reference first (front elevation or 5-view sheet)
`PYTHONPATH=sdk python3 -m mograph.film skeleton projects/<id> --ref sheet.png` (needs numpy + OpenCV)
- Panels default to `FRONT|RIGHT|BACK|LEFT|TOP` (else `--views`, or `--grid 2x2` for 4-view sub-assembly sheets). Give `--height` (m); else 3.2 m/storey.
- For Nano Banana 3 mutually-exclusive RGBA layers, pass `--layers layers.zip` (or PNG folder) to extract masks & `exclusivity_score` into `layers_manifest.json`.
- Read `build/skeleton/skeleton_overlay.png` against the reference, then every `warning:` line: a view disagrees or a value is assumed.
- Size `world.blocks` from `skeleton_blueprint.json`; `load_skeleton_blender.py` shows the wireframe in Blender.
- Perspective, isometric and close-up pictures are refused: use the loop below for those.

## Reference matching loop (required when the user gave reference images)
**Unsure what to do? Run `python3 -m mograph.film next projects/<id>` and do the one line it prints. Repeat.**
1. `python3 -m mograph.film ref-points projects/<id>` writes `build/ref_points/grid_<shot>.jpg` and `assets/refs/points.json`.
2. Mark 8+ visible block corners (`"at": "tower.front_left_top"`, `"ref": [u, v]`), top/base & two depths (in close-ups use `..._down0`/`_down1`/`_down2`).
3. `ref-points projects/<id> --sizes <best shot> --apply` solves block sizes, camera, light & backdrop (exit 2 = wrong point; `--unwrap tower.right` flattens a facade).
4. `PYTHONPATH=sdk python3 -m mograph.film match-refs projects/<id> --fit-camera --apply` (first run), then without flags. Exit: 0 PASS, 2 REVISE, 3 STALLED.
5. Open every `build/ref_diff/pair_<shot>.jpg` (reference, render, overlay with numbered hotspots).
6. In `assets/refs/checklist.json` list 8+ features **seen in the reference** (massing, openings, structure, edges, materials, textures):
   `{"name": "deck access door", "weight": 2, "critical": true, "status": "missing", "note": "...", "render_sha": "<sha>"}`
7. `status`: `match`, `partial`, `missing`, or `ref_error` (physically illogical ref only, ≤10% weight). Fix `world.blocks`, re-run, re-judge (new render expires verdicts).
8. PASS = fidelity ≥ 90, every critical feature `match`, 0 ARCH errors, pixel score ≥ 65, and all strong reference colour families present. STALLED = stop and show the user.
9. The feature list locks at 8 entries (`assets/refs/inventory.lock.json`): add freely, never remove or lower weight.
Notes: low-angle fit goes down to -45° (hide plinth); `rc_building.balcony_faces` limits balconies; a `match` under `region_bar` (45–65) counts as `partial`; mask busy backgrounds with `<ref>.mask.png`.

## Blueprint-First & 2×2 Wide + Macro Self-Critique Loop (Mandatory)
Follow `SKILLS/09-blender-photorealism-craft.md` (never rush after one distant render):
- **Phase A (Blueprint `.md`):** Measure the reference into `blueprints/blueprint_<asset>.md` (dimensions, bays, quoins/cornices, rebar, rubble, palette) before coding.
- **Phase B (2×2 Wide + Macro Audit & 2K PBR):** Render a `2×2` sheet (`Wide Ref`, `Wide Render`, `Macro 1`, `Macro 2` on corners/cracks/rubble/rebar), inspect it yourself, and loop until zero visible flaws remain. Autonomously upgrade any low-res (`512px`) or mismatched texture to `2K` seamless reference-matched 4-map PBR via `L.pbr_material_4map(...)`.

## Orthographic 5-view blueprint & structural safety gate (BLOCKING)
- Run `PYTHONPATH=sdk python3 -m mograph.film ortho-sheet projects/<id> --ref ortho_ref.png` and verify ALL 5 panels (`FRONT/RIGHT/BACK/LEFT/TOP`) match floor count, bays, symmetry, continuous safety railings, and underneath load-bearing supports before perspective shots.
- Reject any scene where a heavy span lacks credible underneath support, accessible roof/deck edges lack safety railings, or materials look smooth/soapy instead of full-scale architectural textures.

## Mandatory pre-package visual check (even for `engine: blender`)
Never package a Blender Windows ZIP blind. Before `film package`, visually verify framing, close-ups, and arrows via Blender 2×2 composites or Three.js (`ortho-sheet`, `match-refs`, `sheet`) so zero shots are blocked by columns or misoriented. (`ortho-sheet` renders frame 0; cues at `t > 0` stay hidden unless visible at `t=0`.)

- **Multi-Frame Transition Check:** Always inspect `start`, `mid`, and `end` frames of every animated beat (preserve rest `obj.location`, keep plinths grounded at `Z=0`, zero detached rigs or floating rubble — see `SKILLS/10-rigging-deform-cinema.md`).
