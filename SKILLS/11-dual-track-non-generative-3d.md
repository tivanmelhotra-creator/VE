# Dual-Track Non-Generative 3D Reconstruction & Spatial Eyes Pipeline (VE v12)

**Strict Policy:** ZERO generative 3D mesh models (`Hunyuan3D`, `TRELLIS`, `TripoSR`, `Meshy`, `Rodin`). ZERO asset-specific hardcoded coordinates or colors.

## 1. Mandatory Active Image-Gen & Editing Exploitation Rule
An initial reference image is a **dynamic starting point**, never a fixed limit or dead end. Actively pass the reference image to image generation/editing for:
1. **Detail Zoom & Close-up Extraction:** Macro close-ups of distant facade, joint, or character details.
2. **Hidden Angles & Multi-View Synthesis:** Back, side, top, or full turnaround views preserving form & materials (including flat zero-perspective orthographics).
3. **Texture & PBR Map Generation:** Clean seamless/tileable albedo plates from which mathematically accurate `Normal`, `Roughness`, and `Height` maps are derived in Python/Blender (`pbr_synth.py`) on real mesh UVs.
4. **Editing, Isolation & Expansion:** Removing occluders, isolating sub-assemblies, or adding harmonious elements.

## 2. Mandatory "Spatial Eyes" Protocol: Math-Coordinate Blueprint (`.md`) + Sub-1s Stills & 5s Motion Preview Clip Audit
1. **Mathematical & Coordinate Spatial Blueprint (`blueprints/blueprint_<asset>.md`):** Before coding geometry (and updated on every revision), write exact global axes, origin, `Z = 0` datum, bounding box `(W × D × H)`, parametric formulas, per-layer exact element counts, `X/Y/Z` coordinate bounds, and flush contact/clearance equations. Validate via `validate_math_blueprint_md()`.
2. **Sub-1s Rapid Viewport Stills (`capture_rapid_viewport_shots`) + 5-Second Motion Preview MP4 Clips (`capture_rapid_motion_preview_mp4`):**
   - Capture rapid `samples=1, max_bounces=1` viewport stills after every geometry edit.
   - For ANY animated sequence, render a **5–6s motion preview MP4 clip** via `capture_rapid_motion_preview_mp4()` and **watch it directly via `view_file`** so the agent visually verifies motion, framing, zero-reverse loops, and zero mesh clipping before delivering.

## 3. Mandatory Zero-Interpenetration & Tactile Flat-3D Arrow Rules
- **Zero-Interpenetration Rule (`check_mesh_interpenetration_audit`):** Two solid structures/meshes must **NEVER** pass through or clip into each other—at rest OR at peak animation frames—unless explicitly required as part of the design. Keep bearings bolted to moving ledges and clamp sway/bend amplitudes strictly inside physical clearance.
- **Tactile Flat-3D Architectural Arrows (`TACTILE_FLAT_ARROW_RULES`):**
  1. Always use beveled **Flat-3D extruded architectural slab arrows** (satin-matte PBR casting subtle shadows — NEVER cylindrical/conical neon darts).
  2. **>45° Camera-Facing Legibility:** Orient/animate the broad flat face toward the camera whenever view angle exceeds 45°.
  3. **Zero-Reverse Teleport Loops:** Use `LINEAR` forward travel + `CONSTANT` interpolation off-screen reset so wind/load arrows NEVER fly backwards.
  4. **Full-Span Framing:** Confirm BOTH endpoints of any dimension bar or span sit cleanly inside the active aspect frame.

## 4. Dual-Track Modeling, Urban Context & Turnkey Packed Delivery
- **Track A (Organic):** `80% Base + 20% True 3D Sculpted Details + 100% 3D-Native Shader` (`dual_track_reconstruct.py`).
- **Track B (Architecture / Hard-Surface):** Clean `bmesh` + `Bevel` modular CAD driven by `blueprint_<asset>.md` (never FFD/depth-map displacement).
- **Urban Context:** Free open-source **Gorani** Blender extension (`https://github.com/969flash/gorani-plugin`, GPL-3.0, zero sign-in) at local origin `(0, 0, 0)`.
- **Turnkey Delivery:** Always pack every image texture & audio (`img.pack()` / `snd.pack()`, `0` missing files) into `.blend` + deliver ONE pure 7-bit ASCII `CRLF` interactive `RUN_RENDER.bat` (`Preview` 540p Workbench vs `Final` Cycles/Eevee → `720p / 1080p / Custom`).

## 5. Mandatory Layer-by-Layer Audit + Permanent Blocking Blind 6-Zone Critic & Safety Auditor
Approving solely from the combined full-scene view is **strictly forbidden**. Isolate each semantic layer (`build_layer_audit_checklist`), verify exact counts & placement, check zero interpenetration, and loop fresh unbiased Blind 6-Zone Critic + Safety Auditor subagents (`build_blind_critic_prompt`) until explicit **`PASS`**.
