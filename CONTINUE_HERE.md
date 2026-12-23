> **Historical notes.** The Section 7 cleanup removed the example projects (`projects/maghale`, `projects/structural`),
> `sdk/examples`, `sdk/templates`, the legacy v3 folders and the committed footage in `work/input`. Older text below
> may still name them; start from `AGENTS.md`.

> **3D explainers: see [/AGENTS.md](/AGENTS.md)**

# CONTINUE_HERE — v34 toonface field fixes (branch feat/v33-toonface-engine → PR to main)
- spring-free tracking: zero-phase One-Euro in facetrack.py (0-frame lag)
- decalrig: whole-shape part split (no cut brows/eyes), eye-brow group affine, max_aniso, binary far-side visibility
- guide: sdk/V33_EXPRESSION_RIG_GUIDE.md §v34 · QA: `cd sdk && python3 -m mograph.motion.toonface.kit.selftest` (8/8)
- deps: `pip install pycairo` (needed by redesign/sheetlib ingest)

---
# CONTINUE_HERE — v25 HUMAN LINE ART (branch feat/v25-human-lineart) on top of v22

## Restore after a sandbox reset (the sandbox resets to the GitHub v22 copy!)
1. restore the latest ProjectBackup tar (it contains branch feat/v25-human-lineart + all commits)
2. `bash sdk/tools/restore_human.sh`   (~40 s: moderngl, pycairo, libEGL, MakeHuman CC0 assets → ~/.cache)
3. read `sdk/V25_HUMAN_GUIDE.md`;  QA: `cd sdk && python3 -m mograph.human sheet --out /tmp/sheet.png`

## v25 status
- mograph/human: assets · body · poses · regions · garments · lineart · folds · character · clip · layer · CLI
- v14 layer `human_lineart` registered in pro/bridge.py
- next: stylised face kit, one-line mode, more motions (sit-down transition, turn), hand simplification

---
# CONTINUE_HERE — VE v22 Concat-inspired kit (on top of v21 Style Bank) — resume point after any sandbox reset

## Restore in 1 command (replaces the old 3-step / 9-minute restore)
```bash
cd sdk && python3 -m mograph.pro doctor --fix   # deps, binaries, fonts, media copy, tracking cache
                                                                 # from work/input/raw.mp4.v14pack (seconds), v22 models
                                                                 # → ~/.cache/mograph_models (outside git), 81 tests
```
Then read `AGENT_INDEX.md` (request → file → key).

## v22.1 — field-report fixes (see sdk/V22_GUIDE.md "v22.1")
- Haar fallback anatomy from the matte silhouette · anchor-aware guard (chest titles no longer jump over the head) ·
  subtitles auto-hide under any layer at y ≥ 72 % · matte median3 + wide blurs + blendLinear (≈ 670 → 480 ms/frame) ·
  `auto-edit --cuts auto` keeps background music continuous (mograph/musicbed.py) · `pro lint` spatial collisions ·
  `pro render --profile web|social` (≈ 52 % / 41 % of master size)
- v22 selftest 15/15 → doctor 86 tests

## v22 — Concat-inspired kit — see sdk/V22_GUIDE.md   (repo stays < 100 MB: models in ~/.cache/mograph_models)
- `python3 -m mograph.v22 selftest` → 10/10 (masks, rtime, enhance, stabilize, cutout, vad, rvm, local_tts, mcp, hub)
- MCP server `python3 -m mograph.mcp` (15 tools, warm Renderer) · RVM matte `source.matte_engine:"rvm"` (≈ 5× faster
  prep) · offline Persian voice `voice.provider:"local"` · VAD snapping (`mograph.vad`) · `pro enhance` tiled
  Real-ESRGAN (+ broll/source `enhance`) · `source.stabilize` range-aware · `pro cutout` (+ broll `cutout`) · SDF
  masks broll `mask` + mode `split_diag` · rational time in `pro render`.
