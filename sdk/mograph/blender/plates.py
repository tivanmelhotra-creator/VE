"""Flatten the pre-shaped overlay PNGs into one plate per interval of constant on-screen text.

Needs Pillow, so it runs at package time (Blender's Python has no Pillow).  Persian shaping already
happened when the overlays were drawn."""
import json
import math
from pathlib import Path


def frame_of(t, fps):
    return int(math.floor(t * fps + 0.5))


def intervals(items, fps, total):
    """[(f0, f1, [items])] - zero based, half open, covering every frame exactly once."""
    spans = [(max(0, frame_of(i['t0'], fps)), min(total, frame_of(i['t1'], fps)), i) for i in items]
    cuts = sorted({0, total, *(v for a, b, _ in spans for v in (a, b) if 0 <= v <= total)})
    return [(a, b, sorted((i for s, e, i in spans if s <= a and e >= b), key=lambda i: i['layer']))
            for a, b in zip(cuts, cuts[1:])]


def build(overlays_dir, out_dir, fps, total):
    from PIL import Image

    overlays_dir, out_dir = Path(overlays_dir), Path(out_dir)
    meta = json.loads((overlays_dir / 'overlays.json').read_text(encoding='utf-8'))
    out_dir.mkdir(parents=True, exist_ok=True)
    plates, lines, names = [], ['ffconcat version 1.0'], {}
    for f0, f1, items in intervals(meta['items'], fps, total):
        key = tuple(i['file'] for i in items)
        if key not in names:
            image = Image.new('RGBA', (meta['width'], meta['height']), (0, 0, 0, 0))
            for item in items:
                image.alpha_composite(Image.open(overlays_dir / item['file']).convert('RGBA'))
            names[key] = f'plate_{len(names):03d}.png'
            image.save(out_dir / names[key])
        plates.append({'file': names[key], 'f0': f0, 'f1': f1})
        lines += [f"file '{names[key]}'", f'duration {(f1 - f0) / fps:.6f}']
    lines.append(f"file '{plates[-1]['file']}'")                  # concat demuxer requirement
    (out_dir / 'plates.json').write_text(json.dumps({'width': meta['width'], 'fps': fps, 'plates': plates}),
                                         encoding='utf-8')
    (out_dir / 'plates.ffconcat').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return plates
