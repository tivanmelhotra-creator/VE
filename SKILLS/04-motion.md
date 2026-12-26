# 04 — Cues & Continuous Motion

## When
Step 5: animate blocks and sub-parts (`<block_id>.<tag>`) in `film.json` → `cues`.

## Inputs
- Block IDs and tags from `SKILLS/02-blocks.md`, plus shot timestamps.

## Steps
1. Pick cue verbs. Every cue takes `at`, `verb`, `node`; `dur` is seconds (default in brackets).

| Verb | Effect | Key params (defaults) |
|---|---|---|
| `show` / `hide` | Hard visibility switch | — |
| `ghost` | Fade opacity (`0..1`) | `to` (0.85) [0.5] |
| `material_to` | Fade ghost and/or highlight; no colour change | `ghost`, `blink` [0.6] |
| `pulse` | Highlight blink (`hz <= 3.0`) | `hz` (1), `lo`, `hi` [1.0] |
| `move` | Slide; offsets are from the rest position | `by` `[dx,dy,dz]` or `to` [1.0] |
| `follow_path` | Move along offsets | `points` `[[x,y,z],…]` [1.5] |
| `rotate` | Turn (degrees) | `deg` (90), `axis` `z`/`x`/`y` [1.0] |
| `scale_to` | Grow / shrink | `to` [0.6] |
| `extract` | Slide out, shrink, hide | `by` [1.3] |
| `assemble` | Parts arrive with stagger | `offset`, `stagger`, `count`, `start` [0.7] |
| `explode` / `implode` | Numbered parts fly apart / return | `count`, `radius` (1.5) [1.0] |
| `draw` / `count_up` | Reveal from empty | grow blocks only [1.0] |
| `flow` | Repeat the reveal | `cycles` (1), grow blocks only [1.5] |
| `play_clip` | Show + one reveal; does not control GLB clips | — [1.0] |
| `deflect` | Sag (`0..1`); `rc_building`, `wall_opening` | `to` (1) [1.0] |
| `creep` | Vertical settlement | `by` (0.05 m) [1.0] |
| `twist` | Storey torsion about `cr`; **back to rest when `dur` ends** | `amp` (≤3.5°), `bias` (3°, from 8.4 s), `omega` (≤1.0), `cr`, `count` [1.0] |
| `sway_tmd` | Wind sway + damper pendulum; `node` = damper | `building`, `amp`, `gust_dur`, `axis`, `damping`, `freq` [3.2] |
| `collapse` | Pancake collapse of a storey building | `fail_storey` (1), `lean_dir`, `impulse` [2.4] |
| `collapse_fracture` | Break into pieces; `fracture_tower` only, needs mujoco | `fail_storey`, `lean_dir` [3.6] |

2. `ease` (optional): `linear`, `smooth`, `out_cubic`, `in_out_cubic`, `out_expo`, `out_back`, `spring`.
   Accepted by `ghost`, `material_to`, `move`, `follow_path`, `rotate`, `scale_to`, `assemble`, `explode`,
   `implode`, `draw`, `count_up`, `deflect`, `creep`. Other verbs have a fixed curve.
3. **Grow blocks**: `force_arrow`, `arc_ribbon`, `moment_ring`, `tube_path`, `x_brace`, `rebar_cage`,
   `anchor_bars`, `chart3d`, `text3d`, `svg_extrude`, `glazing_head`, `bridge_bearing`, `foundation_piles`,
   `map_pin`, `mep_risers`, `tuned_mass_damper`. On other blocks `draw` / `count_up` / `flow` show nothing.
4. `rotate`, `scale_to`, `extract` on a block id (`tower`) or storey (`tower.s2`) move it as **one body**
   (pivot: footprint centre, at ground / storey level). On a tag (`tower.col`) each part turns on its own.
5. `collapse`, `assemble` read storey count and size from the block; do not repeat them.
   Give `assemble` a `stagger` (storey by storey) and/or `offset` (drop height), or all parts just pop in at once.
6. **Nothing still for 2.5 s**: ensure either a cue or camera move keeps every shot alive (`A01` / `R01`).
7. Keep `pulse` frequency **`hz <= 3.0`** (`A02`) and avoid ultra-fast strobing in 12 fps Draft (`R03`).

## One good example
```json
{"at": 6.0, "verb": "extract", "node": "tower.corner_col", "by": [1.8, -1.8, 0.0], "dur": 1.6}
```

## One bad example
```json
{"at": 6.0, "verb": "pulse", "node": "tower.corner_col", "dur": 3.0, "hz": 6.0}
```
(`hz > 3.0` fails `A02` and strobes in Draft.)

## Check command
```bash
PYTHONPATH=sdk python3 -m mograph.film doctor projects/<id> --level 1
```

## Organic Deformation, Rigging & Mechanical Kinematics
- For swaying towers, bending beams, pits/terrain, and telescoping pistons/cables, use Armatures, Lattice/SimpleDeform, Shape Keys, and `STRETCH_TO`/`DAMPED_TRACK` constraints — see `SKILLS/10-rigging-deform-cinema.md`.
