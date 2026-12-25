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

Variety rules (enforced by `ve_doctor`, `doctor.LIMITS`):
1. Wide shots must be **≤ 35%** of total film duration (`C04`).
2. Never place two consecutive same-grammar shots (`C03`) or same-class jump cuts `< 20°` (`C05`).
3. Every shot must last `2.0 s` to `6.7 s` (`C01`), average `<= 4.5 s` (`C02`), and cover `0..duration` with zero gaps (`T01`).
4. Subject must cover `>= 17%` of the frame (`C08`) and stay inside the safe frame (`C07`).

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

## Schema Note
- `shots[].az` must be a 2-element array `[az0, az1]` (start/end azimuth in degrees), never a scalar number.
