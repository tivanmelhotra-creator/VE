# 07 — Engine & Block Development (SDK Tasks Only)

## When
Only when the user explicitly asks to modify `sdk/**` (add a block, Blender FX, compat fix, or update `ve_doctor`).

## Inputs
- Target Blender versions (3.4, 3.6, 4.2, 4.5, 5.2+), EEVEE & Cycles parity, and Three.js parity (`<= 2 px` at target `meta.size`, supporting multi-aspect `16:9`, `9:16`, `1:1`, etc.).

## Steps
1. **Compat rule**: never branch on `bpy.app.version` outside `sdk/mograph/blender/compat.py`.
2. **Unrestricted Native Blender in `world.py`**: `world.py` is explicitly permitted to use native Blender APIs (`keyframe_insert`, Shape Keys, Modifiers, Drivers, Geometry Nodes, Rigid Bodies, `cameras.new`). Never re-introduce artificial restrictions on Blender animation or aspect ratio.
3. **Adding a block**:
   - Register its `Block` spec (`params`, `anchors`, `bounds`, `tags`, `channels`) in `sdk/mograph/film/blocks.py`.
   - Add its Blender builder in `sdk/mograph/blender/blocks_bpy.py` and Three.js mapping in `sdk/mograph/three_scene/film.mjs`.
   - Regenerate `SKILLS/02-blocks.md` via `python3 -m mograph.film blocks-doc`.
   - Add unit + parity tests in `sdk/tests/film/test_blocks.py` and `test_three_parity.py`.
4. **Adding native Blender FX**:
   - Add EEVEE + Cycles cross-version builders in `sdk/mograph/blender/fx_bpy.py` and register in `BUILDERS` (avoid Mantaflow domains on headless Linux; use procedural `Principled Volume`, Geometry/Modifiers, or Bullet Rigid Body).
5. Never weaken a `ve_doctor` threshold to make a failing scene pass.

## One good example
Adding a new volumetric/weather builder in `fx_bpy.py` registered in `BUILDERS` or a PBR material helper in `lib.py` (`pbr_material_4map`) so any project can invoke it cleanly from `world.py`.

## One bad example
Adding `if bpy.app.version >= (5, 0, 0):` inside `scene.py` or `adapter.py` without a test, or blocking `keyframe_insert` in `world.py`.

## Check command
```bash
PYTHONPATH=sdk:sdk/tests/film python3 -m unittest discover -s sdk/tests/film -p "test_*.py"
```
