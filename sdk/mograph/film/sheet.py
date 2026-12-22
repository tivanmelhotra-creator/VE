"""QA contact sheets: start, middle and end of every shot with its text plate, one sheet per render mode."""
import json
import tempfile
from pathlib import Path

from . import compiler, doctor

TILE = (270, 480)
LABEL = 30
COLUMNS = 9                                              # three shots per row

def frames_of(shot):
    return [shot['f0'], (shot['f0'] + shot['f1']) // 2, shot['f1'] - 1]

def make(project, modes=('draft', 'turbo'), out=None, keep=None):
    from PIL import Image, ImageDraw, ImageFont
    project = Path(project).resolve()
    data = compiler.compile_project(project)
    out = Path(out or project / 'build' / 'qa').resolve()
    out.mkdir(parents=True, exist_ok=True)
    fps, shots = data['render']['fps'], data['render']['shots']
    numbers = [f for s in shots for f in frames_of(s)]
    plates_dir = project / 'build' / 'plates'
    plates = json.loads((plates_dir / 'plates.json').read_text(encoding='utf-8'))['plates']
    font = ImageFont.truetype(str(doctor.SDK / 'fonts' / 'Vazirmatn-Medium.ttf'), 15)
    written = []
    with tempfile.TemporaryDirectory(prefix='ve_sheet_') as temp:
        work = Path(keep or temp)
        work.mkdir(parents=True, exist_ok=True)
        for mode in modes:
            doctor.run_bpy(doctor.SDK / 'mograph/blender/pipeline.py',
                           ['--project', str(project), '--out', str(work / 'out'), '--audio', 'none', '--mode', mode,
                            '--stills', ','.join(f'{f / fps:.5f}' for f in numbers),
                            '--size', f'{TILE[0]}x{TILE[1]}'], work / f'sheet_{mode}.log')
            rows = (len(numbers) + COLUMNS - 1) // COLUMNS
            sheet = Image.new('RGB', (COLUMNS * TILE[0] + (COLUMNS // 3 - 1) * 12, rows * (TILE[1] + LABEL)),
                              (20, 22, 26))
            draw = ImageDraw.Draw(sheet)
            for i, f in enumerate(numbers):
                shot = shots[i // 3]
                still = work / 'out' / data['meta']['id'] / mode / 'stills' / f'still_{f / fps:07.2f}.png'
                tile = Image.open(still).convert('RGBA').resize(TILE, Image.LANCZOS)
                plate = next(p for p in plates if p['f0'] <= f < p['f1'])
                tile.alpha_composite(Image.open(plates_dir / plate['file']).convert('RGBA')
                                     .resize(TILE, Image.LANCZOS))
                x = (i % COLUMNS) * TILE[0] + (i % COLUMNS) // 3 * 12
                y = (i // COLUMNS) * (TILE[1] + LABEL)
                draw.text((x + 6, y + 6), f"{shot['id']} {shot['grammar']} {f / fps:.2f}s {mode}", font=font,
                          fill=(235, 238, 242))
                sheet.paste(tile.convert('RGB'), (x, y + LABEL))
            path = out / f"{data['meta']['id']}_{mode}_sheet.jpg"
            sheet.save(path, quality=88)
            written.append(path)
    return written
