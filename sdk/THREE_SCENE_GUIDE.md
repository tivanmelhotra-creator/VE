> **LEGACY / DEPRECATED:** Do not use this as a starting point. Read [`AGENTS.md`](../AGENTS.md) and [`docs/TASTE.md`](../docs/TASTE.md) instead.

# Structural scenes v8 · `technical_explainer`

Build a portrait Persian video from **one JSON edit**, with real Three.js geometry and a CPU camera/render path. Use this for structural diagrams and architectural explainers, not engineering design or structural analysis. Reference videos inform pacing and visual clarity; do not copy their stills, narration, claims, or brand identity. Talking heads still use `v14` and its Style Bank workflow.

## Install and run (Linux)

```bash
# From the VE repository root; Python 3.10+, Node.js 20+, FFmpeg.
cd sdk/mograph/three_scene
npm ci
npx playwright install --with-deps --only-shell chromium
cd ../..
# On minimal Ubuntu, install python3-dev, libcairo2-dev and pkg-config before pip.
python3 -m pip install sherpa-onnx==1.12.40  # tested Piper/espeak integration; 2.0 packages may lack a frontend
python3 -m mograph.pro doctor --fix --scene  # the extra browser test is opt-in

S=../projects/structural/edit_arch_v7.json
python3 -m mograph.pro lint "$S"
python3 -m mograph.pro scene-sheet "$S" --t .65,2.4,3.97,5.25,7.52,9.19,11.0,12.16,14.37,15.57,17.37,21.0
python3 -m mograph.pro frame "$S" --t 21.0 -o ./out/detail.jpg
python3 -m mograph.pro render "$S" --profile web -j 1 --chunk 10
# Fast iteration: --preview at half resolution; --start 37 --end 46 for one shot
```

`pro render` produces `out/<name>.mp4`, SRT, VTT, mix WAV, and a timeline report beside the spec. `pro captions`, `pro timeline`, `pro frame`, `pro thumbnail` and `pro platform` also understand technical scenes. No CMX source EDL exists for procedural footage. `scene-sheet` samples shot midpoints by default and writes `.anchors.json` with shot, backend, dimensions, frame times, projection and warnings. Exit 1 means a sampled card overlaps another, crowds the reserved subtitle gutter, shrank excessively, or points outside the camera / behind opaque geometry. `occluded` reports a raycast for active card endpoints only; transparent meshes do not block it. Check intermediate times, not just one frame per shot; this is not a mesh collision or transparency analyser.

`npm ci` and the browser download are local setup only. No web server, cloud API, GPU, Blender, or external asset is required for the demo after caches are populated. Chromium's ANGLE renderer is forced to SwiftShader and verified at runtime. Browser, dependencies, VO, encoded chunks, and models are not committed. `--preview -j 1 --chunk 4` and `shadowSize: 256` trade detail for CPU/RAM. Full browser runtime files are much larger than the source; use `--only-shell` to avoid the unused desktop Chromium distribution.

## Smallest useful JSON

```json
{
  "meta": {"profile":"technical_explainer", "w":540, "h":960, "fps":24, "duration":4},
  "voice": {"provider":"local", "voice":"amir"},
  "subtitles": [{"t":0.32,"end":3.4,"text":"این تیر زیر بار خم می‌شود."}],
  "audio": {"music":{"style":"cinematic","gain":0.09},"lufs":-15},
  "three_scene": {"version":7,"shadowSize":512,"shots":[
    {"id":"bend","t":0,"camera":{
        "position":[[0,[4,3.2,9]],[4,[1,3,8],"smoother"]],
        "target":[[0,[0,1,0]]],"fov":[[0,44]]},
      "nodes":[
        {"id":"deck","type":"member","a":[-1.8,0,0],"b":[1.8,0,0],"position":[0,1.3,0],
         "profile":"i","width":0.28,"depth":0.42,"wall":0.045,"deform":{"kind":"simple_bending"}},
        {"id":"left","type":"box","position":[-1.62,0.51,0],"size":[0.38,1.35,0.45]},
        {"id":"right","type":"box","position":[1.62,0.51,0],"size":[0.38,1.35,0.45]}],
      "tracks":{"deck":{"value":[[0,0],["w:بار",0],[3,0.22]]}},
      "cards":[{"kind":"title","text":"خمش تیر"},
               {"kind":"note","text":"میانهٔ دهانه","anchor":"deck.mid","t":"w:خم","offset":[0.18,-0.10]}]}
  ]}
}
```

