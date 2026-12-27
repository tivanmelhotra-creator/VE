---
name: 3d-lookdev-ruleset
description: Universal non-generative 3D modeling, lookdev, rigging, and cinematic animation ruleset (v2.5.0) for ANY subject in Blender 5.x, Three.js, and WebGL. Enforces Pre-Flight latest Blender 5.x (bpy via uv + Python 3.13) check, Blender 5.3 Pro Kit (Light Linking rim accent, BSDF Dispersion/Thin Wall/Anisotropic, native Bloom Compositor, parametric SDF Cutaway with Threshold=0, bmesh directional beams, multi-frame NDC safe-area camera framing & asset QA), zero generative 3D meshes, Dual-Track Modeling, Active Image-Gen & Editing Exploitation, Mandatory Math-Coordinate Spatial Blueprint (.md), sub-1s rapid viewport stills + 5s motion preview MP4 clip audits, Mandatory Zero-Interpenetration / No-Clipping Rule, Tactile Flat-3D Architectural Arrows, Mandatory Layer-by-Layer Audit, Gorani urban context, self-contained packed .blend + interactive Preview/Final/Resolution RUN_RENDER.bat delivery, bidirectional SemVer sync with VE/user_skills/, and blocking Blind 6-Zone Critic + Safety Auditor loop until PASS. Use for any 3D modeling, rigging, or lookdev task (ساخت صحنه سه بعدی، لوک‌دو، ریگ‌بندی و انیمیت).
---
# Universal Non-Generative 3D Modeling, Lookdev, Rigging & Cinema Ruleset
**Skill Version:** `2.5.0`

## Pre-Flight 1: Bidirectional SemVer Sync (`VE/user_skills/manifest.json`)
When working with the `VE` repository, compare this version (`2.5.0`) against `VE/user_skills/manifest.json`:
- If `repo_version > installed_version`: sync the newer rules from `VE/user_skills/3d-lookdev-ruleset/SKILL.md`.
- If `installed_version > repo_version`: keep the newer installed rules (never downgrade) and sync them back to `VE/user_skills/` when updating the repository.
- If equal: proceed directly.

## Pre-Flight 2: Latest Blender 5.x (`bpy` via `uv` + Python 3.13)
Before modeling, verify that Blender 5.x (`bpy`) is available in a Python 3.13 virtual environment (`bl_env`):
- If missing or older than 5.x, install the latest PyPI `bpy` package in a Python 3.13 environment using `uv` (`bl_env`) so Blender 5.3+ features (AgX, Principled BSDF v2, OIDN, native SDF Geometry Nodes) are active.
- Fall back to system Blender only if installing `bpy` is unavailable; if neither is available, inform the user. End-users who only open and render delivered `.blend` files on their own PC only need standard GUI Blender.

Build ANY 3D subject — **humans, animals, cars, phones, watches, furniture, machinery, or architecture** — to **90–100% visual fidelity** and **cinematic, physically grounded realism** using **100% non-generative 3D modeling** (strictly ZERO generative 3D mesh models like Hunyuan3D, TRELLIS, TripoSR, Meshy, or Rodin) and **zero character/asset hardcoding**. Local PC is strictly for final rendering — execute all modeling, cleanup, and lookdev autonomously.

## 0. Mandatory Active Exploitation of Image-Gen & Editing Models (BEFORE Modeling!)

**Core Principle:** An initial reference image is a **dynamic starting point**, never a fixed constraint or dead end. Actively pass the existing image as a reference into `image_gen` / image editing across all 4 operational uses:
1. **Detail Zoom & Close-up Extraction:** Macro close-ups of distant facade textures, structural joints, or character details.
2. **Hidden Angles & Multi-View Synthesis:** Back, side, top, or full turnaround views preserving consistent form and materials (including flat orthographics for measurement).
3. **Texture & PBR Map Generation:** Clean seamless/tileable albedo plates + mathematically derived `Normal`, `Roughness`, `Height`, and `Mask` maps on real mesh UVs.
4. **Editing, Isolation & Expansion:** Remove occluders, isolate sub-assemblies, or apply harmonious structural edits.
5. **90–100% Visual Fidelity + 10% Scientific / Anatomical / Safety Discretion:** Match silhouette, proportions, details, and palette to 90–100%; reserve up to 10% discretion solely to fix physical, mechanical, or architectural safety impossibilities (e.g., unguarded drop-offs, blocked pool/roof entry openings).

