---
name: arch-3d-lookdev-pipeline
description: Broadcast-grade non-generative architectural & structural 3D explainer pipeline (v2.0.0) for Blender 5.2+ and Three.js (including Persian requests like ویدیو سه بعدی معماری، پروژه معماری با three.js یا بلندر، ساخت رفرنس تصویری معماری، ساخت انیمیشن سازه). Enforces Pre-Flight Gates, Active Image-Gen & Editing Exploitation, Mandatory Math-Coordinate Spatial Blueprint (.md), sub-1s viewport stills + 5s motion preview MP4 clip audits, Mandatory Zero-Interpenetration / No-Clipping Rule, Tactile Flat-3D Architectural Arrows, Mandatory Layer-by-Layer Audit, Dual-Track Modeling, Gorani urban context, Permanent Blocking Blind 6-Zone Critic + Safety Auditor loop until PASS, self-contained packed .blend + interactive Preview/Final/Resolution RUN_RENDER.bat delivery, bidirectional SemVer skill sync with VE/user_skills/, and plain-language (پیشنهادی)/(Recommended) options.
---
# Arch 3D Lookdev & Production Pipeline (Broadcast Edition — Unrestricted Non-Generative Blender 5.2+)
**Skill Version:** `2.0.0`

## Pre-Flight: Bidirectional SemVer Sync with `VE` Repo (`VE/user_skills/`)
Whenever working with the `VE` repo (`tivanmelhotra-creator/VE`), check `VE/user_skills/manifest.json` (and `VE/user_skills/arch-3d-lookdev-pipeline/SKILL.md`) against this skill's `Skill Version` (`2.0.0`):
- **If `repo_version > installed_version`:** Update the installed skill from `VE/user_skills/arch-3d-lookdev-pipeline/SKILL.md` before starting so older users automatically receive the latest rules.
- **If `installed_version > repo_version`:** **NEVER downgrade** the installed skill! Keep the newer installed skill active and flag/sync the newer version back into `VE/user_skills/` when updating the repo.
- **If `installed_version == repo_version`:** In sync — proceed directly.

Turn an architectural or structural narration, script, or client brief into a **photorealistic, broadcast-grade, organically animated** 3D engineering explainer video using **100% non-generative 3D modeling** (strictly ZERO generative 3D mesh models like Hunyuan3D, TRELLIS, TripoSR, Meshy, or Rodin). Local PC is strictly for final rendering — execute all modeling, cleanup, and lookdev autonomously.

## Core Rules

1. **MANDATORY Pre-Flight Story-Driven Multi-Subject Asset & Settings Checklist Gate:**
   - Decompose into a **Distinct 3D Subject Registry** with **Same-Identity Transformation Continuity**.
   - **Ground Continuity & Real-World Urban Context:** Seamless `Z = 0` Shadow-Catcher (`dof.use_dof = False`, `42mm–65mm` lenses) for minimalist studio explainers, OR free open-source **Gorani** Blender extension (`969flash/gorani-plugin`, GPL-3.0, zero sign-in) for real surrounding city context at `(0, 0, 0)`.
   - Present user choices in plain language with `(پیشنهادی)` / `(Recommended)`.

2. **MANDATORY Active Exploitation of Image-Gen & Editing Models:**
   - Never stop or guess blindly when a reference is distant, single-angle, cluttered, or missing textures. Actively feed the reference back into `image_gen`/editing for: (1) Detail Zoom/Close-up Extraction, (2) Hidden Angles/Multi-View Synthesis, (3) Seamless Texture & PBR Map Generation, and (4) Editing, Isolation & Expansion.

