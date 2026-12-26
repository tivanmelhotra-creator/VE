# VE — read this first. It replaces every other "start here" file.

## Step 0 — ask the user before any work
Ask clearly (with plain-language explanations and `(Recommended)` / `(پیشنهادی)` tags):
1. **Render Target:**
   - Cloud / agent sandbox → Three.js (`--engine three`)
   - Windows PC → Native Blender 5.2 LTS (`--engine blender`, delivered as a turnkey ZIP or standalone modular Blender suite)
2. **Aspect Ratio & Resolution (All First-Class — Zero Artificial Restrictions):**
   - `16:9` Widescreen (`[1920, 1080]` or `[1280, 720]`) — YouTube / explainer standard
   - `9:16` Vertical (`[1080, 1920]`) — Reels / Shorts
   - `1:1` Square (`[1080, 1080]`)
Write the answers to `film.json` → `meta.engine` and `meta.size`. Never switch engine later without asking.

## Full Blender 5.2 Freedom (Zero Artificial Restrictions)
When `meta.engine == "blender"`, you have **100% access to native Blender capabilities** inside `world.py` / `scene.py`:
- **Real Animations Unlocked:** Use `keyframe_insert`, **Shape Keys** (e.g. Euler-Bernoulli beam deflection), **Modifiers** (Array, Boolean, Displace, Bevel, Solidify), **Drivers**, **Armatures**, **Geometry Nodes**, **Rigid Body Physics**, and procedural `bmesh` micro-geometry freely. Never fake physics or motion with static boxes or 2D hacks.
- **Cross-Version Safety:** Keep `bpy.app.version` checks strictly inside `sdk/mograph/blender/compat.py` (never in `world.py`), so projects run identically on headless Linux Blender 3.4 and Windows Blender 5.2+ LTS (with automatic OptiX / OpenImageDenoiser on Blender 4.0+).

## Mandatory 2-Phase Photorealism Craft Loop (Read `SKILLS/09-blender-photorealism-craft.md`, `SKILLS/10-rigging-deform-cinema.md`!)
Never rush or dump an entire complex scene in one blind pass. Build **one hero asset at a time** (Foundation/Structure → Envelope/Walls → Openings → Roof/Details) using this exact 2-phase discipline:
1. **Phase A — Vision-to-Parametric-Blueprint (`projects/<id>/blueprints/blueprint_<asset>.md`):**
   - Before writing a single line of 3D code, inspect the reference image and all 4-view orthographic layers.
   - Extract exact dimensions, ratios, bay/window coordinates `(X, Y, Z)`, floor/material sequences, and sampled RGB palettes into `blueprint_<asset>.md` so "memory becomes eyes" and proportions never drift.
2. **Phase B — Autonomous 2K Reference-Matched PBR (`image_gen`) + 2×2 Visual Self-Critique Loop:**
   - **Never settle for 512px or mismatched textures:** Whenever an asset-pack texture is low-resolution or does not match the reference material (brick, plaster, roof tiles, fractured concrete, rebar, soil), **autonomously** feed the reference image into your image generation tool (`2K`, `1:1`, flat top-down orthographic, even shadowless lighting) to synthesize an exact-match seamless Albedo, then derive pixel-locked 2K `Normal`, `Height`, and clamped-matte `Roughness` maps. Do not wait for user permission to fix bad textures.
   - **Kill the Toy-Maquette Look:** Use `L.pbr_material_4map(...)` (4-map 2K PBR + Macro Weathering Noise + Physical `ShaderNodeAmbientOcclusion` crevice darkening + `MapRange` matte roughness clamp + `img.pack()`) on a continuous `Z = 0` studio cyclorama with 1-Key-Dominant Sun lighting (`AgX - Medium High Contrast`).
   - **2×2 Wide + Macro Close-Up Audit Loop:** Render BOTH a **Wide** shot AND a **Macro Close-Up** shot, stitch a 2×2 comparison sheet against the reference, inspect it visually, fix every discrepancy, and repeat until zero noticeable flaws remain before presenting the asset to the user.

## The workflow for 3D explainers
1. `PYTHONPATH=sdk python3 -m mograph.film new <id> --engine blender` (or `--engine three`)
2. Fill `beats` and `subs` from narration.         `SKILLS/01-story.md`
3. Author `blueprints/blueprint_<asset>.md` & build assets step-by-step. `SKILLS/09-blender-photorealism-craft.md`, `SKILLS/10-rigging-deform-cinema.md`, `SKILLS/02-blocks.md`
4. Give each beat clean, calm shot choreography.   `SKILLS/03-shots.md`
5. Add real Blender keyframes, Shape Keys, or `cues` so something always moves purposefully. `SKILLS/04-motion.md`
6. `PYTHONPATH=sdk python3 -m mograph.film doctor projects/<id>` — fix every error using its `fix` text.
7. Render 2×2 Wide + Macro Close-Up sheets & contact sheets — inspect every tile; `SKILLS/05-review.md`
   If the user gave reference images: put them in `projects/<id>/assets/refs/` and run your visual self-critique loop (plus `ref-points`/`match-refs`/`film skeleton`) until every asset genuinely matches its reference. Do not call an asset done before that.
8. Draft render → user approval → full render / Windows Blender ZIP. `SKILLS/06-render.md`

**Lost at any step?** `PYTHONPATH=sdk python3 -m mograph.film next projects/<id>` prints the one next action.

## Finding tools & visual taste
- Never open `sdk/TOOLS_INDEX.md` in full. Search it via: `PYTHONPATH=sdk python3 -m mograph.tools find "<query>"`
- Visual DNA & taste laws: `docs/TASTE.md`
- Broadcast Blender Photorealism Playbook: `SKILLS/09-blender-photorealism-craft.md`, `SKILLS/10-rigging-deform-cinema.md`
- Talking-head / 2D footage editing: see `AGENT_INDEX.md`

## Editable vs locked paths
- **You may edit:** `projects/<id>/film.json`, `projects/<id>/timing.json`, `projects/<id>/world.py`, `projects/<id>/scene.py`, `projects/<id>/blueprints/`, `projects/<id>/assets/`
- **You may not edit:** `sdk/**` (unless the user explicitly asks for an engine task: `SKILLS/07-engine.md`)

## Hard rules
- Never rush: quality beats speed. Inspect every asset in BOTH wide and close-up views before showing the user.
- Never raise a `ve_doctor` limit or skip a level to get a pass.
- Never write "done" with doctor errors or `SKIPPED` levels. Report them honestly.
- If the same doctor error survives 3 attempts, stop and show the user the finding.
- **No legacy examples / first-principles bar:** `projects/` intentionally contains no old demo projects so agents never anchor on early-version samples.
- Never copy content from `projects/_template` or treat `sdk/tests/fixtures/` as a visual quality ceiling; build every project from first principles to full production cinema/engineering quality.