## 1. Mandatory "Spatial Eyes" Protocol: Math-Coordinate Blueprint (`.md`) + Sub-1s Stills & 5s Motion Clip Audit

NEVER model or animate blind. Operate with a continuous vision system before and during every edit:
1. **Mathematical & Coordinate Spatial Blueprint (`blueprints/blueprint_<asset>.md`):** Write global axes, origin, `Z = 0` datum, bounding box, parametric formulas, per-layer exact element counts, `X/Y/Z` coordinate bounds, and flush contact/clearance equations before coding and update on every revision.
2. **Sub-1-Second Viewport Stills + 5-Second Motion Preview MP4 Clips:**
   - Capture sub-1-second (`~0.5–0.9s/shot`, `samples=1`, `max_bounces=1`, `360×640` or `240×426`) viewport stills inside a single Blender session after every geometry edit.
   - For ANY animated sequence (sway, sliding, wind/load loops, camera moves), render a **5–6 second motion preview MP4 clip** (~18 rapid frames muxed via `ffmpeg`) and **watch it via `view_file`** to catch mesh clipping, detached bearings, framing crops, or backwards-moving loops before delivering.

## 2. Blender 5.3 Pro Kit: Lookdev, Parametric SDF Cutaway, Precision Assembly & Multi-Frame QA

Use `VE/sdk/mograph/blender/blender53_pro_kit.py` standards in every Blender 5.3+ production:
- **Lookdev 5.3:** Apply `Principled BSDF` `Transmission Dispersion` + `Coat` on thick acrylic/water, `Thin Wall` on window glass, and `Anisotropic + Coat` on brushed steel/bearings. Use surgical Cycles **Light Linking** with a gentle angled rim key (~650W, never bright front fill) on arrows/focus parts so matte colors stay rich and background concrete stays untouched. In Blender 5.3 Compositor, use socket-based `Glare` (`Type='Bloom'`) and filter `ColorBalance` inputs by `inp.type == 'RGBA'`.
- **Parametric SDF Cutaways:** For animated structural/product cutaways, use single-object Geometry Nodes (`MeshToSDFGrid` -> `SDFGridBoolean(DIFFERENCE)` -> `SDFGridFillet` -> `GridToMesh` with **`Threshold = 0.0`**) and keyframe `CombineXYZ` directly inside the node tree.
- **Precision Assembly Math & Multi-Frame QA:** Use `bmesh` directional beams (never Euler-rotated cylinders) for angled struts, call `transform_apply(scale=True)` immediately inside build loops, verify world-space bounds and joint contacts (`verify_world_bounds`, `verify_joint_contact`), run multi-frame NDC safe-area camera framing checks (`audit_camera_framing_range`), and verify zero unapplied scales/missing materials/unpacked textures (`audit_asset_qa`).

## 3. Mandatory Zero-Interpenetration Rule & Collision-Free Tactile Flat-3D Architectural Arrows (PERMANENT)

- **Zero-Interpenetration / No-Clipping Rule:** Two solid structures or meshes must **NEVER** pass through or clip into each other — at rest OR at peak animation frames — unless explicitly required as part of the design (e.g., intentional cutaway/demolition). Keep bearings/anchors bolted to moving ledges and clamp sway/bend amplitudes strictly inside physical clearance.
- **Flat-3D Extruded Slab Arrows ONLY:** Always build engineering/force arrows as **beveled Flat-3D extruded architectural slabs** (satin-matte painted/anodized PBR casting subtle real shadows — NEVER cylindrical/conical neon darts or prismatic wedges).
- **Zero Arrow-to-Arrow & Overlay Collision (MANDATORY):** Two arrows — or an arrow and a highlight ring, dimension bar, or structural ledge — must **NEVER** collide, cross through each other, or clip into one another at any frame (rest or peak motion). Whenever orthogonal or adjacent vectors act near the same joint (e.g., a vertical load arrow + a horizontal sliding arrow), enforce an explicit physical air gap (`>= 1.5x` arrowhead width across the full animated travel range), stagger them onto separate depth lanes or opposite sides of the joint, or use distinct complementary shapes (such as curved arcs or bracket offsets) so silhouettes remain 100% separated and legible.
- **>45° Camera-Angle Legibility:** Whenever the camera orbits >45° off a flat arrow's broad face, orient/animate the arrow's broad face toward the active camera so its silhouette never disappears edge-on.
- **Zero-Reverse Teleport Loops:** On looping wind, flow, or load arrows, use `LINEAR` forward travel + `CONSTANT` interpolation off-screen reset so arrows NEVER fly backwards.
- **Full-Span Framing:** Whenever showing a dimension bar or force vector across a span, confirm BOTH endpoints sit cleanly inside the active camera aspect frame.

