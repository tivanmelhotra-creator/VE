# 08 — Precision Mechanical Parts with Sculta

## When
When a structural detail needs real machined geometry: bolt holes, L-angle profiles, gusset cutouts, or exact sliding clearances.

## Inputs
- `.sculta` source under `sdk/mograph/sculta/parts/` or `assemblies/`.
- Pinned Sculta version: **`0.4.7`**.

## Steps
1. Author the part in `.sculta` with explicit clearances (e.g. bolt hole = shank + 1 mm, slip track gap >= 15 mm).
2. Build `.glb` outputs into `projects/<id>/assets/parts/` using `sdk/mograph/sculta/build.py`.
3. Update `manifest.json` so both Blender (`lib.import_part`) and Three.js (`film.mjs`) load the identical GLB.
4. Run the Sculta / hybrid3d lint gate before packaging.

## One good example
Using `hex_bolt.glb`, `batten_strap.glb`, and `l_angle.glb` from `assets/parts/` in `steel_jacket` so bolt heads and strap clearances render identically in Blender and Three.js.

## One bad example
Approximating a slotted slip-joint track or bolted batten connection with intersecting plain cubes that trigger `G02` coplanar/intersection errors.

## Check command
```bash
PYTHONPATH=sdk python3 -m unittest sdk/tests/test_hybrid3d.py
```
