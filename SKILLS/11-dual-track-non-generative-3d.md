# Dual-Track Non-Generative 3D Reconstruction & Spatial Eyes Pipeline (VE v11)

**Strict Policy:** ZERO generative 3D mesh models (`Hunyuan3D`, `TRELLIS`, `TripoSR`, `Meshy`, `Rodin`). ZERO asset-specific hardcoded coordinates or colors.

## 1. Mandatory Active Image-Gen & Editing Exploitation Rule
An initial reference image is a **dynamic starting point**, never a fixed limit or dead end. Stopping or blindly guessing when a reference is distant, single-angle, cluttered, or missing textures is a process failure. Actively pass the reference image to image generation/editing for:
1. **Detail Zoom & Close-up Extraction:** Macro close-ups of distant facade, joint, or character details.
2. **Hidden Angles & Multi-View Synthesis:** Back, side, top, or full turnaround views preserving form & materials (including flat zero-perspective orthographics).
3. **Texture & PBR Map Generation:** Clean seamless/tileable albedo plates from which mathematically accurate `Normal`, `Roughness`, and `Height` maps are derived in Python/Blender (`pbr_synth.py`) on real mesh UVs.
4. **Editing, Isolation & Expansion:** Removing occluders, isolating sub-assemblies, or adding harmonious elements.

## 2. Mandatory "Spatial Eyes" Protocol: Math-Coordinate Blueprint (`.md`) + 1-Second Rapid Viewport Screenshots
1. **Mathematical & Coordinate Spatial Blueprint (`blueprints/blueprint_<asset>.md`):** Before coding geometry (and updated on every revision), write exact global axes, origin, `Z = 0` datum, bounding box `(W × D × H)`, parametric floor/bay/thickness formulas, per-layer exact element counts, `X/Y/Z` coordinate bounds, and flush contact/clearance equations. Validate via `validate_math_blueprint_md()`.
2. **1-Second Rapid Viewport Preview Screenshots (`capture_rapid_viewport_shots`):** NEVER wait for full Cycles renders while modeling. Capture `640×360`, `samples=2`, `max_bounces=1`, `diffuse_bounces=1`, `glossy_bounces=0`, `JPEG` preview shots inside a **single Blender session** (~`1.0–1.2s/shot` — **10 multi-angle or isolated-layer shots in ~11 seconds**), inspect immediately after every edit, and lock geometry before full Cycles lookdev renders.

## 3. Dual-Track Modeling (`Track A` Organic + `Track B` Hard-Surface Modular CAD)
- **Track A — Organic & Character Sculpting (`dual_track_reconstruct.py`):**
  - **Stage 1 (80% Base):** Auto 4-view extraction → Earless CC0 base mesh → Piecewise-Z landmark alignment → 3-stage symmetric 4-view FFD → **Orbital-Gated** band-pass `Depth Anything V2` ONNX + photometric normal relief + Taubin smoothing.
  - **Stage 2 (20% Complementary True 3D Details):** Orbital socket carve + sculpted eyelids + mouth crease + **Y-Z oriented VoxelRemesh modular ears**.
  - **Stage 3 (100% 3D-Native Procedural Shader):** Auto-sampled clay/skin palette + Cycles `ShaderNodeAmbientOcclusion` + 3D spatial blush (**ZERO 2D photo projection**).
- **Track B — Hard-Surface & Architectural Modular CAD:**
  - **NEVER apply organic FFD or Depth-Map displacement to sharp-edged architecture/machinery.**
  - Build clean modular `bmesh` + `Bevel` assemblies directly from `blueprint_<asset>.md` + isolated orthos + 4-map PBR.
- **Real-World Urban Site Context (`Gorani` Blender Extension):** Use the free open-source **Gorani** Blender extension (`https://github.com/969flash/gorani-plugin`, GPL-3.0, zero sign-in in Blender) when real surrounding city context is needed at local origin `(0, 0, 0)`.

## 4. Mandatory Layer-by-Layer Audit + Permanent Blocking Blind 6-Zone Critic & Safety Auditor
Approving a 3D model solely from the combined full-scene view is **strictly forbidden**. Loop autonomously until explicit **`PASS`**:
1. **Layer Isolation:** Capture 1-second isolated viewport screenshots of each semantic layer (`Columns`, `Windows`, `Concrete_Shell`, `Pool`, `Guardrails`, `Louvers`, etc.) individually without scene clutter.
2. **Count & Inventory Verification:** Match exact per-layer element counts via `build_layer_audit_checklist()` against `blueprint_<asset>.md` and reference (zero extra, duplicate, or missing items).
3. **Placement & Alignment Check:** Verify every object sits in the right layer and aligns cleanly in X/Y/Z elevation, grid axes, and adjacent-layer contact.
4. **Blind 6-Zone Critic + Architectural Safety Auditor:** Spawn fresh unbiased Critic subagents with **ZERO hint lists** using `build_blind_critic_prompt()` across all 6 zones + 4 safety checks until explicit **`PASS`**.
