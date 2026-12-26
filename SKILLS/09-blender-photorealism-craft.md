# 09 — Broadcast Blender Photorealism & Craft Playbook


## 0. Universal Reference Intelligence & 90/10 Fidelity Rule (Any 3D Subject)
- Applies to **any** 3D subject (human, animal, vehicle/car, product, watch, furniture, or architecture). The agent itself decides whether the given image(s) suffice — never guess hidden sides or internal mechanics.
- **Autonomous Multi-Tool Decomposition:** Use **web search** to verify real anatomy or internal parts, and **image generation** anchored to the input image to create **orthographic turnarounds**, **exploded-view part breakdowns**, and **close-up part sheets** whenever needed.
- **90–100% Fidelity + 10% Scientific Discretion:** Replicate the reference 90–100% faithfully; use up to 10% discretion solely to correct anatomical, physical, or architectural impossibilities in the reference.

This playbook captures every hard-won engineering & lookdev discipline required so a fresh agent with zero prior session context immediately produces photographic, reference-faithful 3D architectural and structural explainers in Blender 5.2 LTS.

## 1. Zero-Rush Asset-by-Asset Discipline
Real buildings are constructed stage-by-stage (foundation → structural frame → masonry/walls → openings → roof & trim), never dumped in one messy pass.
- Decompose the film into distinct hero assets (`01_house`, `02_stacked_overload`, `03_rebar_beam`, `04_foundation`, `05_skyscraper_40f`, ...).
- Complete **Phase A + Phase B** for **one asset at a time** and get user sign-off before moving to the next asset.

## 2. Phase A — Vision-to-Parametric-Blueprint (`blueprints/blueprint_<asset>.md`)
Never write 3D geometry directly from a quick glance at a picture. Before coding:
1. Inspect the master hero reference AND all orthographic / layer views (`01_ortho_views.png`, `layers/*_4views.png`).
2. Write `projects/<id>/blueprints/blueprint_<asset>.md` locking:
   - Exact outer dimensions `(W, D, H)` and aspect ratios in meters (`Z = 0.0` ground plane).
   - Exact coordinates `(X, Y, Z)` for every bay, window, door, structural column, stirrup, corner quoin, cornice, or cutaway opening.
   - Exact floor-by-floor material sequence (e.g., `B, P, B, B, B, P...`) and structural counts (e.g., `18` non-uniform shear stirrups, `4` bottom tension bars, `2` top hooked bars).
   - Exact PBR texture stems, `uv_scale` matched to real-world unit size (e.g., European brick = `22.5 cm × 7.5 cm`), and roughness clamp ranges.
   - Animation mechanism (Shape Keys, per-story containers, Rigid Bodies, Modifiers).

## 3. Phase B — Autonomous 2K Reference-Matched PBR Texture Upgrade
Existing pack textures cropped from 2×2 sheets are often only `512×512` and look smooth, flat, or mismatched in close-ups.
- **Proactive Rule (No User Permission Needed):** Whenever a texture is `< 1024 px` or visually diverges from the reference (wrong brick/mortar, smooth plaster, wrong roof tile curve, missing aggregate pebbles inside a concrete cutaway):
  1. Copy the reference image into a non-internal project folder (e.g. `projects/<id>/assets/refs/`) and feed it directly into your image generation tool (`image_size="2K"`, `aspect_ratio="1:1"`).
  2. Prompt for a **flat straight-on orthographic, seamless tileable PBR Albedo map** with **completely even diffuse lighting, zero directional shadows, zero perspective distortion, no borders or labels**.
  3. Cleanly patch any tiny corner watermark before tiling.
  4. Deterministically derive pixel-locked **2048×2048** `_height.png`, `_normal.png` (wrap-around seamless OpenGL tangent-space normal map), and calibrated `_roughness.png` directly from the 2K Albedo so mortar joints, aggregate pebbles, and rebar ribs align 100% pixel-for-pixel.
