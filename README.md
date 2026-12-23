# VE — mograph: automatic video editor & motion-graphics SDK (v22)

> **Agents: read [`AGENTS.md`](AGENTS.md) first** (for 2D/talking-head editing, see [`AGENT_INDEX.md`](AGENT_INDEX.md)) (one page: request → file → key). After any reset:
> `cd sdk && python3 -m mograph.pro doctor --fix` → `ALL GOOD ✓` (88 selftests).

An agent-driven engine for editing **Persian talking-head footage** and making **vector motion graphics**,
designed to run inside a small sandbox (2 vCPU, ~1 GB RAM, no GPU).
The agent writes one JSON spec; the engine does the drawing, word-locked timing, tracking, depth matte,
3D objects, sound and QA.

## Technical explainer — Persian 9:16 structural video

`technical_explainer` edits render actual parametric Three.js scenes on CPU via Chromium/SwiftShader. The optional
profile supports multistory glass/cutaways, keyframed cameras, steel profiles and trusses, bracing, uplift details,
portrait auto-framing, projected Persian labels, and the VE narration, SFX and caption pipeline from a single JSON file. Start with
[`sdk/THREE_SCENE_GUIDE.md`](sdk/THREE_SCENE_GUIDE.md) and the [cantilever demo](projects/structural/edit_cantilever_v2.json).
The [v7 Persian proof](projects/structural/edit_arch_v7.json) shows a twin-tower sky pool, compatible storey joints
under sway/torsion, layered glass fracture, a supported stair pour with physical formwork stripping, and an articulated
construction yard with lattice crane and crawler excavator. The 23-second proof has 690 frames at 720×1280/30 fps.
See the [Director Playbook](sdk/TECHNICAL_DIRECTOR_PLAYBOOK.md) for the visual QA workflow and the scene guide for
reference commands. Run `python3 -m mograph.three_scene selftest` for the caption and Node/SwiftShader regressions.

The [v8 corner proof](projects/structural/edit_corner_cinematic.json) is an eight-beat, 28-second edit. It cuts away only
20 of the 80 façade bays, deforms the corner plate, assembles rebar/jackets/bracing, and compares rigid and sliding glazing
heads. Its portrait camera moves independently from the building wide to the corner, the glazing macro, and the rear elevation.
To reproduce it on Linux with the [technical-scene prerequisites](sdk/THREE_SCENE_GUIDE.md), start in the repository root:

```bash
python3 projects/structural/prepare_corner_narration.py /path/to/reference_narration_hard_test.mp3
cd sdk
S=../projects/structural/edit_corner_cinematic.json
python3 -m mograph.pro lint "$S"
python3 -m mograph.pro scene-sheet "$S" --t 0.20,2.30,4.53,4.77,6.31,7.97,8.20,9.59,11.10,11.34,12.95,14.70,14.94,16.80,18.80,19.04,20.75,22.60,22.84,24.03,25.35,25.58,26.70,27.95 -o ../projects/structural/out/corner_storyboard.jpg
python3 -m mograph.pro render "$S" -j 2 --chunk 4.65 --profile social
```

The narration conform uses excerpts of the provided recording (not synthetic speech); audio inputs and derived media
remain outside version control. The original recording is needed for an exact rebuild. Deliverables live in
`projects/structural/out/` and are not deployed as a website.

From `sdk/`, run `python3 -m mograph.pro lint`, `scene-sheet`, and `render` with the edit JSON as the argument.
The output is a local MP4 plus captions in the spec's ignored `out/`. Node, locally cached Chromium, Python and FFmpeg
are required; the proof fetches Persian voice and VAD models into the user cache on its first run. Scene data is JSON;
no public API, hosting or database is used. Glass uses screen-space transmission, not multi-layer ray tracing.
These are teaching animations, not finite-element or code-compliance analyses.

## v22 — Concat-inspired kit (`sdk/V22_GUIDE.md`)
An MCP server with a warm renderer (`python3 -m mograph.mcp`, 15 tools). The RVM temporal matte runs prep about 5× faster.
Offline Persian voice (`voice.provider: "local"`, no API key). Silero-VAD snaps word timings to speech onsets. Tiled
Real-ESRGAN `enhance` restores stills. `source.stabilize` is range-aware and folded into the camera matrix. Product
`cutout` removes photo backgrounds. SDF shape masks add a `split_diag` b-roll mode. `pro render` uses exact rational
frame time. All models are sha256-pinned and fetched to `~/.cache/mograph_models`, **never committed: the repo stays
under 100 MB**.