## 4. Dual-Track Modeling, Rigging, Urban Context & Mandatory Turnkey Delivery

- **Track A (Organic):** `80% Base + 20% True 3D Sculpted Details + 100% 3D-Native Shader` (zero 2D photo projection).
- **Track B (Hard-Surface / Architecture):** Modular `bmesh` + `Bevel` CAD from `blueprint_<asset>.md` (never FFD/depth-map displacement).
- **Real Urban Context:** Seamless `Z = 0` Shadow-Catcher for studio explainers, OR free open-source **Gorani** Blender extension (`969flash/gorani-plugin`, GPL-3.0, zero sign-in) for real surrounding city context at `(0, 0, 0)`.
- **Mandatory 2-Part Turnkey Delivery (ZERO Missing Files!):**
  1. **100% Self-Contained `.blend`:** Pack every external image texture and sound (`img.pack()` / `snd.pack()`) and assert `0` missing/unpacked files before saving.
  2. **ONE Pure 7-bit ASCII `CRLF` Interactive `RUN_RENDER.bat`** (native `bpy`+`numpy`, VSE H.264/AAC MP4, live ETA):
     - **Step 1:** `[1] Preview` (fast `BLENDER_WORKBENCH` Studio/Material preview at `540p`, no Cycles/Eevee prompt) vs `[2] Final`.
     - **Step 2 (if Final):** `[1] Cycles` (GPU OptiX/CUDA + OIDN) vs `[2] Eevee` (`BLENDER_EEVEE_NEXT` / `BLENDER_EEVEE`).
     - **Step 3 (if Final):** `[1] 720p`, `[2] 1080p`, or `[3] Custom` (Width × Height).
     - **2-Pass GPU Optimization (MANDATORY):** Never stall the GPU by rendering 3D Scene + VSE HUD overlays + H.264 encode frame-by-frame in one loop. **Pass 1:** Render the pure 3D `Scene` to an image sequence with `scene.render.use_persistent_data = True` so geometry/textures stay resident in VRAM (keeping GPU utilization at 85–99%). **Pass 2:** Fast decoupled VSE/FFmpeg pass compositing HUD overlays + narration audio into the final H.264/AAC MP4 (using hardware NVENC when available).

## 5. MANDATORY Layer-by-Layer Audit + PERMANENT BLOCKING Blind 6-Zone Critic & Safety Gate

Approving solely from the combined full-scene view is **STRICTLY FORBIDDEN**. Loop autonomously until explicit **`PASS`**:
1. **Layer-by-Layer Audit:** Isolate each semantic layer (`Columns`, `Windows`, `Concrete_Shell`, `Pool`, `Guardrails`), verify exact element counts against `blueprint_<asset>.md`, and verify placement, alignment, and zero interpenetration.
2. **Blind 6-Zone Vision-Diff Critic (ZERO Hint Lists!) + Architectural Safety Auditor (10% Scientific Correction):** Sweep all 6 zones + 4 safety checks until explicit **`PASS`**.