- models: `python3 -m mograph.models_hub --list` (rvm, esrgan, u2netp, silero_vad, piper_fa; opt-in isnet, gyro)
- next ideas: words.json generator (faster-whisper + VAD) as a CLI, enhance on b-roll VIDEO (frame cache), MCP
  `ve_render` (background job + progress), stabilize QA metric in `v14 qa`

## v21 — Style Bank & Creative Synthesis (SUPREME LAW: no copying, no repetition)
- `sdk/style_bank/` — 3 reference sheets (ref_01 pure glow typo + dual nodes · ref_02 state flip + split stage ·
  ref_03 multi-creator diversity), `catalog.json` (principles / when / synthesis / forbidden_texts), playbook
  `STYLE_BANK_PLAYBOOK.md`. CLI: `python3 -m mograph.pro style-bank --sync|--list|--sheet`. Add a reference = drop the
  file in `references/` + `--sync`, then fill in the analysis.
- **Originality guard** `mograph/style_bank.py`: `python3 -m mograph.pro originality edit.json` (exit 2 = copied
  reference text / reference pixels / cloned spec; 1 = fixed rotation, monotony, legacy widget ×2, pure-typo < 55 %,
  grid repeat). Also inside `v14 qa`. Selftest 3/3 in doctor.
- Guides rewritten: `sdk/USER_TASTE_GUIDE.md` (6 Core Creative Laws), `V14_GUIDE.md` §1 Inspiration-Driven workflow,
  §3 primitives (tracked_tag/disc/halo/frame_box = legacy, ≤1/video), `AGENT_INDEX.md`, DNA laws harmonised.
- Engine: director = semantic (`choose_beat_treatment`, `compare_sides`, per-video `style_seed`; ROTATION removed;
  `--legacy-showcase` for the old cycle) · subs `style` minimal_clean (default) / soft_scrim / glass_matte /
  jelly_crescent + auto-hide under lower thirds & chest heroes · guard protects forehead + hair crown, high head →
  side-shift / shrink · stage grid default 0 · follow 0.18 default for titles/boxes/halo (`"track": true`) ·
  `font_lock` off (`meta.font_lock` to restore) · `three3d.check_mesh_overlap` (concepts ≥ 1.4 apart) · qa collision
  check · lint `group` key (one composition = one idea).
- 9 maghale clones → `sdk/tests/legacy_maghale/` (regression fixtures, never templates). `projects/maghale/` keeps
  `edit_v14.json` only.
- Verification: `sdk/tests/v21_creative_synthesis_test.json` (lint ✓ · qa ✓ · originality ✓ · subtitles during lower
  third = 0 frames · high-head title ≥ 78 px above the hair crown) + `sdk/tests/v21_creative_synthesis_sheet.jpg`.

## v20.1 — animation INSIDE 3D objects (mograph/three_anim.py) — see sdk/V14_3D_GUIDE.md §00.1
- `object_3d` + `"three_model":"hourglass_3d","anim":"hourglass_loop","flips_at":["w:…"]` (pour → flip → pour), `laptop_open`,
  `assemble`, `explode_at` on any model.  Test edit: sdk/tests/legacy_maghale/edit_v20_anim.json (archived regression fixture — NOT a template).  LOOK: `python3 -m mograph three3d-anim-sheet`
- v20 = mograph/three3d.py (procedural Three.js engine, review report V20_PR_REVIEW.md)
- next ideas: more stateful models (pen click-extend, trophy shine sweep), motion blur on the flip, sand grain sparkle

## v19 — Pro Editor (mograph/pro) — see sdk/PRO_EDITOR_GUIDE.md
- colour: `grade.look` (10 looks) / `grade.lut` (.cube) / wb / lift_gamma_gain / protect_skin / grain / halation /
  sharpen / letterbox  (pro/color.py, wired in v14/compositor.py: plate LUT + final finish)
- `{"type": "broll"}` full / pip / behind / split_top / split_bottom, 12 transitions, ken burns, chroma key, own grade
  (pro/broll.py, registered via v14/layers.PREPARE + DRAW)
- saber blade on tracked points: `start_anchor` / `end_anchor` / `start_offset` / `end_offset` / `angle` / `length`
- time anchors: plain numbers & `"e:"` = edited (mapped through retime, fixes the v18 "hex/na vanish" bug),
  `"s:"` = raw screen seconds, `"src:"` = seconds in the source file
