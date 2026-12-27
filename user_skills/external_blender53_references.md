# External Blender 5.3+ Curated Skill & Library References

Always-at-hand index of verified external Blender 5.3+ skills and Python libraries curated for the `VE` pipeline. Core rules and executable helpers are already baked into `sdk/mograph/blender/blender53_pro_kit.py`; use this index whenever a specialized task (Gaussian Splats, complex Geometry Nodes, character rigging, cloth/fluid sim, or heavy asset QA) benefits from pulling the full upstream specialist.

## 1. EL4CTEO/blender-skills (Primary Headless Blender 5.2 LTS / 5.3.1 Reference)
- **Repo:** https://github.com/el4cteo/blender-skills (MIT License)
- **Why it matters:** 28 specialist Blender 5.3 skills + 45 headless Python tools (zero MCP dependency), verified on Blender 5.3.1.
- **High-value specialist modules to pull on demand:**
  - `blender-core` (Blender 5.3.1 API changes & headless runner)
  - `blender-camera-framing` (multi-frame safe-area NDC framing audit, e.g., `--safe 0.05 0.10 0.95 0.95` for 9:16 Reels/Shorts)
  - `blender-asset-qa` (z-fighting, floating parts, flipped normals, holes, UV & texture QA)
  - `blender-geometry-nodes` (procedural modifiers & SDF/volume workflows)
  - `blender-gaussian-splats` (native Blender 5.3 `PLY`/`SPZ` Gaussian Splat import & filtering)
  - `blender-lighting-lookdev`, `blender-compositing`, `blender-character-rigging`, `blender-simulation`
- **Quick pull (when needed in a workspace):**
  ```bash
  git clone --depth 1 https://github.com/el4cteo/blender-skills.git /tmp/el4cteo-blender-skills
  ```

## 2. bradyajohnston/nodebpy (Python 3.13+ & `bpy` 5.2+ Node Tree DSL)
- **Repo:** https://github.com/bradyajohnston/nodebpy
- **Why it matters:** Clean Pythonic API + `SKILL.md` for building, editing, and verifying complex Geometry Nodes, Shader Nodes, and Compositor trees in Blender 5.2+/5.3+ without raw socket-name errors.
- **Quick install into `bl_env` (when building large node graphs):**
  ```bash
  uv pip install -p bl_env nodebpy
  ```

## 3. ProfRino/Blender-MCP-Assembly-Skill (Precision `bpy` Assembly Math)
- **Repo:** https://github.com/ProfRino/Blender-MCP-Assembly-Skill
- **Core invariants (already implemented in `blender53_pro_kit.py`):**
  - Never rotate cylinders with Euler angles for angled struts — use `make_directional_beam()` (`bmesh` + track quaternion).
  - Always call `bpy.ops.object.transform_apply(scale=True)` immediately inside object-creation loops.
  - Derive spanning dimensions from verified world bounds (`verify_world_bounds`) and check joint contact (`verify_joint_contact`).
  - Prefer `Bevel` modifier over `Subsurf` on structural parts (or overshoot by 10–15% if `Subsurf` shrinkage applies).
## 4. Verified Commercial Urban Asset Library Sources (`VE_Urban_Asset_Library` — v2.5.0)
Full 6-repository audit, license manifest, and attributions live in `docs/urban_asset_library/`.
- **Buildings & GeoNodes:** `achrefelouafi/ProceduralBuildingsThreeJS` (MIT + CC0: `FrenchBuilding.blend`, `NYC_CornerBuilding.blend`, `CN_ApartmentBuilding.blend`, `kit.glb`) and `Prithvi-Web/cinematic-city-blender` (MIT Python procedural modules: `tower.py`, `kit_roof.py`, `signs.py`).
- **Vehicles (Commercial CC BY 4.0 — Meshopt Decompression Required):** `billpwchan/neon-zenith` (HK Bus, Taxi, Minibus, Van, Sedan, SUV + storefront kits) and `pedrosoandre/carros` (530 real cars including Audi A3/Q3/A6). Decompress `EXT_meshopt_compression` via Node `@gltf-transform/core@3.10.1` + `meshoptimizer@0.20.0` before `bpy.ops.import_scene.gltf()`.
- **Pedestrians (MakeHuman CC0 1.0):** `vladi21k/3DSceneRenderer` (`assets/humans_mh/cast.json` + `cast.bin.gz`, 49 multi-LOD characters; decode `LOD 1` ~4–6k tris with soles grounded at `Z=0`).
- **Street Props & Stalls:** `highsierralabs/Cyberpunk_alleyway_market` (MIT `Mercury Lane.blend` — exclude third-party audio) + Poly Haven CC0 trees/benches/lamps.
- **Strict Exclusions:** `SpatiaOS/Wudaokou` (`GPL-3.0` code copyleft + `mint.gg` AI-generated vehicles violate Zero-Generative-3D rule) and `Mercury Lane` third-party audio.