## Dedicated Blocking Subagent: Motion & Collision Auditor (MANDATORY for All Animated Scenes)
Before delivering any animated `.blend` or video, spawn or execute a dedicated **Motion & Collision Auditor** whose sole responsibility is auditing animation smoothness and zero mesh/arrow interpenetration:
1. **Deterministic BVH & Clearance Gate:** Run `audit_animation_collisions_and_smoothness` across start, mid, peak-sway, and end frames to verify `0` solid-to-solid mesh overlaps (e.g., pool concrete slabs never clipping into tower walls) and `0` arrow-to-arrow or arrow-to-overlay clearance violations.
2. **Visual Motion Clip Gate:** Render a rapid 5–6 second motion preview MP4 covering every animated beat and inspect it via `view_file` to confirm smooth, jitter-free, non-reversing motion and zero clipping.
3. **Blocking Rule:** Any detected collision, arrow overlap, or animation snap is an automatic `FAIL` — fix geometry/clearance/keyframes and re-run until `PASS`.

## Cinematic Camera, Real Sky, VSE Single-Tonemap & Dynamic Camera-Facing Arrows (v2.5.0)
1. **Shot-Sheet Choreography (Before Keyframing):** Define `Claim / Moving Part / Fixed Datum Reference / Focal Target` per shot. Reveal the hero subject on Frame 1, use `BEZIER` with `AUTO_CLAMPED` handles, and add subtle fixed datum reference lines (`FX_Datum`) whenever demonstrating relative structural motion.
2. **Zero Double Tone-Mapping in VSE:** Always enforce `Master_Edit.view_settings.view_transform = 'Standard'` (`enforce_vse_single_tonemap`) so an already AgX/Filmic tone-mapped 3D scene is never washed out into foggy low contrast.
3. **3D-to-2D Camera-Projected HUD:** Project HUD leader dots/lines per frame using `world_to_camera_view` and scale all overlays by `width / 1080` so cards stay anchored to moving 3D parts and never clip at 720p or 1080p.
4. **Real Physical Sky Backdrop:** Use Blender 5.3's physical `ShaderNodeTexSky` (`MULTIPLE_SCATTERING` / `NISHITA`, calibrated strength ~`0.045`) + soft procedural clouds (`setup_real_nishita_sky_backdrop`) instead of flat gray fog or synthetic 3-stop gradients.
5. **Dynamic Camera-Facing Flat-3D Arrows (`LOCKED_TRACK`):** Attach `apply_camera_facing_flat_arrow` (`LOCK_X` along force shaft, `TRACK_NEGATIVE_Y` toward camera) to every Flat-3D arrow so broad faces stay 100% camera-facing throughout camera orbits without skewing or turning edge-on.


## v2.4.1 Mandatory 8-Angle Holistic Material/Glass/Contrast Regression Audit
- Never approve from 1–2 front shots or develop tunnel vision on a single fix. Always inspect an 8-angle contact sheet via `view_file` checking: (1) window & railing glass sky Fresnel readability in Cycles & EEVEE, (2) AgX S-curve color contrast & directional sun-to-sky shadow ratio, (3) pool/water vibrancy, (4) 360° real HDRI/sky & horizon continuity (`clip_end >= 15000m`), (5) flush ground/plinth contact, (6) Gorani/OSM urban context with architectural facade detail & zero sightline blocks, (7) zero BVH mesh/arrow collisions, and (8) `.blend` saved with 3D `Scene` active.

## v2.4.1 Permanent Lookdev & Adversarial Regression Standards
1. **Smart Sourcing Matrix:** Prefer real photographed 32-bit CC0 Poly Haven Pure Sky HDRIs and verified CC0 PBR/botanical libraries over stitched fake skies or crude procedural props. **STRICTLY FORBIDDEN:** toy faceted icosphere trees, flat untextured green grass polygons, or cheap repeating-grid city boxes.
2. **Mandatory Ground Datum:** Always include a grounded, textured architectural floor/plaza extending to the horizon (`clip_end >= 15000m`) flush under the hero plinth — never expose an empty void/blue lower sky hemisphere.
3. **Continuous Spatial Eyes:** Capture screenshots at every meaningful edit + 5–6s motion preview MP4 clips for animations + mandatory 8-angle Holistic Audit sheet before delivery.
4. **Dedicated Adversarial Cross-Effect & Eye-Comfort Critic:** Whenever ANY parameter changes, relentlessly audit ALL coupled properties for side effects (vanishing glass, washed-out shadows, suffocating low contrast, unnatural context props, sky seams, buried plinths) and push until lighting, contrast, glass, sky, and ground feel crisp, breathable, and comfortable to the human eye.
5. **Viewport Parity:** Save `.blend` with 3D `Scene` active, Camera view ready, and `VIEW_3D` `use_scene_world = True` / `use_scene_lights = True` so real sky & sun appear immediately even in Material Preview mode.

