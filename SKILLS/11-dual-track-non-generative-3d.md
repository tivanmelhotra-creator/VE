# Dual-Track Non-Generative 3D Reconstruction & 2D Image-Gen Deconstruction (VE v8)

**Strict Policy:** ZERO generative 3D mesh models (`Hunyuan3D`, `TRELLIS`, `TripoSR`, `Meshy`, `Rodin`). ZERO asset-specific hardcoded coordinates or colors.

## 1. Active 2D `image_gen` as a 3D Engineering Instrument
Always pass the primary hero reference image as visual input to `image_gen` to produce:
1. **Isolated Single-Part / Single-Building Orthographic Elevations** (zero-perspective Front/Side/Back/Top on white) for pixel-exact measurement & pattern counting.
2. **3–4 View Sub-Assembly Close-Up Turnarounds** for occluded/ambiguous junctions (e.g., acrylic pool bridge + seismic bearings, ear cartilage, hinges) so 3D geometry is never guessed.
3. **Flat Evenly-Lit Material Plates (Albedo):** Seamless material swatches from which mathematically accurate `Normal`, `Roughness`, and `Height` maps are derived in Python/Blender (`pbr_synth.py`) on real mesh UVs. Never rely on 2D `image_gen` for raw UV layouts or raw tangent-space normal maps.

## 2. Track A — Organic & Character Sculpting (`80% Base + 20% Sculpted + 3D-Native Shader`)
Implemented in `sdk/mograph/blender/dual_track_reconstruct.py`:
- **Stage 1 (80% Base):** Auto 4-view extraction (`0°/-90°/180°/+90°`, watermark masked) → Earless CC0 base mesh (flatten realistic base ears flush into skull before FFD!) → Piecewise-Z landmark alignment → 3-stage symmetric 4-view FFD (`6×6×8 → 10×10×12 → 14×14×16`) → **Orbital-Gated** band-pass `Depth Anything V2` ONNX + photometric normal relief + volume-preserving Taubin smoothing.
- **Stage 2 (20% Complementary True 3D Details):** Depth+shading auto-detected orbital sockets (strictly below brow band) → concave socket carve + sculpted closed/open eyelids → mouth crease carve → **Y-Z oriented VoxelRemesh modular ears** (`Helix + Antihelix + Concha + Tragus` flared outward `~30–34°`).
- **Stage 3 (100% 3D-Native Procedural Shader):** Auto-sampled clay/skin palette + Cycles native `ShaderNodeAmbientOcclusion` + 3D spatial blush (**ZERO 2D photo projection on skin/clay**).
- **Abandoned Dead Ends:** Stretching CC0 ears with FFD (double/nested ears); un-gated 4-view 2D photo projection (double eyes & cheek seams); raw camera-ray depth pull.

## 3. Track B — Hard-Surface & Architectural Modular CAD
- **NEVER apply organic FFD or Depth-Map displacement to sharp-edged architecture/machinery.**
- Drive clean `bmesh` + `Bevel` modular assemblies (slabs, columns, repeating facade bays/louvers, physical glass/water with `Transmission + Volume Absorption`) directly from isolated orthographic elevations and verify via `audit_silhouette_iou` + 2×2 Wide/Macro visual inspection.

## 4. Fast 5-Second Preview + Blind 6-Zone Critic + Safety Auditor + Urban Context (`v9`)
- **Fast Visual Feedback (`fast_preview_critic.py`):** During modeling, NEVER work blind waiting 4+ minutes per full Cycles render. Use `apply_fast_preview_settings` (`samples=6, max_bounces=1`) to inspect 4–6 zoomed zone crops in ~5 seconds after every major geometry edit.
- **Permanent Blocking Critic Loop (`while` until `PASS`):** Never deliver with known fixable flaws and never ask the user whether to fix them. Spawn unbiased Vision-Diff subagent(s) with **ZERO hint lists** (no "verify X was fixed" confirmation bias) using `build_blind_critic_prompt()` across all **6 mandatory zones** (Roof & all 4 edges, Pool/Junctions, Front & Corners, Side & Inner Walls, Ground Floor & Inner Return, Plinth/Lighting).
- **Mandatory Architectural Safety & Realism Auditor (10% Scientific Correction):** Walk every walkable roof terrace, pool edge, balcony, stair, and doorway as a real human/engineer; flag unguarded drop-offs, missing guardrails/stairs, or broken structural load paths even if the 2D reference is ambiguous.
- **Real-World Urban Site Context (`Gorani` Blender Extension):** When an architectural scene needs real surrounding city context instead of a minimalist studio sweep, use the free open-source **Gorani** Blender extension (`https://github.com/969flash/gorani-plugin`, GPL-3.0, zero sign-in in Blender, Advanced details open) to import real 3D buildings, roads, terrain, water, trees, and retaining walls at local origin `(0, 0, 0)`.


## Mandatory Active Image-Gen & Editing Exploitation Rule
An initial reference image is a **dynamic starting point**, never a fixed limit or dead end. Stopping or blindly guessing when a reference is distant, single-angle, cluttered, or missing textures is a process failure. Actively pass the reference image to image generation/editing for:
1. **Detail Zoom & Close-up Extraction:** Macro close-ups of distant facade, joint, or character details.
2. **Hidden Angles & Multi-View Synthesis:** Back, side, top, or full turnaround views preserving form & materials.
3. **Texture & PBR Map Generation:** Clean seamless/tileable textures and technical maps (Normal/Roughness/Height/Mask).
4. **Editing, Isolation & Expansion:** Removing occluders, isolating sub-assemblies, or adding harmonious elements.

## Mandatory Layer-by-Layer Audit Rule
Approving a 3D model solely from the combined full-scene view is **strictly forbidden**. Before final approval:
1. **Layer Isolation:** Inspect each semantic layer/collection (`Columns`, `Windows`, `Concrete_Shell`, `Pool`, `Guardrails`, `Louvers`, etc.) individually without scene clutter.
2. **Count & Inventory Verification:** Match exact per-layer element counts against the reference/blueprint (zero extra, duplicate, or missing elements).
3. **Placement & Alignment Check:** Verify every object belongs to its correct layer and aligns cleanly in X/Y/Z elevation, grid axes, and adjacent-layer contact.
