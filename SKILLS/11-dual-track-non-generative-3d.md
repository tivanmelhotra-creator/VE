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
