# 02 — Choosing Declarative 3D Blocks

## When
Step 3: declare your 3D world in `film.json` → `world.blocks` without writing `scene.py`.

## Inputs
- Your beat list from `01-story.md` and the physical parts each beat needs to show.

## Steps
1. Pick blocks from the registry table below (generated from `sdk/mograph/film/blocks.py`).
2. Give each block a unique `id`, `type`, `at: [x, y, z]` (metres, Z-up), and `params`.
3. Every block registers targets `<id>` and `<id>.<anchor>` for cameras and chips.
4. Keep static parts minimal so total rendered objects stay `<= 600` (`P01`).

| Block | Key params (default) | Tags | Anchors |
|---|---|---|---|
| `rc_building` | `face_styles`= (per face: `e:narrow,n:wall`; `balcony` `window` `narrow` `wall`), `balcony_faces`=n,s,e,w, `storeys`=5, `storey_h`=1.7, `grid_x`=[-3.6, 0.0, 3.6], `grid_y`=[-3.2, 0.0, 3.2] | `corner_col` `edge_col` `inner_col` `col` `slab` … | `free_corner` `cr` `cm` `roof` |
| `wall_opening` | `size`=[3.6, 1.7], `thickness`=0.2, `opening`=[0.0, 0.4, 1.6, 1.0], `fill`=glass | `wall` `frame` `glass` | `center` `opening` |
| `penthouse` | `size`=[3.2, 2.6, 1.6], `door`=True, `window`=True | `wall` `frame` `glass` `roof` | `center` `window` |
| `rebar_cage` | `a`=[0.0, -3.2, 1.7], `b`=[3.6, -3.2, 1.7], `section`=[0.33, 0.47], `top`=4 | `bars` `stirrups` | `start` `mid` `end` |
| `anchor_bars` | `path`=[[-3.6, -3.2, 1.9], [0.0, -3.2, 1.9], [3.6, -3.2, 1.9]], `count`=2, `radius`=0.055 | `bar` | `start` `mid` `end` |
| `steel_jacket` | `column`=[0.0, -3.2, 0.0], `height`=3.4, `battens`=4 | `angles` `battens` `bolts` `base` | `base` `mid` `top` |
| `x_brace` | `bay`=[[-3.6, -3.2], [-3.6, 0.0]], `z0`=0.0, `storeys`=2, `storey_h`=1.7 | `bars` `gussets` `posts` | `base` `mid` `top` |
| `glazing_head` | `mode`=sliding, `width`=2.5 | `slab` `track` `pane` `strip` `cracks` | `head` `pane` `center` |
| `force_arrow` | `a`=[3.6, -3.2, 4.5], `b`=[3.6, -3.2, 2.2], `role`=compression, `form`=flat, `thickness`=1.0, `double_headed`=False, `face`=auto | `stem` `tip` | `tail` `tip` `mid` |
| `moment_ring` | `centre`=[0.0, 0.0, 2.0], `axis`=x, `radius`=0.46 | `ring` | `centre` |
| `arc_ribbon` | `centre`=[-1.5, 1.5, 9.0], `radius`=3.4, `a0`=-45.0, `a1`=35.0 | `body` `head` | `centre` `tip` |
| `map_pin` | `at`=[0.0, 0.0, 9.6], `foot_z`=8.5, `role`=restraint | `stem` `ball` | `head` `foot` |
| `plinth` | `size`=[10.0, 9.0], `height`=0.46, `material`=plinth/wood/concrete/stone | `base` | `top` `base` |
| `ground` | `size`=260.0, `z`=-0.46 | `base` | `center` |
| `glb_model` | `file`=model.glb, `size`=[1.0, 1.0, 1.0] | `mesh` | `center` `top` `base` |
| `text3d` | `text`=VE, `size`=[2.0, 0.2, 0.6], `role`=load | `glyphs` | `center` `top` `base` |
| `svg_extrude` | `file`=logo.svg, `size`=[1.6, 0.15, 1.6], `role`=restraint | `shape` | `center` `top` `base` |
| `primitive` | `shape`=box, `size`=[1.0, 1.0, 1.0], `role`=load, `material`=role | `body` | `center` `top` `base` |
| `lathe` | `profile`=[[0.2, 0.0], [0.5, 0.4], [0.35, 1.0], [0.45, 1.4]], `segments`=24, `role`=tension | `body` | `center` `top` |
| `tube_path` | `points`=[[0.0, 0.0, 0.2], [1.2, 0.4, 0.8], [2.4, 0.0, 1.4]], `radius`=0.06, `role`=tension, `head`=False | `tube` | `start` `end` |
| `instances` | `layout`=grid, `count`=6, `spacing`=0.8, `size`=[0.25, 0.25, 0.5] | `items` | `center` |
| `particles` | `count`=24, `seed`=42, `spread`=[2.0, 2.0, 2.0], `radius`=0.05 | `dots` | `center` |
| `device_mockup` | `kind`=phone, `size`=[0.75, 0.08, 1.55] | `body` `screen` | `center` `top` `base` |
| `chart3d` | `values`=[1.2, 2.4, 1.8, 3.1], `kind`=bar, `width`=3.2, `role`=tension | `bars` `base` | `center` `top` |
| `acrylic_pool` | `size`=[10.0, 3.2, 2.8], `steps`=False, `end_cradles`=False, `water_level`=0.82 | `walls` `bottom` `water` `steps` `rim` | `center` `surface` `left_end` `right_end` `soffit` |
| `bridge_bearing` | `size`=[1.2, 1.2, 0.7], `style`=rocker/pot, `slide_axis`=x, `recess`=False | `base_plate` `bolts` `pad` `slider` `top_plate` | `base` `center` `top` |
| `foundation_piles` | `size`=[18.0, 14.0], `mat_thick`=1.6, `pile_depth`=14.0, `pile_radius`=0.48 | `mat` `piles` `soil` `bedrock` | `top` `center` `tip` |
| `tuned_mass_damper` | `size`=[8.0, 8.0, 9.0], `mass_radius`=2.4, `finish`=brass | `frame` `cables` `mass` `pistons` | `center` `pivot` `mass` |
| `mep_risers` | `height`=40.0, `width`=6.0, `zones`=3, `elevator`=True | `risers` `tanks` `shaft` `cab` | `base` `center` `top` `cab` |
| `fracture_tower` | `footprint`=[10.0, 10.0], `storeys`=8, `storey_h`=3.1 | `core` `shards` `rubble` `columns` `dust` | `base` `mid` `top` |

