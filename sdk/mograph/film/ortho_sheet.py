"""5-view orthographic turnaround sheet (FRONT, RIGHT, BACK, LEFT, TOP) at unified metric scale.

Zero perspective distortion: lets agents and architects verify exact floor counts, bay rhythms,
ground-floor heights, roof setbacks, and hidden faces directly against an orthographic model sheet.
"""
from __future__ import annotations

import io
import math
from pathlib import Path

from PIL import Image, ImageDraw

from . import blocks, compiler, three_film


VIEWS = (
    ('FRONT (-Y)', (0.0, -1.0, 0.0), (0.0, 0.0, 1.0)),
    ('RIGHT (+X)', (1.0, 0.0, 0.0), (0.0, 0.0, 1.0)),
    ('BACK (+Y)', (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)),
    ('LEFT (-X)', (-1.0, 0.0, 0.0), (0.0, 0.0, 1.0)),
    ('TOP PLAN (+Z)', (0.0, 0.0, 1.0), (0.0, 1.0, 0.0)),
)


def _scene_bounds(compiled):
    r = compiled.get('render') or {}
    blks = r.get('blocks') or []
    lo = [math.inf, math.inf, math.inf]
    hi = [-math.inf, -math.inf, -math.inf]
    found = False
    for blk in blks:
        if blk.get('type') == 'ground':
            continue
        spec = blocks.REGISTRY.get(blk.get('type'))
        if not spec:
            continue
        params = blocks.resolve_params(blk['type'], blk.get('params'))
        at = blk.get('at') or [0.0, 0.0, 0.0]
        b0, b1 = spec.bounds(params)
        for i in range(3):
            lo[i] = min(lo[i], float(at[i]) + float(b0[i]))
            hi[i] = max(hi[i], float(at[i]) + float(b1[i]))
        found = True
    if found and all(math.isfinite(v) for v in lo + hi):
        return lo, hi
    b = r.get('bounds')
    if b and len(b) == 2:
        return [float(v) for v in b[0]], [float(v) for v in b[1]]
    return [-6.0, -6.0, 0.0], [6.0, 6.0, 12.0]


def _nice_scale_metres(span_m):
    raw = max(0.5, span_m * 0.25)
    exp = 10.0 ** math.floor(math.log10(raw))
    for mult in (1.0, 2.0, 5.0, 10.0):
        cand = mult * exp
        if cand >= raw * 0.75:
            return cand
    return raw


def make_ortho_sheet(
    project,
    out_path=None,
    tile_size=480,
    frame_index=0,
    ref_path=None,
    samples=4,
):
    """Render 5 unified-scale orthographic views and save a labeled turnaround JPEG."""
    proj = Path(project).resolve()
    compiled = compiler.compile_project(proj, with_plates=False)
    lo, hi = _scene_bounds(compiled)
    cx = (lo[0] + hi[0]) * 0.5
    cy = (lo[1] + hi[1]) * 0.5
    cz = (lo[2] + hi[2]) * 0.5
    dx, dy, dz = max(1.0, hi[0] - lo[0]), max(1.0, hi[1] - lo[1]), max(1.0, hi[2] - lo[2])
    max_span = max(dx, dy, dz) * 1.24
    half = max_span * 0.5
    dist = max(40.0, max_span * 3.0)

    # Render in clean studio mode for unambiguous structural reading
    ortho_compiled = {
        **compiled,
        'render': {
            **compiled['render'],
            'style': {
                **(compiled['render'].get('style') or {}),
                'mood': 'studio',
                'grade': 'none',
            },
        },
    }

    tiles = []
    opts = {'fastPreview': False, 'samples': max(1, int(samples)), 'mode': 'draft'}
    with three_film.ThreeFilmWorker(ortho_compiled, size=(tile_size, tile_size), options=opts, assets_root=proj) as worker:
        for label, dvec, up in VIEWS:
            cam = {
                'ortho': True,
                'pos': [cx + dvec[0] * dist, cy + dvec[1] * dist, cz + dvec[2] * dist],
                'target': [cx, cy, cz],
                'up': list(up),
                'halfW': half,
                'halfH': half,
                'near': 0.1,
                'far': dist * 4.0,
            }
            raw = worker.render_frame_png(frame_index, camera_row=cam)
            tiles.append((label, Image.open(io.BytesIO(raw)).convert('RGB')))

    pad = 12
    bar_h = 30
    scale_m = _nice_scale_metres(max_span)
    scale_px = int(round((scale_m / max_span) * tile_size))

    sheet_w = len(tiles) * tile_size + (len(tiles) + 1) * pad
    sheet_h = bar_h + tile_size + pad * 2
    canvas = Image.new('RGB', (sheet_w, sheet_h), (24, 26, 30))
    draw = ImageDraw.Draw(canvas)

    for i, (label, img) in enumerate(tiles):
        x0 = pad + i * (tile_size + pad)
        y0 = bar_h + pad
        draw.text((x0 + 6, 8), label, fill=(235, 238, 242))
        canvas.paste(img, (x0, y0))
        # Draw subtle metric scale bar in bottom-left of each tile
        bx0, by0 = x0 + 14, y0 + tile_size - 16
        draw.rectangle([bx0 - 4, by0 - 16, bx0 + scale_px + 42, by0 + 6], fill=(24, 26, 30))
        draw.line([(bx0, by0), (bx0 + scale_px, by0)], fill=(235, 238, 242), width=2)
        draw.line([(bx0, by0 - 4), (bx0, by0 + 2)], fill=(235, 238, 242), width=2)
        draw.line([(bx0 + scale_px, by0 - 4), (bx0 + scale_px, by0 + 2)], fill=(235, 238, 242), width=2)
        lbl = f'{scale_m:g} m'
        draw.text((bx0 + scale_px + 6, by0 - 10), lbl, fill=(235, 238, 242))

    if ref_path:
        rp = Path(ref_path).resolve()
        if rp.is_file():
            ref_img = Image.open(rp).convert('RGB')
            rw, rh = ref_img.size
            target_h = int(round(rh * (sheet_w / max(1, rw))))
            ref_resized = ref_img.resize((sheet_w, max(64, target_h)), Image.Resampling.LANCZOS)
            combined = Image.new('RGB', (sheet_w, bar_h + ref_resized.height + sheet_h), (24, 26, 30))
            cdraw = ImageDraw.Draw(combined)
            cdraw.text((pad + 6, 8), f'REFERENCE ORTHO SHEET: {rp.name}', fill=(235, 238, 242))
            combined.paste(ref_resized, (0, bar_h))
            combined.paste(canvas, (0, bar_h + ref_resized.height))
            canvas = combined

    dst = Path(out_path).resolve() if out_path else (proj / 'build' / 'ortho_sheet' / 'ortho_sheet.jpg')
    dst.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(dst, quality=92)
    return {
        'sheet': str(dst),
        'views': [v[0] for v in VIEWS],
        'span_m': round(max_span, 3),
        'bounds': [lo, hi],
    }
