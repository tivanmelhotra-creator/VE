"""Persian text shaping (Pillow + libraqm) and flattening into one plate per interval of constant text.

Pillow is needed only here; Blender's Python plays the finished PNGs."""
import json
from pathlib import Path

from .timing import frame_of

W, H = 1080, 1920
COLOURS = {'ink': (31, 37, 43), 'teal': (16, 120, 108), 'red': (196, 52, 38), 'blue': (31, 79, 180),
           'amber': (190, 120, 8)}
FONTS = Path(__file__).resolve().parents[2] / 'fonts'
STYLE = {  # font, size, padding, wrap limit, radius
    'title': ('Vazirmatn-Black.ttf', 64, (30, 16), 940, 24), 'sub': ('Vazirmatn-Bold.ttf', 44, (30, 16), 900, 24),
    'chip': ('Vazirmatn-Bold.ttf', 36, (24, 8), 620, 18), 'note': ('Vazirmatn-Medium.ttf', 26, (30, 16), 940, 24)}
CENTRE = {'title': (W / 2, 165), 'sub': (W / 2, 1668), 'note': (W / 2, 1850)}
LAYER = {'title': 0, 'sub': 1, 'chip': 2, 'note': 3}

class ShapingError(RuntimeError):
    pass

def require_raqm():
    try:
        from PIL import features
    except ImportError as exc:
        raise ShapingError('Pillow is not installed; Persian text cannot be drawn') from exc
    if not features.check('raqm'):
        raise ShapingError('Pillow has no libraqm: Persian would be unjoined and reversed (no fallback is allowed)')

def font(kind):
    from PIL import ImageFont
    require_raqm()
    name, size = STYLE[kind][:2]
    return ImageFont.truetype(str(FONTS / name), size, layout_engine=ImageFont.Layout.RAQM)

def measure(kind, text):
    """(lines, box width, box height) of a text block."""
    from PIL import Image, ImageDraw
    f = font(kind)
    draw = ImageDraw.Draw(Image.new('RGBA', (8, 8)))
    _, size, pad, limit, _ = STYLE[kind]

    def width(t):
        return draw.textlength(t, font=f, direction='rtl', language='fa')

    words, lines = text.split(), []
    for word in words:
        trial = f'{lines[-1]} {word}' if lines else word
        if lines and width(trial) <= limit:
            lines[-1] = trial
        else:
            lines.append(word)
    if len(lines) == 2:                                  # balance the two lines
        best = min(range(1, len(words)), key=lambda i: max(width(' '.join(words[:i])), width(' '.join(words[i:]))))
        lines = [' '.join(words[:best]), ' '.join(words[best:])]
    line_h = int(size * 1.45)
    return lines, max(width(t) for t in lines) + pad[0] * 2, line_h * len(lines) + 12 * (len(lines) - 1) + pad[1] * 2

def rect(kind, text, centre=None):
    _, w, h = measure(kind, text)
    cx, cy = centre or CENTRE[kind]
    return (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)

def block(kind, text, tone='ink', centre=None):
    from PIL import Image, ImageDraw
    lines, box_w, box_h = measure(kind, text)
    f = font(kind)
    _, size, pad, _, radius = STYLE[kind]
    image = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    cx, cy = centre or CENTRE[kind]
    top = cy - box_h / 2
    fill = {'title': (255, 255, 255, 224), 'sub': (27, 32, 38, 232), 'chip': (255, 255, 255, 235)}.get(kind)
    colour = {'sub': (255, 255, 255), 'note': (105, 108, 112)}.get(kind, COLOURS[tone])
    if fill:
        draw.rounded_rectangle((cx - box_w / 2, top, cx + box_w / 2, top + box_h), radius, fill=fill)
    line_h = int(size * 1.45)
    for i, line in enumerate(lines):
        draw.text((cx, top + pad[1] + i * (line_h + 12) + line_h / 2), line, font=f, fill=colour + (255,),
                  anchor='mm', direction='rtl', language='fa')
    return image

def intervals(items, fps, total):
    """[(f0, f1, [items])] - zero based, half open, covering every frame exactly once."""
    spans = []
    for i in items:
        a = i['f0'] if 'f0' in i else frame_of(i['t0'], fps)
        b = i['f1'] if 'f1' in i else frame_of(i['t1'], fps)
        spans.append((max(0, a), min(total, b), i))
    cuts = sorted({0, total, *(v for a, b, _ in spans for v in (a, b) if 0 <= v <= total)})
    return [(a, b, sorted((i for s, e, i in spans if s <= a and e >= b), key=lambda i: i['layer']))
            for a, b in zip(cuts, cuts[1:])]

def build(overlays_dir, out_dir, fps, total):
    """overlays.json + PNGs -> plate PNGs, plates.json and plates.ffconcat."""
    from PIL import Image

    overlays_dir, out_dir = Path(overlays_dir), Path(out_dir)
    meta = json.loads((overlays_dir / 'overlays.json').read_text(encoding='utf-8'))
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob('plate_*.png'):
        old.unlink()
    plates, lines, names = [], ['ffconcat version 1.0'], {}
    for f0, f1, items in intervals(meta['items'], fps, total):
        key = tuple(i['file'] for i in items)
        if key not in names:
            image = Image.new('RGBA', (meta['width'], meta['height']), (0, 0, 0, 0))
            for item in items:
                image.alpha_composite(Image.open(overlays_dir / item['file']).convert('RGBA'))
            names[key] = f'plate_{len(names):03d}.png'
            image.save(out_dir / names[key], compress_level=6)
        plates.append({'file': names[key], 'f0': f0, 'f1': f1})
        lines += [f"file '{names[key]}'", f'duration {(f1 - f0) / fps:.6f}']
    lines.append(f"file '{plates[-1]['file']}'")                  # concat demuxer requirement
    (out_dir / 'plates.json').write_text(json.dumps({'width': meta['width'], 'fps': fps, 'plates': plates}),
                                         encoding='utf-8')
    (out_dir / 'plates.ffconcat').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return plates

def render(texts, build_dir, fps, total):
    """texts: [{'kind', 'text', 'tone', 'f0', 'f1', 'centre'}] -> build_dir/{overlays,plates}."""
    require_raqm()
    over = Path(build_dir) / 'overlays'
    over.mkdir(parents=True, exist_ok=True)
    for old in over.glob('*.png'):
        old.unlink()
    items, done = [], {}
    for t in texts:
        key = (t['kind'], t['text'], t.get('tone', 'ink'), tuple(round(v) for v in t.get('centre') or ()))
        if key not in done:
            done[key] = f"{t['kind']}_{len(done):03d}.png"
            image = block(t['kind'], t['text'], t.get('tone', 'ink'), t.get('centre'))
            image.quantize(colors=128, method=2).save(over / done[key])      # 2 = FASTOCTREE
        items.append({'file': done[key], 'f0': t['f0'], 'f1': t['f1'], 'layer': LAYER[t['kind']]})
    (over / 'overlays.json').write_text(json.dumps({'width': W, 'height': H, 'items': items}), encoding='utf-8')
    return build(over, Path(build_dir) / 'plates', fps, total)
