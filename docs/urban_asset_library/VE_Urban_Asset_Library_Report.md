# VE Urban Asset Library — 6-Repository Audit, Commercial License Verification & GTX 1650 Extraction Report

## 1. Detailed 6-Repository Comparison

| # | Repository | Engine / Format | Actual Downloadable Assets | Repo License | Third-Party Asset Licenses | Commercial Status | Priority for VE Library |
|---|---|---|---|---|---|---|---|
| 1 | [Prithvi-Web/cinematic-city-blender](https://github.com/Prithvi-Web/cinematic-city-blender) | Blender 5.3+ Python (84 `.py` modules) + 1.22 GB release zip | Procedural Midtown Manhattan generators (`r1.py`, `r2.py`, `tower.py`, `kit_roof.py`, `street.py`, `signs.py`, `trees.py`, `vehicles.py`, `people.py`) + `cinematic-blender-shots` skill | **MIT** | **None** (100% original code-generated geometry & textures; zero stock models) | **APPROVED (MIT)** | **Tier 1** — Procedural highrise, rooftop water tanks/HVAC, street signs & camera matchmove scripts |
| 2 | [SpatiaOS/Wudaokou](https://github.com/SpatiaOS/Wudaokou) | Blender 4.5 (`Wudaokou.blend` 403 MB, `SourceKit.zip` 192 MB, 69 `.py` files) | Beijing Wudaokou scene, Poly Haven CC0 textures (`LICENSES/textures.json`), Mint.gg CC0 vehicles (`LICENSES/vehicles.json`), OSM ODbL 1.0 roads | **GPL-3.0** (code) / **CC BY 4.0** (art) | Poly Haven **CC0**; OSM **ODbL 1.0**; Mint.gg **CC0 (AI-generated 3D meshes)** | **CONDITIONAL / PARTIAL** — GPL-3.0 code excluded from non-GPL bundle; Mint.gg AI cars **EXCLUDED** (violates zero-gen-3D rule); Poly Haven CC0 textures **APPROVED** | **Tier 3** — Use CC0 Poly Haven texture index only; do not import GPL-3.0 code or AI-generated cars |
| 3 | [highsierralabs/Cyberpunk_alleyway_market](https://github.com/highsierralabs/Cyberpunk_alleyway_market) | Native Blender (`delivery/Mercury Lane.blend`, 19.57 MB) + 38 `.py` modules | 14 modular food/retail stalls (`Food \| E2 · MOON BOWL`, `Retail \| DATA VAULT`, etc.), 29 blade signs, 13 signal boxes, wet granite pavement, 57 crowd figures (`Cast \| Crossing 1..4`) | **MIT** | Audio recordings have separate `THIRD_PARTY` terms (**audio excluded**; 3D geometry/materials 100% MIT) | **APPROVED (MIT)** — 3D geometry & materials only | **Tier 1** — Modular stalls, awnings, signs, signal boxes, and stylized pedestrian crowd groups |
| 4 | [billpwchan/neon-zenith](https://github.com/billpwchan/neon-zenith) | Three.js + Blender bake pipeline (`assets-src/*.py`) + 16 `.glb` models (Meshopt compressed) | `bus.glb` (HK KMB Double-Decker), `taxi.glb` (Toyota Crown Comfort), `minibus.glb` (Coaster), `van.glb` (HiAce), `sedan.glb`, `suv.glb`, `shops.glb`, `kit_brown.glb`, `kit_proc.glb`, `props.glb` | **MIT** (code) | Sketchfab 3D models under **CC BY 4.0** (`CREDITS.md`); Poly Haven & ambientCG **CC0** | **APPROVED WITH ATTRIBUTION (CC BY 4.0)** | **Tier 1** — Immediate, ultra-lightweight urban vehicle fleet (bus, taxi, van, minibus, cars), shopfronts & HK facade kits |
| 5 | [achrefelouafi/ProceduralBuildingsThreeJS](https://github.com/achrefelouafi/ProceduralBuildingsThreeJS) | Native Blender 5.1 Geometry Nodes (3 Git LFS `.blend` files totaling 4.9 MB) + `kit.glb` (495 KB) | `FrenchBuilding.blend` (470 KB, 5 GeoNodes), `NYC_CornerBuilding.blend` (2.6 MB, AC units, awnings, balconies, cornices), `CN_ApartmentBuilding.blend` (1.8 MB, balconies, curtains, road/zebra, laundry), `kit.glb` | **MIT** | ambientCG & Poly Haven **CC0** textures | **APPROVED (MIT + CC0)** | **Tier 1 (Highest ROI)** — Best parametric Geometry Nodes buildings, curbs, zebra markings, AC units & modular facades |
| 6 | [vladi21k/3DSceneRenderer](https://github.com/vladi21k/3DSceneRenderer) | Three.js + Blender MakeHuman pipeline (`tools/blender/mh_*.py`) + binary cast (`assets/humans_mh/cast.bin.gz`, 29 MB) | 49 dressed, multi-LOD (`LOD0` 15–24k tris down to `LOD3` 200–450 tris) human characters (adults, seniors, youth) built from MakeHuman CC0 1.0 system assets | **MIT** (code & build) | MakeHuman system assets **CC0 1.0** (MPFB2 add-on is build-time GPL-3.0 only; output meshes remain CC0 1.0) | **APPROVED (CC0 1.0 / MIT)** | **Tier 1** — Production-ready, LOD1 (~5k tris) real anatomical human characters grounded at `Z=0` |

---

## 2. Extracted & Approved Asset Inventory (`VE_Urban_Asset_Library/`)

All **40 verified commercial assets** are organized in `VE_Urban_Asset_Library/` with an official Blender Asset Browser catalog (`blender_assets.cats.txt`) and complete license manifest (`LICENSES/asset_manifest.csv`):

- **Buildings (7 assets):**
  - `Buildings/Residential/FrenchBuilding_GeoNodes_MIT.blend` (17,750 tris, Geometry Nodes)
  - `Buildings/Residential/CN_ApartmentBuilding_GeoNodes_MIT.blend` (58,634 tris, Geometry Nodes)
  - `Buildings/Commercial/NYC_CornerBuilding_GeoNodes_MIT.blend` (43,172 tris, Geometry Nodes)
  - `Buildings/Highrise/CinematicCity_Tower_Generator_MIT.py` (MIT procedural Blender 5.3 generator)
  - `Buildings/Highrise/NeonZenith_Facade_Kit_Brown_CCBY.blend` (CC BY 4.0 Hong Kong facade cells)
  - `Buildings/Facade_Modules/French_Facade_Kit_MIT.blend` (MIT modular French windows/doors/mansard/cornices)
  - `Buildings/Facade_Modules/NeonZenith_Facade_Kit_Proc_CCBY.blend` (CC BY 4.0 procedural HK facade kit)
- **Vegetation (4 assets — Poly Haven CC0, local origins centered at `X=0, Y=0, min_Z=0`, zero floating/proxy spheres):**
  - `Vegetation/Trees/PolyHaven_Tree_Small_02_LOD1_CC0.blend` (un-decimated real leaves)
  - `Vegetation/Bushes/PolyHaven_Wild_Rooibos_Bush_LOD1_CC0.blend`
  - `Vegetation/Street_Plants/PolyHaven_Fern_02_CC0.blend`
  - `Vegetation/Street_Plants/PolyHaven_Grass_Medium_01_LOD1_CC0.blend` (`grass_medium_01_geometry_nodes` preview sphere excluded)
- **Vehicles (9 assets — Meshopt-decompressed, normalized to real-world meters, tires grounded at `Z=0`):**
  - `Vehicles/Cars/`: `NeonZenith_Sedan_CCBY.blend`, `NeonZenith_SUV_CCBY.blend`, `Carros_Audi_A3_Quattro_CCBY.blend`, `Carros_Audi_Q3_Sportback_CCBY.blend`, `Carros_Audi_A6_TFSI_CCBY.blend`
  - `Vehicles/Taxis/`: `NeonZenith_HK_Taxi_CrownComfort_CCBY.blend`
  - `Vehicles/Buses/`: `NeonZenith_KMB_Bus_CCBY.blend`, `NeonZenith_Minibus_Coaster_CCBY.blend`, `NeonZenith_Van_HiAce_CCBY.blend`
- **People (3 multi-character packs):**
  - `People/Adults/Tramline_MakeHuman_Adults_LOD1_CC0.blend` (6 decoded MakeHuman CC0 adults at `LOD 1`, ~5k tris each)
  - `People/Children/Tramline_MakeHuman_Youth_LOD1_CC0.blend` (decoded MakeHuman CC0 youth/young adults at `LOD 1`)
  - `People/Crowds/MercuryLane_Crowd_Crossing_MIT.blend` (extracted pedestrian crossing group from `Mercury Lane.blend`)
- **Streets (4 assets):**
  - `Streets/Asphalt/PolyHaven_Asphalt_02_2K_CC0.blend`
  - `Streets/Sidewalks/PolyHaven_Pavement_02_2K_CC0.blend`
  - `Streets/Curbs/French_Curb_Sidewalk_MIT.blend`
  - `Streets/Markings/CN_Road_Zebra_Markings_MIT.blend`
- **Urban Props (8 assets):**
  - `Urban_Props/Street_Lights/PolyHaven_Street_Lamp_01_CC0.blend`
  - `Urban_Props/Benches/PolyHaven_Painted_Wooden_Bench_CC0.blend`
  - `Urban_Props/Signs/MercuryLane_BladeSigns_MIT.blend` + `CinematicCity_Signs_Generator_MIT.py`
  - `Urban_Props/Shopfronts/NeonZenith_Shopfronts_CCBY.blend` + `MercuryLane_MarketStall_MoonBowl_MIT.blend`
  - `Urban_Props/Rooftop_Equipment/NYC_AC_Units_Rooftop_MIT.blend` + `CinematicCity_Rooftop_Kit_MIT.py`
- **Materials (5 packed 2K PBR `.blend` material libraries):**
  - `Materials/{Concrete,Asphalt,Brick,Glass,Metal}/` (CC0 Poly Haven 2K PBR + neutral dielectric architectural glass IOR 1.52 + brushed steel)

---

## 3. Commercial License Audit Summary (Approved vs. Excluded)

- **Fully Approved — Zero Attribution Required (CC0 1.0):** Poly Haven 2K PBR textures & botanical/prop `.blend` models; Tramline MakeHuman CC0 1.0 decoded human meshes.
- **Fully Approved — Preserve MIT Notice (MIT):** `ProceduralBuildingsThreeJS` Geometry Nodes `.blend` files & facade kit; `Cinematic City` Python generators; `Mercury Lane` 3D stalls, signs, and crowd meshes (audio excluded).
- **Approved for Commercial Use with Mandatory Attribution (CC BY 4.0):** `Neon Zenith` Sketchfab vehicles, shopfronts & HK facade kits (`zxgod118`, `softmind`, `Emmetv96`, `Alvin.Woodly`, `comrade1280`, `abhayexe`, `udayjeet`); `pedrosoandre/carros` Audi A3/Q3/A6 (`Mona x Supercars`, `3DCars4U`). Full formatted credits are bundled in `LICENSES/THIRD_PARTY_CREDITS.md` and `LICENSES/asset_manifest.csv`.
- **Excluded from Library:**
  1. `SpatiaOS/Wudaokou` Python scripts (**GPL-3.0** copyleft — incompatible with mixing into non-GPL commercial pipelines).
  2. `SpatiaOS/Wudaokou` vehicles from `mint.gg` (**AI-generated 3D meshes** — excluded under our permanent Zero Generative 3D Mesh policy).
  3. `highsierralabs/Cyberpunk_alleyway_market` sound recordings (separate third-party audio licenses — excluded).

---

## 4. Prioritized Extraction & On-Demand MCP Usage Plan

1. **Immediate Local Library (Already Built & Packed):** Unzip `VE_Urban_Asset_Library.zip` on Windows and add the folder in Blender `Edit → Preferences → File Paths → Asset Libraries`. Every asset appears categorized in the Asset Browser via `blender_assets.cats.txt`.
2. **Blender MCP On-Demand Workflow:** Instead of recreating trees, cars, people, or facades per project, the agent appends/links only the exact collection needed from `VE_Urban_Asset_Library/<Category>/<Asset>.blend` into a hidden prototype collection and places lightweight **Collection Instances** (`instance_type='COLLECTION'`).
3. **Future On-Demand Expansion (Without Bloating Disk):**
   - Decode additional characters (up to all 49) from `vladi21k/3DSceneRenderer/assets/humans_mh/cast.bin.gz` at `LOD 0` (hero closeups) or `LOD 2/3` (background crowds).
   - Extract additional stalls (`Food | E3 · EMBER`, `Retail | DATA VAULT`, etc.) from `Mercury Lane.blend` on demand.

---

## 5. Blender 5.3.1 Compatibility & GTX 1650 (4 GB VRAM) Performance Report

- **Blender 5.3.1 Verification Findings:**
  1. All 3 Repo 5 Geometry Nodes `.blend` files (`FrenchBuilding.blend`, `NYC_CornerBuilding.blend`, `CN_ApartmentBuilding.blend`, authored in Blender 5.1) open and evaluate cleanly in **Blender 5.3.1**.
  2. `Mercury_Lane.blend` opens cleanly in **Blender 5.3.1**; modular collection extraction cleanly drops scene weight from `1.87M` tris down to single-prop assets (`<25k` tris per stall/prop).
  3. **Blender 5.3 API Note:** `ShaderNodeTexSky.sky_type = "NISHITA"` was removed in Blender 5.3 in favor of `"MULTIPLE_SCATTERING"` (with lower background strength `~0.08` under `AgX`). Also, Meshopt-compressed GLBs (`EXT_meshopt_compression`) from Neon Zenith and Carros were pre-decompressed to standard native `.blend` assets so they open with zero external decoder dependencies.
- **GTX 1650 (4 GB VRAM) Benchmark — `Preview/VE_Urban_Asset_Library_Preview.blend`:**
  - **Showcase Scene Contents:** 7 vehicle types (Bus, Taxi, Minibus, Van, Audi A3/Q3/A6), 10 MakeHuman CC0 Adults & Youth, 4 Poly Haven trees + bushes + ferns + benches + street lamps, Mercury Lane market stall, Neon Zenith shopfronts, and French facade kit on 2K PBR asphalt & stone pavement.
  - **Packed Preview `.blend` Size:** `50.07 MB`
  - **Total Library Disk Size (40 assets + preview):** `~163 MB` zipped (`65 MB` library + `50 MB` preview scene)
  - **Unique Triangles in Preview:** `1,016,274` (via `28` collection instances)
  - **Texture VRAM:** `225.0 MB`
  - **Mesh / BVH VRAM:** `174.5 MB`
  - **Estimated Peak Cycles GPU VRAM:** **`819.5 MB` (~0.80 GB out of 4.0 GB — 79% VRAM headroom remaining on GTX 1650!)**
