# Structural scenes v2 · `technical_explainer`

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

S=../projects/structural/edit_cantilever_v2.json
python3 -m mograph.pro lint "$S"
python3 -m mograph.pro scene-sheet "$S" --t 1.3,3,8.3,10.7,17.2,23.6,30.15,35.55,40.1,43.9,47.3,49.25
python3 -m mograph.pro frame "$S" --t 40.1 -o ./out/bolt.jpg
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
  "three_scene": {"version":2,"shadowSize":512,"shots":[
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

## Schema v2 (v1 JSON is still accepted)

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

Write updates as pure functions of local time and provided values, on existing meshes. Use single-material meshes. The browser serves an allowlisted virtual origin; only trusted custom modules should be used. There is no simulation/solver, path tracing, thick-glass refraction, or order-independent transparency. Individual panes and faded parts blend without depth writes; avoid intersecting translucent surfaces. Shadows are filtered depth maps; semi-transparent objects do not cast proportional shadows. `pro render` reuses frame-exact encoded chunks and invalidates them on spec/scene/font or resolved word-time changes; change any external inputs inside a custom script by editing the script itself. See the demo for per-story reveals and for original text, staging, connection detail, and deliberate safe zones.