## Building options (to match a reference)
`rc_building` facade. Bays are counted from -x on s/n faces and from -y on e/w faces.
- `face_styles`="s:balcony|louver|tall,e:small|wall|narrow": per face or bay (`|`). Styles: `balcony` `window` `louver` `tall` `narrow` `small` `wall`. `frame_material`=dark/wood/bronze.
- `ground_h` taller ground floor. `bands`="1,2,2,3" floor groups bottom-up (sum = `storeys`). `piers`=true continuous columns.
- `roof_deck` none/wood/concrete. `roof_railing`=true. `pitched_roof`=false (`roof_pitch`, `roof_color`). `railing_style` glass/metal. Leave `railing_open_sides`="" (intersecting pools/bridges auto-clip).
- `balconies`=false removes them. `facade`=false bare frame. `facade_style` architectural/minimal/skeleton. `interior_rooms` auto/day/warm/off.

`penthouse`: `door_side` e/w/n/s, `doors` 1 or 2 (`door_offset`), `window_w` glazed share of the front, `roof_hatch`=true.

`acrylic_pool`: `wall_thick` side and `bottom_thick` slab acrylic (m), `steps_end` both/w/e, `coping` stone edge where sunk in a deck, `cutaway`=true section view, `highlight_edges`, `caustics_drop` (-1 auto, 0 off).
A pool placed into a roof deck cuts its own recess; do not cut the building yourself.

## Arrows, bars and cracks drawn on a reference
Never guess their 3D position. After the cameras are solved:
`PYTHONPATH=sdk python3 -m mograph.film ref-points projects/<id> --locate S02 --on tower.front --at 0.31,0.46 0.20,0.45`
`--at` = spots on the reference image (arrow: tail then head; curve: 3+ spots). It prints the block to paste.
`--on` only sets the depth of the tail: a 2-spot arrow or bar drawn along x, y or z is put on that axis by itself.
Use default `form=flat` (extruded 2D block arrows, optional `double_headed=true`), not cylindrical/conical arrows. Any block can take `"shots": ["S02"]`, showing it in those shots only.

## One good example
```json
{"id": "brace", "type": "x_brace", "at": [0, 0, 0], "params": {"bay": [[-3, -2.6], [-3, 0]], "storeys": 2}}
```

## One bad example
Writing raw Blender meshes in `scene.py` or hand-typing 3D coordinates when a declarative block already exists.

## Check command
```bash
PYTHONPATH=sdk python3 -m mograph.film compile projects/<id>
```