## Core schema (versions 1–8 are accepted)

Coordinate system: right-handed XYZ, **Y up**, positive Z toward a front-facing camera; modeling units are arbitrary (metres are conventional). `meta.duration` is seconds; dimensions must be even and exactly 9:16. Default 720×1280 at 30 fps; limits 64–2560 px, 1–60 fps, 600 seconds. `three_scene.shots` (1–80) are hard cuts, ordered strictly, first starting at zero. `shot.t` is absolute. Numbers on camera/track/card timelines are **shot local**; string anchors (`w:خرپا`, `w:خرپا#2`, `we:خرپا+0.20`) resolve to absolute edit time and then convert to local time. Word anchors follow VE normalization. `subtitles` is a list of non-overlapping absolute narration slots `{t,end,text,say?}`. `say` supplies phonetic/spoken wording. `audio.vo` and `source.words` can supply external narration/alignment instead: word-file times are absolute. Inline `subtitles[].words` are relative to their slot when not synthesizing.

`camera.position`, `camera.target` and optional `camera.fov` hold keys `[time, value, ease?]`. The destination key chooses `linear`, `smooth` (default), `smoother`, or `step`. Key times must increase; outside a track's range we hold the nearest key. A camera path with 3–5 carefully placed position keys produces an orbit without Euler wraparound. FOV is vertical and in degrees. `studio` accepts `color` (hex), `ground` (Y floor), `grid` (boolean), `center` (shadow-box centre), `radius` (shadow-box half extent); tighten radius for bolt shots. `shadowSize` is one of 256, 512, 1024, 2048.

For an auto-framed orbit, give `camera.fit` **instead of** `position`/`target`. `node` names a mesh builder or parent group. `azimuth` and `elevation` are degrees, each a constant or normal keyframes. `padding` is `[left, top, right, bottom]` in frame fractions (default `[0.075,0.23,0.10,0.24]`). The solver fits all eight corners of the transformed world AABB and retains hidden parts to avoid a framing jump during cutaways; arrows/AO helpers are excluded. This conservative fit can leave extra negative space; use a manual camera for macro shots.

```json
{"fit":{"node":"structure","azimuth":[[0,34],[6,18,"smoother"]],"elevation":14,"padding":[0.07,0.22,0.10,0.22]},"fov":[[0,42]]}
```

`studio.preset` supports `studio_light` (default), `studio_warm`, and `blueprint_dark`. `studio.ibl` is the ambient reflection strength (0–3). Procedural `RoomEnvironment` is prefiltered once per worker; no HDRI file needed. Filtered PCF shadows and small AO contact textures approximate a studio floor and seated parts. `voice.max_tempo: 1.0` rejects overfull speech slots rather than using `atempo`; the demo runs at 1.03× Piper voice speed and does not tempo-compress. Hard punctuation (including `؟` and `؛`) and each authored slot are hard caption boundaries; soft punctuation guides splitting into balanced 3–6 word pills. A sentence that is itself one or two words is kept intact rather than merged across punctuation.

Declare `nodes` parents before children. All nodes accept `id`, `parent`, `position`, `rotation` (XYZ radians), `scale` (XYZ positive), `visible`, `opacity`, `highlight` (warm emissive amount), `color` (`#rrggbb`), and builder-specific values. `tracks` maps `nodeId` → `{property:[[t,value,ease?],...]}`. Properties: `position`, `rotation`, `scale`, `visible` (held), `opacity`, `highlight`, `value` (deform/gap) and `progress` (assembly/length/clamp). Untracked properties use the node rest values. Use local group transformations to stage comparisons side by side.

