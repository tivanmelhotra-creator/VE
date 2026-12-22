#!/usr/bin/env python3
"""Render every key beat, composite the Persian overlays, and tile a labelled contact sheet."""
import argparse
import importlib.util
import json
import os
import subprocess
import sys
import types
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
SDK = HERE.parents[1] / 'sdk'


def qa_frames():
    """Read QA_FRAMES from scene.py without needing bpy."""
    for name in ('bpy', 'mathutils'):
        sys.modules.setdefault(name, types.SimpleNamespace(Vector=tuple))
    sys.path.insert(0, str(SDK))
    spec = importlib.util.spec_from_file_location('ve_scene_meta', HERE / 'scene.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.QA_FRAMES


def composite(still, t):
    meta = json.loads((HERE / 'assets/overlays/overlays.json').read_text(encoding='utf-8'))
    image = Image.open(still).convert('RGBA')
    for item in sorted(meta['items'], key=lambda i: i['layer']):
        if item['t0'] <= t < item['t1']:
            layer = Image.open(HERE / 'assets/overlays' / item['file']).convert('RGBA')
            image.alpha_composite(layer.resize(image.size, Image.LANCZOS))
    return image.convert('RGB')


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--blender', default=os.environ.get('BLENDER_BIN', 'blender'))
    ap.add_argument('--out', default=str(HERE / 'out' / 'qa'))
    ap.add_argument('--mode', default='turbo')
    ap.add_argument('--only', help='comma separated seconds to re-render')
    args = ap.parse_args()
    out = Path(args.out).resolve()
    frames = qa_frames()
    wanted = args.only or ','.join(str(t) for _, t in frames)
    subprocess.run([args.blender, '-b', '--factory-startup', '--python-exit-code', '1', '-P',
                    str(SDK / 'mograph/blender/pipeline.py'), '--', '--project', str(HERE), '--out', str(out),
                    '--mode', args.mode, '--stills', wanted], check=True, stdout=subprocess.DEVNULL)
    cols, tw, th, bar = 4, 432, 768, 40
    rows = (len(frames) + cols - 1) // cols
    sheet = Image.new('RGB', (cols * tw + (cols + 1) * 8, rows * (th + bar) + (rows + 1) * 8), (24, 27, 31))
    draw = ImageDraw.Draw(sheet)
    label = ImageFont.truetype(str(SDK / 'fonts/Vazirmatn-Bold.ttf'), 20)
    for i, (name, t) in enumerate(frames):
        x, y = 8 + (i % cols) * (tw + 8), 8 + (i // cols) * (th + bar + 8)
        sheet.paste(composite(out / 'corner_column' / args.mode / 'stills' / f'still_{t:07.2f}.png', t).resize((tw, th), Image.LANCZOS), (x, y + bar))
        draw.text((x + 8, y + 8), f'{name}   t={t:.1f}s', font=label, fill=(255, 214, 120))
    sheet.save(out / 'contact_sheet.jpg', quality=90)
    print(out / 'contact_sheet.jpg')


if __name__ == '__main__':
    main()
