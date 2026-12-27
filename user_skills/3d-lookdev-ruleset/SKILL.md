---
name: 3d-lookdev-ruleset
description: Universal non-generative 3D modeling, lookdev, rigging, and cinematic animation ruleset (v2.1.0) for ANY subject in Blender 5.x, Three.js, and WebGL. Enforces Pre-Flight latest Blender (bpy via uv + Python 3.13) auto-bootstrap, zero generative 3D meshes, Dual-Track Modeling, Active Image-Gen & Editing Exploitation, Mandatory Math-Coordinate Spatial Blueprint (.md), sub-1s rapid viewport stills + 5s motion preview MP4 clip audits, Mandatory Zero-Interpenetration / No-Clipping Rule, Tactile Flat-3D Architectural Arrows, Mandatory Layer-by-Layer Audit, Gorani urban context, self-contained packed .blend + interactive Preview/Final/Resolution RUN_RENDER.bat delivery, bidirectional SemVer sync with VE/user_skills/, and blocking Blind 6-Zone Critic + Safety Auditor loop until PASS. Use for any 3D modeling, rigging, or lookdev task (ساخت صحنه سه بعدی، لوک‌دو، ریگ‌بندی و انیمیت).
---
# Universal Non-Generative 3D Modeling, Lookdev, Rigging & Cinema Ruleset
**Skill Version:** `2.1.0`

## Pre-Flight 1: Bidirectional SemVer Sync (`VE/user_skills/manifest.json`)
When working with the `VE` repository, compare this version (`2.1.0`) against `VE/user_skills/manifest.json`:
- If `repo_version > installed_version`: sync the newer rules from `VE/user_skills/3d-lookdev-ruleset/SKILL.md`.
- If `installed_version > repo_version`: keep the newer installed rules (never downgrade) and sync them back to `VE/user_skills/` when updating the repository.
- If equal: proceed directly.

## Pre-Flight 2: Latest Blender (`bpy` 5.x via `uv` + Python 3.13) Auto-Bootstrap
NEVER settle for missing or outdated Blender (e.g., 3.x) in a workspace. Before modeling:
1. Check if a modern `bpy` 5.x virtual environment (e.g., `bl_env/bin/python -c "import bpy; print(bpy.app.version_string)"`) already exists in the workspace.
2. If missing or older than 5.x, automatically provision the latest official PyPI `bpy` wheel using `uv` + Python 3.13:
   - Install `uv` if absent (Linux/macOS or Windows PowerShell official installer).
   - Run `uv venv -p 3.13 bl_env && uv pip install -p bl_env bpy` (no compiling, takes ~25s, gives latest Blender 5.3+ with AgX, Principled BSDF v2, and OIDN).
   - Verify with `bl_env/bin/python -c "import bpy; print(bpy.app.version_string)"`.
3. Only fall back to system `blender` if network/install is completely unavailable; if neither exists, inform the user immediately. (Note: For end-users who only open and render delivered `.blend` files on their own PC, standard GUI Blender from blender.org is all they need.)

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

## 2. Mandatory Zero-Interpenetration Rule & Tactile Flat-3D Architectural Arrows (PERMANENT)

- **Zero-Interpenetration / No-Clipping Rule:** Two solid structures or meshes must **NEVER** pass through or clip into each other — at rest OR at peak animation frames — unless explicitly required as part of the design (e.g., intentional cutaway/demolition). Keep bearings/anchors bolted to moving ledges and clamp sway/bend amplitudes strictly inside physical clearance.
- **Flat-3D Extruded Slab Arrows ONLY:** Always build engineering/force arrows as **beveled Flat-3D extruded architectural slabs** (satin-matte painted/anodized PBR casting subtle real shadows — NEVER cylindrical/conical neon darts).
- **>45° Camera-Angle Legibility:** Whenever the camera orbits >45° off a flat arrow's broad face, orient/animate the arrow's broad face toward the active camera so its silhouette never disappears edge-on.
- **Zero-Reverse Teleport Loops:** On looping wind, flow, or load arrows, use `LINEAR` forward travel + `CONSTANT` interpolation off-screen reset so arrows NEVER fly backwards.
- **Full-Span Framing:** Whenever showing a dimension bar or force vector across a span, confirm BOTH endpoints sit cleanly inside the active camera aspect frame.

## 3. Dual-Track Modeling, Rigging, Urban Context & Mandatory Turnkey Delivery

- **Track A (Organic):** `80% Base + 20% True 3D Sculpted Details + 100% 3D-Native Shader` (zero 2D photo projection).
- **Track B (Hard-Surface / Architecture):** Modular `bmesh` + `Bevel` CAD from `blueprint_<asset>.md` (never FFD/depth-map displacement).
- **Real Urban Context:** Seamless `Z = 0` Shadow-Catcher for studio explainers, OR free open-source **Gorani** Blender extension (`969flash/gorani-plugin`, GPL-3.0, zero sign-in) for real surrounding city context at `(0, 0, 0)`.
- **Mandatory 2-Part Turnkey Delivery (ZERO Missing Files!):**
  1. **100% Self-Contained `.blend`:** Pack every external image texture and sound (`img.pack()` / `snd.pack()`) and assert `0` missing/unpacked files before saving.
  2. **ONE Pure 7-bit ASCII `CRLF` Interactive `RUN_RENDER.bat`** (native `bpy`+`numpy`, VSE H.264/AAC MP4, live ETA):
     - **Step 1:** `[1] Preview` (fast `BLENDER_WORKBENCH` Studio/Material preview at `540p`, no Cycles/Eevee prompt) vs `[2] Final`.
     - **Step 2 (if Final):** `[1] Cycles` (GPU OptiX/CUDA + OIDN) vs `[2] Eevee` (`BLENDER_EEVEE_NEXT` / `BLENDER_EEVEE`).
     - **Step 3 (if Final):** `[1] 720p`, `[2] 1080p`, or `[3] Custom` (Width × Height).

## 4. MANDATORY Layer-by-Layer Audit + PERMANENT BLOCKING Blind 6-Zone Critic & Safety Gate

Approving solely from the combined full-scene view is **STRICTLY FORBIDDEN**. Loop autonomously until explicit **`PASS`**:
1. **Layer-by-Layer Audit:** Isolate each semantic layer (`Columns`, `Windows`, `Concrete_Shell`, `Pool`, `Guardrails`), verify exact element counts against `blueprint_<asset>.md`, and verify placement, alignment, and zero interpenetration.
2. **Blind 6-Zone Vision-Diff Critic (ZERO Hint Lists!) + Architectural Safety Auditor (10% Scientific Correction):** Sweep all 6 zones + 4 safety checks until explicit **`PASS`**.