| `type` | Builder inputs and behaviour | Automatic anchors (`id.suffix`) |
|---|---|---|
| `group`, `box` | Empty transform or centered 3D `size`; box `finish: concrete` adds procedural grain and `bevel` sets chamfer in world units | node origin (`id`) |
| `member` | `a`, `b`, `profile`: `solid`/`hss`/`i`/`channel`/`angle`; `width`, `depth`, `wall`. Optional `deform:{kind,axis?}`. `simple_bending` and `buckling` are half-sines; `cantilever_bending` uses `u²(3−u)/2` and `value` moves the free endpoint `b`; `fixed_bending` is fixed-end (legacy alias `flexure`). Other modes use signed midspan displacement. Default axis is −Y for bending and +Z for buckling. | `start`, `mid`, `end` |
| `truss` | `span`, `height`, `panels`, `pattern`: `warren`/`pratt`/`howe`; `chord`, `web` are section configs as above. `deform`/`value` act on top chord and web joints. | `top`, `bottom`, `tip` |
| `building` | `span`, `depth`, `stories`, `story` height, `bays`, `bayDepth`, `cantilever`, `transfer` (zero-index storey), `glassOpacity` (default 0.34). Includes pad, posts, slab decks, framed curtain wall and transfer trusses. Target `id.facade`, `id.slab`, `id.frame`, `id.facade-2`, `id.slab-3`, `id.posts-2` etc. | `transfer` |
| `bracing` | `span`, `depth`, `panels`, `width`; `progress` grows transverse members then alternating diagonal ties. | node origin |
| `connection` | `width`, `depth`, `height`, `boltRadius`; `value` lifts plate; `progress` moves nuts/washers onto the plate. Positive `value` is a gap; lower it back to zero before tightening. | `plate`, `bolt`, `boltAxis`, `foundation`, `gap`, `upliftLeft`, `upliftRight` |
| `arrow` | `direction`, `length`, `radius`, `pulse` (fractional amplitude), `frequency` (Hz); `progress` scales length. `attach` binds to an earlier non-arrow node anchor, `attachAt: tail` (default) or `tip` holds that end; `position` becomes an offset in parent coordinates. Roles `tension` (blue), `compression` (red), `uplift` (orange-red), `restraint` (green). | node origin |
| `script` | optional trusted `three_scene.script` local `.mjs` module; node `params` passed to `build` | extension-defined |

For a custom point add `shot.anchors: {"name":{"node":"id","point":[x,y,z]}}` or omit `node` for world space. Cards accept `{kind,text,t?,end?,x?,y?,size?,anchor?,to?,offset?,sfx?}`. `kind` can be `title`, `tag`, `note`, `warning`, `success`, `caption`; positions and offsets are fractions of the screen; `size` is a fraction of width. An `anchor` draws a leader to the 3D point; `anchor` plus `to` draws a dimension segment. Labels clamp to a portrait-safe rectangle, and subs occupy the separate bottom band. Projection rejects out-of-frustum points; opaque occlusion is reported, not auto-hidden. Sound names use VE's SFX catalog (try `tick`, `whoosh`, `hit`). Local TTS uses Piper with Silero speech windows through VE; it approximates word boundaries inside speech regions rather than doing phoneme-level alignment. If a line is too long for its slot the engine rejects unreasonable compression; shorten text or extend the slot. Nothing time-stretches the picture.

Custom extension example (`build.mjs` next to the JSON; imports may use `three` or `/kit.mjs`; no asset URLs):

```js
export function build(root, node, {THREE, kit}) {
  const marker = kit.mesh(root, new THREE.SphereGeometry(node.params.radius), kit.material('#177c89'));
  return {update(value) { marker.position.y = value; },
          anchors: {tip: () => marker.position.clone()}};
}
```

Write updates as pure functions of local time and provided values, on existing meshes. Use single-material meshes. The browser serves an allowlisted virtual origin; only trusted custom modules should be used. There is no structural simulation/solver, path tracing, thick-glass refraction, or order-independent transparency. Individual panes and faded parts blend without depth writes; avoid intersecting translucent surfaces. Shadows are filtered depth maps; semi-transparent objects do not cast proportional shadows. `pro render` reuses frame-exact encoded chunks and invalidates them on spec/scene/font or resolved word-time changes; change any external inputs inside a custom script by editing the script itself. See the demo for per-story reveals and for original text, staging, connection detail, and deliberate safe zones.