3. **MANDATORY "Spatial Eyes" Protocol: Math-Coordinate Blueprint (`.md`) + Sub-1s Stills & 5s Motion Preview Clip Audit:**
   - **Math-Coordinate Blueprint (`blueprints/blueprint_<asset>.md`):** Write global axes, origin, `Z = 0` datum, bounding box, parametric formulas, per-layer exact element counts, `X/Y/Z` coordinate bounds, and flush contact/clearance equations before coding.
   - **Sub-1s Stills + 5s Motion Preview MP4 Clips:** Capture sub-1s (`~0.5–0.9s/shot`, `samples=1`, `max_bounces=1`) viewport stills after every edit AND render a **5–6s motion preview MP4 clip** (~18 rapid frames via `ffmpeg`) of animated sequences to **watch via `view_file`** — catching mesh clipping, detached bearings, framing crops, or backwards-moving loops before delivering.

4. **MANDATORY Zero-Interpenetration Rule & Tactile Flat-3D Architectural Arrows (PERMANENT):**
   - **Zero-Interpenetration / No-Clipping Rule:** Two solid structures or meshes must **NEVER** pass through or clip into each other — at rest OR at peak animation frames — unless explicitly required as part of the design. Keep bearings bolted to moving ledges and clamp bend/sway amplitudes strictly within physical clearance.
   - **Flat-3D Extruded Slab Arrows ONLY:** Build force/engineering arrows as **beveled Flat-3D extruded architectural slabs** (satin-matte painted/anodized PBR casting subtle real shadows — NEVER cylindrical/conical neon darts).
   - **>45° Camera-Angle Legibility:** Whenever camera angle exceeds 45° off a flat arrow's broad face, orient/animate the arrow toward the camera so it never flattens into a thin line.
   - **Zero-Reverse Teleport Loops:** Use `LINEAR` forward travel + `CONSTANT` interpolation off-screen reset so wind/load arrows NEVER fly backwards.
   - **Full-Span Framing:** Confirm BOTH endpoints of any dimension bar or force span sit cleanly inside the active aspect frame.

5. **Dual-Track Modeling, Semantic Layering & Collision-Free Structural Rigging:**
   - Organize geometry into clean semantic collections matching `blueprint_<asset>.md`.
   - **Track B (Architecture):** Modular `bmesh` + `Bevel` CAD (never FFD/depth-map displacement).
   - **Track A (Terrain, Pits & Characters):** Subdivided `Displace`/sculpt; `80% Base + 20% Sculpted + 100% 3D-Native Shader`.

6. **MANDATORY Layer-by-Layer Audit + PERMANENT BLOCKING Blind 6-Zone Critic & Safety Gate (Loop Until `PASS`!):**
   - Approving solely from the full combined scene view is **STRICTLY FORBIDDEN**. Isolate each semantic layer (`Columns`, `Windows`, `Concrete_Shell`, `Pool`, `Guardrails`), verify exact counts, alignment, and zero interpenetration against `blueprint_<asset>.md`, then run unbiased Blind 6-Zone Critic (ZERO hint lists) + Architectural Safety Auditor (10% scientific correction — e.g., symmetric pool/roof access openings) until explicit **`PASS`**.

7. **Zero-Dependency Turnkey Windows Delivery (Packed `.blend` + Interactive `RUN_RENDER.bat`):**
   - **100% Self-Contained `.blend`:** Pack every external image texture and sound (`img.pack()` / `snd.pack()`) and assert `0` missing/unpacked files before saving.
   - **ONE Pure 7-bit ASCII `CRLF` Interactive `RUN_RENDER.bat`** (native `bpy`+`numpy`, VSE H.264/AAC MP4, live ETA):
     - **Step 1:** `[1] Preview` (fast `BLENDER_WORKBENCH` Studio/Material preview at `540p`, no Cycles/Eevee prompt) vs `[2] Final`.
     - **Step 2 (if Final):** `[1] Cycles` (GPU OptiX/CUDA + OIDN) vs `[2] Eevee` (`BLENDER_EEVEE_NEXT` / `BLENDER_EEVEE`).
     - **Step 3 (if Final):** `[1] 720p`, `[2] 1080p`, or `[3] Custom` (Width × Height).