- **Shader Recipe (`L.pbr_material_4map`):** Always wire:
  - 4-map PBR (`Albedo + Roughness MapRange + NormalMap + Height/Bump`),
  - **Macro Weathering Noise** (`Object` coords, `Scale=0.24`, `Detail=7.0`) multiplied into `Base Color` (`Fac=0.12–0.18`),
  - **Physical Ambient Occlusion** (`ShaderNodeAmbientOcclusion`, `samples=8`, `Distance=1.25 m`, `Fac=0.42–0.58`) multiplied into `Base Color` to darken crevices, window reveals, and cornice undersides,
  - **Clamped Matte Roughness (`MapRange`)**: soil `[0.88–0.98]`, concrete/brick/plaster `[0.76–0.95]`, gunmetal rebar `[0.24–0.40]` (`metallic=0.85+`),
  - **`img.pack()`** on every texture so Windows `.blend` bundles are 100% self-contained.

## 4. Real-Scale Geometry, Grounding & Lighting
- **Real `Z = 0` Ground-Plane Continuity:** Above-ground buildings sit flush on a seamless curved studio cyclorama at `Z = 0.0` (never floating, never perched on a tabletop dirt-cake pedestal). Subterranean foundations/soil live strictly below `Z = 0` and appear only in dedicated cutaway beats.
- **1-Key-Dominant Studio Lighting:** Keep world ambient low (`Strength = 0.18–0.25`) while keeping camera backdrop bright via `ShaderNodeLightPath -> Is Camera Ray`. Use one dominant upper-left Key Sun (`energy = 4.5–5.5`, `angle = 1.6°–2.2°`) + subtle cool Fill Area light (`<= 25%` of key), with **AgX `Medium High Contrast`**.
- **True 3D Micro-Geometry:** Build real recessed window openings, oak sash frames + mullions, limestone corner quoins + projecting floor cornices, overlapping 3D roof tiles, chipped cutaway rims, fractured polyhedral rubble (displaced icospheres, never cubes), and flush fine jagged shear cracks (never glued flat black boxes). Zero Z-fighting (stop intersecting side walls at `hd - wall_t`).

## 5. Full Native Blender 5.2 Animation Freedom
Use Blender's real animation tools inside `world.py` / `scene.py`:
- **Shape Keys:** Synchronized Euler-Bernoulli parabolic deflection (`Deflected` Shape Key) across concrete body, fractured core, tension cracks, and rebar cage.
- **Hierarchical Keyframes:** Individual story containers (`Stack_Story_01` .. `Stack_Story_40`) animated with crisp easing, overshoot, and structural crack reveal.
- **Modifiers, Geometry Nodes & Rigid Bodies:** Real construction sweeps, cutaway booleans, TMD pendulum oscillation, wind streamlines, and structural fracture.
- **Cross-Version Compat:** Keep any `bpy.app.version` checks inside `sdk/mograph/blender/compat.py` (never in `world.py`).

## 6. Autonomous 2×2 Wide + Macro Close-Up Visual Self-Critique Loop
Never judge a tall or detailed 3D asset from a single distant wide shot! Before showing ANY asset to the user:
1. Render **BOTH** a **Wide** establishing shot matching the reference angle AND a **Macro Close-Up** shot inspecting materials, corners, cracks, rebar, or rubble.
2. Stitch a **2×2 comparison sheet** (Top-Left: Reference Wide, Top-Right: Ours Wide, Bottom-Left: Reference Zoom Crop, Bottom-Right: Ours Macro Close-Up).
3. Visually inspect the 2×2 sheet via your image viewer. List every remaining discrepancy (missing quoins, wrong brick scale, dull rebar specular, framing crop, flat edges).
4. Fix all defects in code/textures and re-render until BOTH wide and close-up panels pass your own strict inspection. Only then present the 2×2 sheet to the user for sign-off.