## Schema v3 additions (backwards-compatible with v1/v2)

Set `"three_scene": {"version": 3, ...}` to unlock cinematic cutaway, layer-isolation, stress-response, and dynamic flow capabilities (pure Three.js + CPU, no GPU/Blender):

- **Kinetic easings** (on camera, track, and `camera.fit` keys): `out_cubic`, `in_out_cubic`, `out_expo`, `in_out_expo`, `out_back`, `in_out_back` (in addition to `linear`, `smooth`, `smoother`, `step`).
- **Live 3D section clipping planes** (`localClippingEnabled = true`): Use `clip: {"axis":[0,0,-1],"offset":100}` for a static plane or track `clipOffset` (world-space plane constant), with optional track-level `clipAxis` (default `[0, 0, -1]`; e.g., `[0, 0, -1]` slices front-to-back, `[-1, 0, 0]` slices right-to-left). Works on any node or building/connection sub-target (`bld.facade`, `base.pad`, `slab`). Occlusion checks (`occluded()`) ignore geometry clipped away by active planes so anchors inside cutaways report cleanly.
- **Peel-away / layer isolation**: Track `peel` (`0..1`) with optional `peelDir` (world offset vector, default `[0, 0, 2.5]`) to smoothly translate and fade obstructing facades, slabs, or covers completely out of view (`visible = false` once `peel >= 0.99`).
- **Stress heatmap**: Track `stress` (`0..1`) on any mesh node or sub-target to tint it toward glowing stress-red (`#dc2626`) during overload/buckling beats.
- **Animated `camera.fit` zoom & offset**: Inside `camera.fit`, add animated `zoom` (multiplier `< 1` pushes closer, `> 1` pulls back) and `offset` (`[dx, dy, dz]` world target shift) alongside `azimuth` and `elevation`.
- **New & upgraded structural builders**:
  - `type: "rebar_block"`: Reinforced concrete cutaway block (`size`, `barsX`, `barsZ`, `stirrups`, `cover`, `barRadius`, `rebarColor`). Exposes sub-targets `id.concrete` (clippable/peelable shell) and `id.rebar` (internal steel cage), plus `id.rebar` anchor.
  - `connection` with `"rebar": true`: Adds internal footing rebar cage (`id.rebar`), clippable concrete footing (`id.pad`), and embedded J-hook anchor bolts descending into the footing.
  - `type: "flow"`: Dynamic 3D load-path stream (`points: [[x,y,z], ...]`, `count`, `radius`, `speed`, `role`/`color`, `reverse`) that animates directional 3D cones flowing along a structural path; `progress` (`0..1`) reveals/scales the stream.
  - `member` with `"stiffeners": N`: Adds welded web stiffener plates along I-beam/plate-girder webs.
  - `truss` with `"deformTarget": "bottom"` (or `"top"`, default): Allows lateral buckling (`buckling`) on the compression bottom chord as well as the top chord.
  - `building` with `"spandrel": true`: Architectural spandrel-band curtain wall facade with crisp mullions and exposed `id.truss` sub-target alongside `id.facade`, `id.slab`, `id.frame`.
- **System Chromium fallback**: `worker.mjs` checks `PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH` and falls back to `/usr/bin/chromium` or `/usr/bin/google-chrome` when Playwright's bundled browser is absent.
- **Demo**: `projects/structural/edit_cantilever_v3.json` (29s, 720×1280 @ 30fps, zero dead pauses). To enable local Persian Piper narration on a host with `sherpa-onnx`, add `"voice": {"provider": "local", "voice": "amir", "speed": 1.03, "max_tempo": 1.0}` to the JSON.

## Schema v4 additions (architectural detail, pro force vectors, cinematography presets)

> **Mandatory Director Skill & Playbook:** Always read `sdk/skills/technical-3d-director/SKILL.md` and `sdk/TECHNICAL_DIRECTOR_PLAYBOOK.md` before authoring a technical explainer.