## v2.4.1 3-Tier Real Urban Context Matrix & Natural Daylight Calibration
1. **Tier 1 — Real Photogrammetry (`Helsinki Kalasatama 3D Mesh`, Zenodo, CC BY 4.0):** ~6 GB OBJ, 30M polygons, 50× 8K PNG textures (commercial with attribution). *4 GB VRAM Rule (GTX 1650):* Crop to ~250m hero tile, Decimate distant geometry, and downscale textures to 2K–4K before GPU rendering.
2. **Tier 2 — Real LoD2/LoD3 Textured Cities (`TU Delft 3D Open Cities Portal`, 34 global datasets):** Vichy (LoD3 textured roofs / 879 buildings), Brussels (LoD2), Berlin, Adelaide (+terrain), Boston (+terrain). Lightweight & GPU-friendly; verify per-city license before commercial use.
3. **Tier 3 — Global Modular Urban Library (`Overture Maps` + `Poly Haven CC0` + `Gorani`):** Overture Maps (2B+ global building footprints, roads, land use; CDLA Permissive 2.0 / ODbL) paired with instanced real CC0 Poly Haven 3D trees, cars, street props, PBR textures & 360° HDRIs (never low-poly icosphere trees or flat green blobs).
4. **Natural Daylight & Neutral Glass Calibration:** Keep `AgX` balanced (`None`/`Base Contrast`, no stacked S-curves or gamma crushes) with open skylight shadow fill (`Lighting-Ray Sky Fill ~0.75–0.85` vs `Sun ~4.8–5.5`, soft `angle ~2°`), and use neutral dielectric glass (`Metallic = 0.0`, neutral tint, natural Fresnel `Alpha ~0.20..0.68`) so shadows never crush pitch-black and windows never turn fake blue.
## v2.5.0 Permanent Urban Asset Library, Commercial Licensing & Asset Normalization Standards
1. **Verified Commercial Urban Asset Library (`VE_Urban_Asset_Library`):** Always maintain `LICENSES/asset_manifest.csv` and `LICENSES/THIRD_PARTY_CREDITS.md` for every external asset. Approve only verified `MIT`, `CC0 1.0`, and `CC BY 4.0` (with exact creator attribution) assets; **strictly exclude** `GPL-3.0` copyleft code, unclear/non-commercial audio, and any AI-generated 3D meshes (e.g., `mint.gg` cars).
2. **Poly Haven Multi-Variant Local-Origin Vertex Baking:** Multi-variant Poly Haven `.blend` files offset variants along X/Y — ALWAYS load 1 variant per prototype, exclude preview spheres (e.g., `grass_medium_01_geometry_nodes`), and bake `(-center_x, -center_y, -min_z)` directly into mesh vertices before collection instancing so plants never float or spill outside planters.
3. **Meshopt GLB & MakeHuman Binary Cast Pipeline:** For `EXT_meshopt_compression` GLBs (`pedrosoandre/carros`, `neon-zenith`), decompress to plain glTF 2.0 via Node `@gltf-transform/core` + `meshoptimizer` before `bpy.ops.import_scene.gltf()`, bake `matrix_world` before removing parent empties, normalize forward `+Y` with `(X=0, Y=0, min_Z=0)`. For crowds (`3DSceneRenderer`), decode MakeHuman `CC0 1.0` `LOD 1` (~4–6k tris) from `cast.bin.gz` with soles grounded at `Z=0`.
4. **Blender 5.3.1 Physical Sky API & GTX 1650 (4 GB VRAM) Budget:** `ShaderNodeTexSky.sky_type = "NISHITA"` was replaced by `"MULTIPLE_SCATTERING"` in Blender 5.3.1 — always resolve `sky_type` dynamically against `bl_rna.properties["sky_type"].enum_items` and calibrate background `Strength ~0.08`, `exposure ~-0.35` under `AgX` to prevent sky blow-out. Keep urban scenes under 2 GB VRAM via collection instancing, `LOD 1` assets, and 1K–2K PBR maps.
