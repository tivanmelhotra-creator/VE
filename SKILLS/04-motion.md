# 04 — Cues & Continuous Motion

## When
Step 5: animate blocks and sub-parts (`<block_id>.<tag>`) in `film.json` → `cues`.

## Inputs
- Block IDs and tags from `SKILLS/02-blocks.md`, plus shot timestamps.

## Steps
1. Pick cue verbs from this table:

| Verb | Effect | Key params |
|---|---|---|
| `show` / `hide` | Hard visibility switch | `at`, `node` |
| `ghost` | Fade opacity (`0..1`) | `to` (0.85), `dur` (0.5) |
| `pulse` | Highlight blink (`hz <= 3.0`) | `dur`, `hz` (1.0), `lo`, `hi` |
| `extract` | Slide out, shrink, hide | `by` `[dx,dy,dz]`, `dur` |
| `assemble` | Parts arrive with stagger | `offset`, `stagger`, `count`, `dur` |
| `draw` | Grow arrows, bars, ribbons | `dur` |
| `deflect` | Sag deformation (`0..1`) | `to`, `dur` |
| `twist` | Storey torsion about `cr` | `amp` (≤3.5°), `omega` (≤1.0), `cr`, `dur` |
| `creep` | Vertical creep settlement | `by`, `dur` |

2. **Nothing still for 2.5 s**: ensure either a cue or camera move keeps every shot alive (`A01` / `R01`).
3. Keep `pulse` frequency **`hz <= 3.0`** (`A02`) and avoid ultra-fast strobing in 12 fps Draft (`R03`).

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
