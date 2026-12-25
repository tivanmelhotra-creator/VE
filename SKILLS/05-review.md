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

First get the camera and sizes from the picture — never guess them:
1. `python3 -m mograph.film ref-points projects/<id>` writes `build/ref_points/grid_<shot>.jpg` and `assets/refs/points.json`.
2. Mark 8+ block corners you can see (`"at": "tower.front_left_top"`, `"ref": [u, v]`), top and base, two depths.
   In a close-up use floor lines: `tower.front_right_down0` (roof deck), `..._down1`, `..._down2`, on two corners.
3. `ref-points projects/<id> --sizes <best shot> --apply` solves block sizes, camera, light and backdrop.
   Exit 2 = a point is wrong; it names which. `--unwrap tower.right` gives a flat facade to read bays and floors.

Then judge the render:
`PYTHONPATH=sdk python3 -m mograph.film match-refs projects/<id> --fit-camera --apply` (first run), then without the two flags.
`--fit-camera` rewrites `az`/`el`/`lens` of the matched shots. Exit code: 0 PASS, 2 REVISE, 3 STALLED.

1. Open every `build/ref_diff/pair_<shot>.jpg`: reference, render, overlay with numbered hotspots.
2. In `assets/refs/checklist.json` list at least 8 features **seen in the reference** (massing, openings, structure,
   edges, materials, textures). Inventory the reference first, not your render.
   `{"name": "deck access door", "weight": 2, "critical": true, "status": "missing", "note": "...", "render_sha": "<sha from report>"}`
3. `status`: `match`, `partial`, `missing`, or `ref_error`. `ref_error` is only for parts of the reference that are
   physically or architecturally illogical; say why in `note` and build the correct version. Limit: 10% of weight.
4. Fix `world.blocks`, run again, re-judge. A changed render expires all verdicts.
5. PASS = fidelity ≥ 90, every critical feature `match`, no ARCH errors, pixel score ≥ 65, and every strong colour
   family of the reference (red, warm, cool) found in the render. STALLED = stop and show the user.
6. The feature list locks once it has 8 entries (`assets/refs/inventory.lock.json`): you may add features, never
   remove them or lower their weight. Only the user may delete the lock.

Matching notes: the fit also tries low-angle views (elevation down to -45°); hide the plinth in such a shot.
For a close-up reference, give the shot a small target around that detail first. `rc_building.balcony_faces`
limits balconies to the faces that have them in the reference.

A `match` whose box scores under the shot's `region_bar` counts as `partial`: the bar is 45, up to 65 when other
boxes of the shot score far higher. It catches only gross misses, so still compare every close-up yourself.

The pixel score only locates differences: a render missing a whole pool can still score about 90.
A busy photo background can be masked by hand with `<ref name>.mask.png` (white = subject).

## Orthographic 5-view blueprint & structural safety gate (BLOCKING)
- Run `PYTHONPATH=sdk python3 -m mograph.film ortho-sheet projects/<id> --ref ortho_ref.png` and verify ALL 5 panels (`FRONT/RIGHT/BACK/LEFT/TOP`) match floor count, bays, symmetry, continuous safety railings, and underneath load-bearing supports before perspective shots.
- Reject any scene where a heavy span lacks credible underneath support, accessible roof/deck edges lack safety railings, or materials look smooth/soapy instead of full-scale architectural textures.
## Mandatory pre-package visual check (even for `engine: blender`)
Never package a Blender Windows ZIP blind. Before `film package`, visually verify framing, close-ups, and arrows via Three.js (`ortho-sheet`, `match-refs`, and `sheet`) so zero shots are blocked by columns or misoriented.
- Note: `ortho-sheet` renders frame 0; blocks with `assemble`/`draw` cues at `t > 0` are hidden at frame 0 unless shown at `t=0`.