## v21 — Style Bank & Creative Synthesis
**Copying and repetition are forbidden.** References in `sdk/style_bank/` are style studies (principles, never
templates). `python3 -m mograph.pro originality edit.json` audits every spec. The auto-director picks forms from the
meaning, using pure glow typography as the backbone. Subtitles come in 4 styles and auto-hide under lower thirds.
The layout guard keeps titles off the forehead. Fonts can be paired freely. See `sdk/style_bank/STYLE_BANK_PLAYBOOK.md`
and `sdk/USER_TASTE_GUIDE.md`.

## What's inside
| Path | Contents |
|---|---|
| `sdk/mograph/` | v5–v13 engine (vector scenes, typography, widgets, footage, tracking, audio, QA) |
| `sdk/mograph/v14/` | v14 "Studio Depth" footage engine: physics, vector 3D type, MODNet matte, glass/light compositor, subtitles |
| `sdk/mograph/v14/{remix,flow_cut,craftlayers,selftest}.py`, `sdk/mograph/{varstroke,autotrace,puppet_arap,shatter3d}.py` | **v15.1** Craft engines (bar-grid music remix, morph cuts, ARAP puppet, shape morph, shatter, tapered strokes, Oklab look match) — `python3 -m mograph.v14 selftest` |
| `sdk/mograph/aefx/` | **v16 AE-FX**: AE keyframes (speed/influence), 351 AE text animators (range/wiggly selectors, Persian-aware), 352 Premiere-style in/out/fx motion presets, deep_glow, path_blur, `"fx"` stack on any layer, measured catalogue + `suggest` — `python3 -m mograph.aefx selftest` · guide `sdk/AEFX_GUIDE.md` |
| `sdk/mograph/motion/` | **v18 Motion Kit**: glossary resolver (Persian/English → keys), unified easing (cubic-bezier / AE speed-influence / spring / steps + graph editor), retime (slow/fast motion, speed ramp, freeze, reverse, optical-flow in-betweens, audio remap), Saber-style light (51 presets, blade/path/shape/text/alpha cores, glow, flicker, smoke/fluid/energy distortion, lightning), rubber-hose characters (animation principles, on twos) and Preston-Blair lip sync — `python3 -m mograph.motion selftest` · guide `sdk/MOTION_GUIDE.md` |
| `sdk/mograph/pro/` | **v19 Pro Editor**: colour looks (10) + `.cube` LUTs + skin protect + grain/halation/letterbox · B-roll layer (cutaway / PiP / background replace / split screen / chroma key, 12 transitions, Ken Burns) · spec linter · parallel resumable render · captions SRT/VTT/ASS · EDL · chapters · thumbnail · reformat 1:1/4:5/16:9 · doctor (restore after reset in seconds) — `python3 -m mograph.pro selftest` · guide `sdk/PRO_EDITOR_GUIDE.md` |
| `sdk/mograph/{models_hub,vad,v22}.py`, `sdk/mograph/mcp/`, `sdk/mograph/pro/{masks,rtime,enhance,stabilize,cutout}.py` | **v22** Concat-inspired kit — `python3 -m mograph.v22 selftest` · guide `sdk/V22_GUIDE.md` |
| `sdk/mograph/aecomp/` | **v17 AE-Comp**: After-Effects shape-layer engine (trim, repeater, merge, zigzag, twist, round corners, pucker, offset, mattes, parenting, AE keyframes/loopOut/wiggle/controls) + 12 own shape elements + 4 box-free RTL lower thirds + 4 full-frame titles; `{"type": "aecomp", ...}` in v5–13 and v14 — `python3 -m mograph.aecomp selftest` · guide `sdk/AECOMP_GUIDE.md` |
| `sdk/mograph/pbr3d.py` | **v14.6** photoreal 3D: scanned CC0 PBR models rendered by the bundled EffectCraft CLI (HDRI + real shadow) |
| `sdk/mograph/real3d.py`, `sculpt3d.py`, `obj3d.py` | earlier procedural 3D engines (fallback) |
| `sdk/fonts/` | 139 Persian/Latin fonts (YekanBakh, Morabba, Doran, Pelak, Abar, Pinar, Gohar…) |
| `sdk/tests/`, `sdk/examples/`, `sdk/templates/` | test specs, example videos, reference templates |
| `projects/maghale/` | reference edit of a real video (`edit_v14.json`, `edit_v14_3d.json`, `edit_v14_pbr3d.json`) |
| `work/input/` | raw footage + reference inputs |
| `sdk/*.md` | docs — start with `sdk/00_START_HERE_AGENT_BOOTLOADER.md` |

