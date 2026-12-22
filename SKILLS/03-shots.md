# 03 — Shot Grammar & Framing

## When
Step 4: assign one shot grammar to every sentence/sub-beat in `film.json` → `shots`.

## Inputs
- `beats`, `subs`, and `targets` (including auto-generated `<block_id>` targets).

## Steps
Use this decision table instead of typing camera coordinates:

| Narration says… | Grammar | Class |
|---|---|---|
| Introduce full building / overall problem | `hero_low`, `orbit_wide`, `pull_out` | wide |
| Point at a specific column or corner | `column_push`, `free_corner`, `corner_stress` | mid |
| Show load path, frame cutaway, or A/B pair | `load_path`, `cutaway_frame`, `ab_pair` | mid |
| Show sag, crack, rebar, or gusset close-up | `sag_closeup`, `rebar_sweep`, `gusset_macro`, `crack` | close |
| Show bolts or glazing slip-joint gap | `bolt_macro`, `slip_macro` | macro |
| Show CR vs CM / plan twist from above | `plan_top`, `torsion_3q` | plan / wide |

Variety rules (enforced by `ve_doctor`):
1. Wide shots must be **≤ 35%** of total film duration (`C04`).
2. Never place two consecutive shots with the same angle/size class (`C05`–`C06`).
3. Every shot must last between `1.8 s` and `7.5 s` (`C01`–`C02`), and tiles must cover `0..duration` with zero gaps (`T01`).
4. Never exceed elevation `82°` (`C08`).

## One good example
```json
{"id": "S04", "t0": 9.2, "t1": 12.0, "grammar": "sag_closeup", "target": "load_focus"}
```

## One bad example
```json
{"id": "S04", "t0": 9.2, "t1": 12.0, "grammar": "hero_low", "target": "whole"}
```
(Repeating `hero_low` on `whole` back-to-back triggers `C04` and `C05`.)

## Check command
```bash
PYTHONPATH=sdk python3 -m mograph.film doctor projects/<id> --level 1
```
