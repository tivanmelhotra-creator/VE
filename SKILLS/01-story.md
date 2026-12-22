# 01 — Story, Beats & Subtitles

## When
Step 2 of every 3D explainer, right after `film new <id>` and before picking blocks or shots.

## Inputs
- Narration script or `narration.mp3` + optional word timestamps (`timing.json`).
- Total duration in seconds (`meta.duration`).

## Steps
1. Divide the narration into **5–9 beats** (4 for a short 24 s demo). Each beat makes **one clear claim**.
2. Follow **failure before fix**: establish the structure → show the failure/risk → show the engineering fix → final summary.
3. Give each beat a short Persian `title` (≤ 5 words) and a semantic `tone` (`ink`, `red`, `teal`, `blue`, `amber`).
4. Split `subs` into sentences of **≤ 12 words** and duration `>= 1.2 s`. Never leave overlapping subtitle intervals.
5. Set `meta.title` and remove `"template": true` (done automatically by `film new`).

## One good example
```json
{"id": "b2", "t0": 6.0, "t1": 12.0, "title": "تمرکز بار روی گوشه", "tone": "red",
 "claim": "حذف ستون باعث خیز و تمرکز بار روی دو ستون کناری می‌شود"}
```

## One bad example
```json
{"id": "b1", "t0": 0.0, "t1": 24.0, "title": "مهاربند کنسول", "tone": "ink"}
```
(One giant beat, template title left unchanged, no failure-before-fix arc.)

## Check command
```bash
PYTHONPATH=sdk python3 -m mograph.film doctor projects/<id> --level 1
```
