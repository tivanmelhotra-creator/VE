# 07 — Engine & Block Development (SDK Tasks Only)

## When
Only when the user explicitly asks to modify `sdk/**` (add a block, fix a compat bug, or update `ve_doctor`).

## Inputs
- Target Blender versions (3.6, 4.2, 4.5, 5.2+) and Three.js parity requirement (`<= 2 px` at `1080×1920`).

## Steps
1. **Compat rule**: never branch on `bpy.app.version` outside `sdk/mograph/blender/compat.py`.
2. **Adding a block**:
   - Register its `Block` spec (`params`, `anchors`, `bounds`, `tags`, `channels`) in `sdk/mograph/film/blocks.py`.
   - Add its Blender builder in `sdk/mograph/blender/blocks_bpy.py` and Three.js mapping in `sdk/mograph/three_scene/film.mjs`.
   - Regenerate the table in `SKILLS/02-blocks.md` via `python3 -m mograph.film blocks-doc`.
   - Add unit + parity tests in `sdk/tests/film/test_blocks.py` and `test_three_parity.py`.
3. Never weaken a `ve_doctor` threshold to make a failing scene pass.

## One good example
Adding `compat.strips(seq)` in `compat.py` once and calling it from `encode.py` and `pipeline.py`, covered by `test_compat.py`.

## One bad example
Adding `if bpy.app.version >= (5, 0, 0):` inside `scene.py` or `adapter.py` without a test.

## Check command
```bash
PYTHONPATH=sdk:sdk/tests/film python3 -m unittest discover -s sdk/tests/film -p "test_*.py"
```