Set `"three_scene": {"version": 4, ...}` to unlock:
- **Architectural Building Detail (`detail: "architectural"`, `scaleFigure: true`)**: Adds roof parapet walls + metallic coping, rooftop elevator/stair core + HVAC units, recessed glass behind anodized aluminum mullions, intermediate transoms, cantilever louvers, dark-steel floor-edge fascia bands, ground column baseplates, stepped plinth/curb, truss gusset plates, and a human-scale silhouette (`1.72m`) under the cantilever. Adds sub-targets `id.roof`, `id.scaleFigure` and anchors `id.cantileverTip`, `id.roof`.
- **Truss Gusset Plates (`gussets: true`)**: Adds beveled steel gusset plates at chord-web panel joints.
- **Pro 3D Force Vectors & Chevron Flow**:
  - `flow` defaults to `"style": "chevron"` with `"rail": true`: beveled 3D extruded chevrons gliding smoothly along a translucent glowing guide rail (`"style": "cone"` remains available for legacy compatibility).
  - `arrow` accepts `"style": "pro"`: faceted metallic-sheen shaft, sleek cone tip, and luminous neck collar ring.
- **3D Architectural Dimension Brackets (`type: "dimension"`)**: Accepts `a`, `b`, `offset` (default `[0, 0.65, 0]`), `tickSize`, `radius`, `color`, and animated `progress` (`0..1`) with extension lines and 45° architectural ticks. Exposes anchors `id.start`, `id.mid`, `id.end`.
- **Cinematography Shot Presets (`camera.fit.preset`)**: Built-in telephoto architectural framing presets (`hero_establishing`, `cutaway_reveal`, `elevation_clean`, `macro_detail`, `top_oblique`) that supply disciplined `fov` (`24°–30°`), `elevation`, `padding`, and default `zoom`—all individually overridable by keyframes.
- **Editorial Studio Presets (`studio.preset`)**: Added `arch_editorial` (warm architectural gallery `#f1efe9`) and `dark_engineering` (high-contrast dark charcoal studio `#18212d`).

## Schema v5 additions (architectural realism, procedural PBR finishes, construction site kit)

Set `"three_scene": {"version": 5, ...}` for:
- **Procedural PBR Finishes (`finish`)**: `concrete`, `brick`, `stone`, `wood`, `soil`, `asphalt`, `steel` (deterministic CanvasTexture diffuse + bump/roughness maps) on `box`, `wall`, and `column`.
- **Upgraded Architectural `building` (`detail: "architectural"`, `trees: true`)**: Warm interior room & lobby glow, entrance canopy, stone podium corner piers, timber soffit under cantilevers, glass balconies, asphalt street apron, and site trees (`id.trees`).
- **New Builders**:
  - `type: "wall"` (`width`, `height`, `thickness`, `finish`, `rebar`; parts `id.shell`, `id.rebar`; anchors `center`, `top`, `face`).
  - `type: "column"` (`height`, `width`, `depth`, `shape: "rect"|"round"`, `finish`, `rebar`, `baseplate`; parts `id.shell`, `id.rebar`; anchors `mid`, `top`, `base`).
  - `type: "site_prop"` (`kind: "worker"|"tree"|"crane"|"excavator"|"excavation"`, `pose`, `height`, `span`, `size`; anchors `head`, `top`, `hook`, `cab`, `bucket`, `bed`).

## Schema v6 · Architectural visualization and 4D construction

These features were added in version 6 and remain available in version 7. Existing edits continue to load, including v5’s `detail: "architectural"` buildings without a cladding preset. All dimensions are scene units (normally metres), all angles are radians except camera azimuth/elevation/FOV (degrees), and all v6 tracks are deterministic functions of shot-local time. None of these builders computes design loads, reinforcement, glass failure, or construction tolerances.

### Camera, studio and façade

