# 05 — Contact-Sheet Visual Review

## When
Step 7: after `ve_doctor` passes with 0 errors, inspect the rendered contact sheets before full render.

## Inputs
- Draft and Turbo contact sheets produced by `python3 -m mograph.film sheet projects/<id>`.

## Steps
Inspect **every shot** (start, mid, end tiles) against these 7 mandatory gates. One "no" blocks delivery:
1. Can you name the subject within one second without reading text?
2. Is the framing visibly different from the previous shot in size or direction?
3. Is every arrow, pin, and ring complete and clear of text?
4. Is every chip placed cleanly beside the thing it names?
5. Is Persian text joined, right-to-left, and unclipped?
6. Zero horizon lines, holes, floating parts, or glass touching walls?
7. Does something visibly move between start, mid, and end?

## One good example
Spotting subtitle overlap on a macro shot (e.g. S21/S23), adjusting the target box upward by 0.25 m, re-running `doctor` and `sheet`, and confirming clearance.

## One bad example
Viewing a tiny 400 px thumbnail and declaring "looks great" without checking close-up framing, horizon edge, or Persian joining.

## Check command
```bash
PYTHONPATH=sdk python3 -m mograph.film sheet projects/<id> --modes draft,turbo
```