- tools: `pro lint` · `pro timeline` · `pro render -j 2` (parallel, resumable, frame-exact) · `pro captions` · `pro edl`
  · `pro chapters` · `pro thumbnail` · `pro reformat --to 1:1` · `pro platform` · `pro looks` · `pro lut-export`
- test edit: sdk/tests/legacy_maghale/edit_v19_pro.json (archived regression fixture — NOT a template) (QA clean, lint clean)
- merged: the other agent's v18.1 omni-polish patch (retime numeric anchors, subtitle 3.4 s cap, halo/frame_box edge
  guards, character-vs-subtitle guard, qa keys) — all 9 maghale edits QA clean + lint clean (pbr3d obj_tooth edge fixed)
- next ideas: lip sync from audio only (whisper word timings), character rigs from user PNG parts (puppet_arap),
  QA for optical-flow ghosting, Saber shared-noise speed-up

---
# (older) v14 Studio Depth notes

## Restore in 3 commands
```bash
bash sdk/tools/setup_env.sh                       # pip deps + libegl + MODNet model
mkdir -p projects/maghale/media && cp work/input/raw.mp4 projects/maghale/media/raw.mp4
cd sdk && nohup python3 -u -m mograph.v14.track ../projects/maghale/media/raw.mp4 > /tmp/prep.log 2>&1 &   # ~9 min, cache
```
Then: `cd projects/maghale && PYTHONPATH=sdk python3 -m mograph.v14 frame edit_v14.json --t 1 3.6 8 12 15`

## Layout
- `sdk/` = mograph SDK (v13.9 + user font pack: 139 fonts, incl. YekanBakh, Morabba, Pelak, Doran, Abar, Pinar, Gohar…)
- `sdk/mograph/v14/` = NEW engine: `physics.py` `glyphs.py` (vector 3D type) `track.py` (MODNet + zero-lag pose)
  `compositor.py` (depth sandwich, true glass, light wrap/spill, bloom) `layers.py` `subs.py` `__main__.py` (CLI)