- **Perspective:** use `fov: [[0,28]]` and a fitted gentle orbit for architectural exteriors. **Orthographic:** specify `camera.ortho: true` and `fit: {"node":"rig","preset":"axonometric"}` for sequences and diagrams. Or give `position`, `target`, and `orthoHeight: [[0,5]]` (full vertical world-space extent; default 5). Don't specify `fov` or mix manual camera keys with `fit`. Fit uses projected extents and the usual padding, zoom and offset. Projected anchor occlusion uses parallel rays in this mode.
- **Studio:** `studio.preset: "alabaster"` gives a warm neutral background without distance fog, at lower key and fill intensity so pale concrete stays legible. `studio.exposure` (0.5–2, default 1.04) modifies ACES exposure per shot. Go tight on `studio.radius` for macro shadow detail; retain the entire contact patch inside the shadow box.
- **Buildings:** pick `cladding: "timber" | "travertine" | "terracotta" | "bronze"` to enable the layered skin. These presets keep deeply recessed glazing and bronze-tone mullions; the louvers/piers change material and rhythm. Glazed spandrels, glass balconies, recessed lit ceiling strips, inner columns, seating and tables read through the glass during a close approach. Garden beds, trees, pergola, coping and service core live in `id.roof`. Use legacy `id.facade-N`, `id.slab-N` and `id.posts-N` targets for their independent reveals. `trees: false` disables site-level vegetation, not roof planters.
- **Building motion:** `sway: [dx,dz]` is the authored roof displacement in local XZ; displacement grows quadratically above the base. `torsion` is signed roof yaw (−1.57 to 1.57), ramped by storey height about `cr: [x,z]`, default `[0,0]`. Supplying either `cr` or `cm` shows roof pins (`id.pins`); `id.cr` and `id.cm` follow the moving roof. Motion is an illustrative storey rig, not a deformation solver; extreme values are for labelled diagrams only. Use a fixed/manual camera when demonstrating relative building motion.

### Builders, controls and anchor suffixes

| Builder | Inputs and animation | Parts and anchors |
|---|---|---|
| `slab` | Centred `size:[w,h,d]`, optional `finish`, `bevel` and `color`. Default finish is concrete. | `top` follows fill. |
| `stair` | `size:[width,rise,totalDepth]`, `steps` (3–24), `landing` (depth at each end; default 20% of total). Ascends along local +Z. | Parts `shell`, `rebar` (includes scissor bars), `formwork` (includes telescopic-style steel props). Anchors `lower`, `upper`, `splice`. |
| `formwork` | `mode` is column, beam or slab; `finish` is wood (default) or steel. `size:[w,h,d]` starts at Y=0. For beam/slab, `shoreHeight` sets nominal extension; signed `value` adjusts the telescopic spindle and head (clamped to ±20%). `progress`: 0 stripped, 1 closed. For column use `progress` to retract returns sideways; for beam/slab soffit and shoring lower away. | `soffit` design location. |
| `bearing` | `size:[w,h,d]`, `axis` (XZ component normalized), static/animated signed `value` translates the upper steel counterface along that axis. `progress` reveals the bidirectional slip vectors. | `vectors` part, `plate` moving anchor and `joint` design anchor. |
| `glass_panel` | `size:[w,h,thickness]`, `headGap`. Signed `value` shifts the head in local Y; `crack` (0–1) reveals seeded radial branches on the +Z face. The head and crack tracks are independent, so a fixed-vs-slip comparison can animate the same movement without implying a solver. | `head`, `cracks`; `impact`, `slot`. |
| `pool` | `size:[w,h,d]`, `thickness` (positive, less than half width/depth and less than height), `waterLevel` (0–1 of inner height); `color` tints water. Bottom at Y=0, five solid acrylic plates and a shallow volume with a time-driven ripple normal. | `surface`, `ends`. |
| `arc_arrow` | `axis` is the plane normal; `radius`, signed `angle`, `startAngle`, `thickness`, `role` or `color`. `progress` grows the curved tube and moves a tangent arrowhead. | `start`, `end`. |
| `diagram` | Distinct endpoints `a`,`b`; `axis` offsets the parabola (default down); `height + value` is the peak amplitude. `progress` sweeps the outline and translucent shaded area along the span. | `start`, `peak` (design maximum), `end` (draw tip). |