## Quick start
```bash
bash sdk/tools/setup_env.sh                          # pip deps, MODNet, EffectCraft CLI, fonts

# vector / infographic engine (v5–v13)
cd sdk && python3 -m mograph frame tests/v11_showcase.json --t 1.5
python3 -m mograph render examples/demo_spec.json

# photoreal 3D (v14.6)
python3 -m mograph pbr3d-search food
python3 -m mograph frame tests/v146_pbr3d.json --t 2

# talking-head footage engine (v14)
mkdir -p ../projects/maghale/media && cp ../work/input/raw.mp4 ../projects/maghale/media/
python3 -m mograph.v14.track ../projects/maghale/media/raw.mp4      # ~9 min, cached
cd ../projects/maghale && PYTHONPATH=../../sdk python3 -m mograph.v14 frame edit_v14.json --t 1 8 15
bash ../../sdk/tools/render_chunks.sh edit_v14.json 4                # resumable final render
```

## Docs
- `sdk/MOTION_GUIDE.md` — **v18** Motion Kit: glossary, easing, retime, saber, character, lip sync
- `sdk/AECOMP_GUIDE.md` — **v17** AE-Comp: shape elements, lower thirds, comp JSON, measured timing rules
- `sdk/AEFX_GUIDE.md` — **v16** AE-FX: text/motion presets, glow, path blur, fx stacks, preset gallery (`public/aefx/`)
- `CONTINUE_HERE.md` — resume point / changelog v14.2 → v15.1
- `sdk/V15_REVIEW.md` — audit of the v15.0 patch: measured bugs and their fixes
- `sdk/V14_GUIDE.md`, `sdk/V14_3D_GUIDE.md`, `sdk/V14_AUDIT.md`
- `sdk/CRAFT_REPOS_ANALYSIS.md` — evaluation of storytold EffectCraft / VectorCraft / FilmCraft
- `sdk/USER_TASTE_GUIDE.md`, `sdk/SKILL_TOOLBOX.md`, `sdk/TOOLS_INDEX.md`

## Status (tested 2026-10-22 — v21, doctor 71/71 ✓)
- 66/66 modules import · 12 test specs + 4 examples render · v14 footage edit renders (~2 s/frame), QA clean
- pbr3d photoreal objects render standalone and on footage

## Notes
- **Repo kept < 100 MB.** Large binaries are NOT in git; they are downloaded once (sha256-verified, byte-identical)
  by `bash sdk/tools/setup_env.sh` → `python3 -m mograph.fetch_assets`, and also on first use automatically:
  | file | size | source (fallback: release `assets-mirror`) |
  |---|---|---|
  | `sdk/bin/effectcraft-cli` | 75 MB | storytold/effectcraft v0.11.1 release |
  | `sdk/mograph/bin/deep-filter` | 36 MB | Rikorose/DeepFilterNet v0.5.6 release |
  | `sdk/mograph/models/modnet.onnx` | 25 MB | huggingface Xenova/modnet |
  Check: `cd sdk && python3 -m mograph.fetch_assets --check`.
- Old v14.2 deliverables (`mograph_v14_2_sdk.zip`, `maghale_v14_2_final.mp4`, `showcase_v14_2.mp4`) moved to the
  GitHub Release `v14.2-deliverables` → `cd sdk && python3 -m mograph.fetch_assets --deliverables` (→ `work/deliver/`).
- API keys are never stored in the repo (`python3 -m mograph keys …` keeps them outside git).
- `src/` (Hono) only serves the AE-FX / AE-Comp preset gallery: `python3 sdk/tools/build_aefx_gallery.py && npm run build && npx wrangler pages dev dist` → `/aefx/`. Gallery previews (`public/aefx/media/`, ~8 MB) are git-ignored and regenerated on demand.