- `projects/maghale/edit_v14.json` = the edit of the user's raw video (words.json = transcript, edited time 16.02 s)
- `work/input/` = raw.mp4, ref_novadent.mp4, brief_v14.md (the user's inputs)

## v18 — Motion Kit (mograph/motion) — see sdk/MOTION_GUIDE.md
- FIRST after any reset: `cd sdk && python3 -m mograph.motion selftest` → 10/10 (glossary, easing, retime, flow, saber,
  saber_time, lipsync, character, bridges).  Also aefx 9/9 · aecomp 13/13 · v14 9/9 still pass.
- user's brief = sdk/mograph/motion/glossary.yaml (5 concepts) — `python3 -m mograph.motion resolve "…"` maps words → keys
- reference: Video Copilot Saber 1.0.40 (parameter list + 52 preset names read from the plugin binary; NOT in repo;
  rar password redacted, needs 7zz ≥ 21).  Our saber.py is an own implementation of that parameter set.
- tests: sdk/tests/v18_motion.json (v5 scene) · sdk/tests/legacy_maghale/edit_v18_retime.json (archived regression fixture — NOT a template) (v14 retime)
- next: saber on tracked hands (anchor hand_r → blade start/end), viseme from audio only (no transcript),
  more rigs (cutout from user PNG parts via puppet_arap), retime in v5 footage element

## v17 — AE-Comp (mograph/aecomp) — see sdk/AECOMP_GUIDE.md
- FIRST after any reset: `cd sdk && python3 -m mograph.aecomp selftest` → 12/12 (keyframes, ellipse, trim, fill, merge,
  merge_line, repeater, trim_anim, matte, generators, lower3rds, titles)
- spec: `{"type": "aecomp", "gen": NAME}` / `{"type": "aecomp", "lower_third": STYLE, "title", "role"}` / `{"type": "aecomp", "title_style": STYLE, "hero", "kicker"}` / `{"comp": json}`
  in v5–13 scenes (elements registry) and v14 (layers.DRAW).  Test: `python3 -m mograph frame tests/v17_aecomp.json --t 1`
- LOOK: `python3 -m mograph.aecomp sheet` · `lt-sheet --title …` · `title-sheet --title …` · gallery tab shape/lower_third (`tools/build_aefx_gallery.py --only aecomp`)
- dev only (reference packs NOT in repo; re-download to ~/.cache/ve/refs if needed, password redacted):
  `pip install py_aep shapely` → `tools/import_aep.py x.aep -o x.json` → `tools/validate_aecomp.py x.json preview.mp4 --sheet s.jpg`
  RAR5 needs 7-Zip ≥ 21: `curl -sL -o 7z.tar.xz https://github.com/ip7z/7zip/releases/download/24.08/7z2408-linux-x64.tar.xz
  && tar xf 7z.tar.xz 7zz` → `./7zz x -p<REDACTED> pack.rar`  (apt p7zip/unrar-free FAIL on RAR5)
  whole pack: `tools/batch_validate_aecomp.py <NM_Library_Shapes_AE> -o /tmp/b.jsonl` (resumable) → `--report /tmp/b.jsonl`
- fixed with the batch (v17.1): Repeater + operators below (Trim on every copy; Explosions_49 F3 0.21→0.97), exact
  Merge Paths outline (shapely), content("…").prop expression refs (Arcs_43 0.25→0.79), Twist strongest at centre
- measured numbers: `sdk/mograph/aecomp/presets/aecomp_stats.json`
- fidelity v17.1 (all 452 elements, numbers only): `sdk/tests/aecomp_validation_report.txt` → F3 median 0.916,
  397/452 ≥ 0.6; weakest = Slides 0.68, Blow_Ups 0.82 (see "worst" list there for the next fixes)
- next: AE effects on shape layers (turbulent displace / radial wipe), text animators on imported comps, more
  generators per category (titles from Titles Factory study: per-char delay, venetian blinds, minimax "outspace")

## v16 — AE-FX (mograph/aefx) — see sdk/AEFX_GUIDE.md
- FIRST after any reset: `cd sdk && python3 -m mograph.aefx selftest` → 10/10 (keyframes, prproj fit, libraries, selector,
  textanim, cursive, deepglow, pathblur, bridge)
- presets: aefx/presets/{motion_presets,text_presets,catalog}.json + CATALOG.md (measured).  Pick with
  `python3 -m mograph.aefx suggest …` / `sheet …`; apply with `"fx": [{"motion": KEY}]`, `"preset": KEY` (v14 titles),
  `post.aefx`, `source.cut_presets`.  Demo spec: sdk/tests/v16_aefx.json
- gallery: `python3 sdk/tools/build_aefx_gallery.py` → public/aefx/index.html (media git-ignored)
- ⚠ sandbox RAM: v14.track (MediaPipe+MODNet) takes ~55 % RAM → do NOT run builds/renders in parallel with it.

## v15.1 — Craft-Omni (audited merge of the v15.0 patch) — see sdk/V15_REVIEW.md + sdk/V14_GUIDE.md "v15.1 additions"
- FIRST after any reset: `cd sdk && python3 -m mograph.v14 selftest` → 10/10 pass (multiband, remix, ARAP, morph, Oklab,
  decontam, path text, varstroke, selectors)
- new spec keys: source.morph_cuts · grade.match · post.decontaminate · post.glass.fresnel · audio.multiband ·
  audio.music.file (bar-grid remix) · "selectors" on text layers · field bezier_path
- new layers: shatter_text · puppet_sticker · morph_shape · vegas_comet · god_rays   (v14/craftlayers.py, layers.py)
- visual test: sdk/tests/legacy_maghale/edit_v15_craft.json (archived regression fixture — NOT a template) (QA clean)

## v14.8 — Studio Optical & Auto-Director — see sdk/V14_GUIDE.md "v14.8 additions"
- refractive glass (compositor._glass_optics) · 180° shutter motion blur (v14/motionblur.py) · bokeh dust (v14/bokeh.py,
  layer `ambient_bokeh` or post.bokeh_dust) · AUTO EDIT: `cd projects/maghale && PYTHONPATH=../../sdk python3 -m mograph.v14 auto-edit words.json media/raw.mp4 -o edit_auto.json`
- generated example: sdk/tests/legacy_maghale/edit_auto.json (archived regression fixture — NOT a template) (QA clean) · patch: ve_v14_8.patch (repo root)

## v14.6 — pbr3d (PHOTOREAL scanned PBR 3D via bundled EffectCraft CLI) — see sdk/V14_3D_GUIDE.md §0 + sdk/CRAFT_REPOS_ANALYSIS.md
- `sdk/bin/effectcraft-cli`, `sdk/mograph/bin/deep-filter`, `sdk/mograph/models/modnet.onnx` are NOT in git (repo < 100 MB) →
  `setup_env.sh` / `python3 -m mograph.fetch_assets` downloads them (also auto on first use). v14.2 zip/mp4 → release `v14.2-deliverables`. Models: sdk/mograph/pbr_assets/models/
- test: `cd sdk && python3 -m mograph frame tests/v146_pbr3d.json --t 2` · footage test: sdk/tests/legacy_maghale/edit_v14_pbr3d.json (archived regression fixture — NOT a template)
- demo: work/renders/demo_pbr3d_v14_6.mp4 · compare: work/renders/3d_compare_v14_6.jpg
- cache lives in ~/.cache/mograph_pbr3d (NEVER /tmp: tmpfs = RAM)

## v14.5 — real3d (true 3D textured models: soda_can, pizza_slice, growth_card) — see sdk/V14_3D_GUIDE.md §0
- reference: work/input/three_objects/ref.jpg · demo: work/renders/demo_real3d_green.mp4 (render script: sdk/tools/real3d_demo.py)

## v14.4 — 3D merged from the v13.9 3D branch + rewritten
- obj3d.py (extruded sprite / multiview), sculpt3d.py (+zraster numba z-buffer, MATERIALS, extrude, validate,
  fit_pose, comparison_sheet), sculpts/dental_implant.json, v14/object3d.py (`object_3d` layer)
- CLI: turntable3d · sculpt-check · sculpt-compare · img2mesh.   Guide: sdk/V14_3D_GUIDE.md
- test edit: sdk/tests/legacy_maghale/edit_v14_3d.json (archived regression fixture — NOT a template) (main edit_v14.json untouched)

## v14.3
- DeepFilterNet3 denoise default (chmod +x sdk/mograph/bin/deep-filter after restore)
- ring monotonic spin-in; halo = 2 discs above head, text inside bright disc (center/arc), VFX
- docs: USER_TASTE_GUIDE.md, SKILL_TOOLBOX.md, SKILL_DEV_LOOP.md, TOOLS_INDEX.md (tools/build_tools_index.py)

## v14.2 — automatic editor brains — automatic editor brains
- denoise.py (RNNoise models in sdk/mograph/models/rnnoise, QC-tuned), palette.py (colours designed from the
  footage), stage.py (layout guard + scrim/grid/light), ring_fit (40 % coverage + facing fade), band_fit (disc),
  Doran font lock + 1.12 stretch, subtitle smart-merge, QA face-coverage check.  See sdk/V14_GUIDE.md §6.

## Status
- [x] physics, glyphs (tested: arcs, cylinder, extrude, mixed-font markup, non-1000-upem fonts fixed)
- [x] track, compositor, layers, subs, CLI — first frames render (~2 s/frame)
- [x] Doran theme, lockup, nested hept glass, tracked_tag on shoulders, env light, ink-aware gaps
- [x] audio.py (voice EDL + event SFX + lofi bed, −14 LUFS)
- [x] qa.py
- [ ] final render + before/after split showcase
- [x] docs V14_GUIDE.md, V14_AUDIT.md, bootloader updated
- render: `cd projects/maghale && bash ../../sdk/tools/render_chunks.sh edit_v14.json 4` (resumable; chunks in out/chunks)