**Pouring and curing:** `box`, `column`, `wall`, `slab`, and `stair` accept `pour` and `cure` (0–1, both default 1). Keep `finish: "concrete"` on legacy boxes/walls/columns when teaching concrete. A full-depth fill works from the bottom of each solid; a stair’s common rising level fills the flight from its lower landing to upper landing. Wet material is lime with reduced roughness; cure restores the authored surface and color. Cage and baseplate are independent. Auto-fit uses the full pour extents to avoid a camera jump. Static design anchors do not follow the wet surface unless noted. A typical v7 sequence:

```json
{
  "stair": {"pour": [[0,0],[1,0],[2.6,1,"linear"]], "cure": [[0,0],[2.6,0],[3,1]], "progress": [[0,1],[3,1],[5,0,"linear"]]},
  "stair.rebar": {"visible": [[0,true],[2.6,false,"step"]]}
}
```

**Optical scope:** glazing macros and pools use Three.js screen-space transmission (IOR, thickness and attenuation), not layered ray tracing. Transmissive objects do not refract other transmissive objects reliably; favor one dominant interface per sight line, an opaque patterned background, and an oblique camera to reveal edges and the top of the water. Repeated tower windows use cheaper Fresnel-tinted glazing to keep CPU cost predictable. Overlays are emissive/unlit cues, not a bloom or lighting pass.

## Schema v7 · Continuous facades and construction details

- **Facade continuity:** slab slices stay rigid. Storey skin, mullions, columns, stone piers and canopy sample between the two adjacent slab poses in building-local coordinates. The base stays planted; sway remains quadratic at the floor boundaries. Existing part names stay independently trackable (`peel`, `clipOffset`, local transforms). Peeling intentionally separates the selected part. The kit does not solve stresses or account for finite member stiffness.
- **Sky pool integration:** `roofOpening: {"side":"east","center":0.57,"width":1.46}` opens the `+X` parapet (`west` is `−X`). `center` is local Z and the opening must fit between both returns. Position the pool on the deck; the opening itself does not infer bridge supports. Architectural glazing adds a procedural sky gradient; the terrace includes a timber deck, outdoor seating, pergola and curbed planters.
- **Stair:** `progress: 1` means formwork installed; key it to `0` after curing to retract the spindle, slide the boards out, then lower the soffit and remove the shoring. Plywood has a 0.010 scene-unit standoff for depth separation. `id.support` is a separate permanent slab, seat and column assembly; it stays visible when `id.formwork` is removed. A legacy `peel` still works as a stylized override.
- **Glass:** `crack` grows jagged concentric branches on the pane’s +Z face, with a silver-white core and muted stress halo. It uses two batched ribbons independent of head slip. Frame the fracture from +Z. The cues are illustrative, not a prediction of glass failure.
- **Site:** the tower crane carries four braced faces, triangular jibs, counterweights, glazed cab, moving trolley and wire rope with a curved hook. The excavator’s `value` poses its articulated boom, stick, bucket and linked hydraulics; `id.bucket` follows the teeth. The tree uses twelve deterministic foliage clusters, tapering branches and a soil curb.

Render the [v7 Persian proof](../projects/structural/edit_arch_v7.json) from `sdk/`:

```bash
S=../projects/structural/edit_arch_v7.json
node --test mograph/three_scene/selftest.mjs  # 29/29 tests, including SwiftShader replay
python3 -m mograph.pro lint "$S"
python3 -m mograph.pro scene-sheet "$S" --t .65,2.4,3.97,5.25,7.52,9.19,11.0,12.16,14.37,15.57,17.37,21.0 -o ../projects/structural/out/v7_scene_sheet.jpg
python3 -m mograph.pro render "$S" --profile web --x264-preset ultrafast -j 2 --chunk 3.5
```

The proof is 23 seconds (690 frames), 720×1280 at 30 fps, with local Persian Piper narration and `max_tempo: 1.0`. The first run caches the voice model and VAD. This is an offline renderer; exported 30 fps does not imply 30 fps wall-clock throughput. Videos, contact sheets and reports are build outputs, not source files. Previous JSON examples (v2–v6) remain for regression and reference.

