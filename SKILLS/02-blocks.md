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

| Block | Key params | Tags | Anchors |
|---|---|---|---|
| `rc_building` | `storeys`, `storey_h`, `grid_x` | `corner_col` `edge_col` `inner_col` | `free_corner` `cr` `cm` |
| `wall_opening` | `size`, `thickness`, `opening` | `wall` `frame` `glass` | `center` `opening` |
| `penthouse` | `size`, `door`, `window` | `wall` `frame` `glass` | `center` `window` |
| `rebar_cage` | `a`, `b`, `section` | `bars` `stirrups` | `start` `mid` `end` |
| `anchor_bars` | `path`, `count`, `radius` | `bar` | `start` `mid` `end` |
| `steel_jacket` | `column`, `height`, `battens` | `angles` `battens` `bolts` | `base` `mid` `top` |
| `x_brace` | `bay`, `z0`, `storeys` | `bars` `gussets` `posts` | `base` `mid` `top` |
| `glazing_head` | `mode`, `width` | `slab` `track` `pane` | `head` `pane` `center` |
| `force_arrow` | `a`, `b`, `role` | `stem` `tip` | `tail` `tip` `mid` |
| `moment_ring` | `centre`, `axis`, `radius` | `ring` | `centre` |
| `arc_ribbon` | `centre`, `radius`, `a0` | `body` `head` | `centre` `tip` |
| `map_pin` | `at`, `foot_z`, `role` | `stem` `ball` | `head` `foot` |
| `plinth` | `size`, `height` | `base` | `top` `base` |
| `ground` | `size`, `z` | `base` | `center` |
| `glb_model` | `file`, `size` | `mesh` | `center` `top` `base` |
| `text3d` | `text`, `size`, `role` | `glyphs` | `center` `top` `base` |
| `svg_extrude` | `file`, `size`, `role` | `shape` | `center` `top` `base` |
| `primitive` | `shape`, `size`, `role` | `body` | `center` `top` `base` |
| `lathe` | `profile`, `segments`, `role` | `body` | `center` `top` |
| `tube_path` | `points`, `radius`, `role` | `tube` | `start` `end` |
| `instances` | `layout`, `count`, `spacing` | `items` | `center` |
| `particles` | `count`, `seed`, `spread` | `dots` | `center` |
| `device_mockup` | `kind`, `size` | `body` `screen` | `center` `top` `base` |
| `chart3d` | `values`, `kind`, `width` | `bars` `base` | `center` `top` |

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