## Schema v8 · Eye-friendly checkerboard studio, color-coded focus pulse & anti-slideshow QA

Set `"three_scene": {"version": 8, ...}` (backwards-compatible with v1–v7) to unlock:

- **Checkerboard & drafting studio floor:** `"studio": {"preset": "arch_checker"}` (or `gridStyle: "checker" | "drafting"`, `gridOpacity: 0.02..1`) renders a soft, radially faded matte architectural checkerboard floor so light concrete and glass stay crisp without eye strain.
- **Color-coded emissive focus, blinking pulse & context dimming:** Track `focus` (`0..1`) with `focusRole` (`"danger"` `#e11d48`, `"warning"` `#f59e0b`, `"solution"` `#10b981`, `"tension"` `#0ea5e9`, `"accent"` `#d4942a`) or custom `focusColor` (`#rrggbb`), plus `focusPulse` (Hz, `0..12`) for live pulsing attention cues. Use `dim` (`0..1`) on surrounding context parts to lower their contrast without erasing or white-outing the building.
- **Close-up cinematography preset:** `camera.fit.preset: "close_up"` (`fov: 26°`, `zoom: 1.45`) for tight framing on corners, columns, beams, and joints.
- **Custom script kit helpers (`kit.*`):**
  - `kit.checkerFloor(radius, opts)` — soft matte architectural checkerboard floor mesh.
  - `kit.pulseEmissive(target, roleOrHex, t, opts)` — live sinusoidal emissive pulse on any mesh/group.
  - `kit.floatingPin(parent, {pos, anchor, color, scale, bobAmp})` — non-clipping floating pin + leader stem + contact dot.
  - `kit.offsetArcRibbon(parent, {center, radius, y, startAngle, endAngle, width, color})` — exterior non-clipping curved force ribbon with draw-on `update(progress, t)`.
- **Chromium path support:** `worker.mjs` honors `VE_CHROMIUM_PATH` as well as `PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH` before falling back to system Chromium.
- **v8 motion & framing lint:** `pro lint` warns on v8 shots `>= 3.0s` that have zero camera motion and zero animated tracks, and warns when multi-shot (`>= 4`) videos lack any close-up/macro/push-in framing.

## VE Technical v9 — Studio-Grade Architectural Standards (Mandatory)
- **Studio Preset**: Use `studio: { preset: "arch_studio" }` (3-point warm/cool studio lighting + subtle drafting grid + 1024 shadow map + 128 PMREM reflections).
- **Never Build Toy Primitives**: NEVER use flat `BoxGeometry` for rebar or steel column jackets. Always use:
  - `kit.rebarCage(parent, opts)` for cylindrical deformed steel bars + rounded `TubeGeometry` closed stirrups (`خاموت`) in realistic metallic steel (`kit.rebarSteelMaterial`).
  - `kit.steelJacket(parent, opts)` for bolted L-angle corner profiles + horizontal batten plates + hex bolts (`kit.brushedSteelMaterial`).
  - `kit.archConcreteMaterial()`, `kit.archWoodMaterial()`, `kit.archGlassMaterial()` for architectural surfaces.
- **Collision-Free Annotations**: Always use `kit.elevatedFlow(parent, { points, surfaceY, clearance: 0.28 })` so load arrows NEVER clip or sink inside concrete slabs.
- **Unmistakable Semantic Focus**: Use `kit.cornerHighlightRig(parent, opts)` + unobstructed glazing peel/recess so narrated columns blink clearly from frame 1.
- **Zero-Crop Auto-Framing**: Use `kit.frameBox(camera, targetOrArray, { azimuth, elevation, fov, padding: [0.08, 0.18, 0.08, 0.22] })` to guarantee every narrated structural element fits 100% inside the 9:16 safe zone.
- **Macro Glazing Detail**: Use `kit.glazingHeadDetail(parent, { mode: "rigid" | "sliding" })` for slab-creep vs deflection-head slip-joint (`درز لغزشی`) comparisons.
