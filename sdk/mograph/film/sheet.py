"""QA contact sheets: per-shot 540x960 3-tile sheets, overview sheet, and text/JSON QA metrics."""
import json
import math
import tempfile
from pathlib import Path

from . import compiler, doctor

TILE = (270, 480)
SHOT_TILE = (540, 960)
LABEL = 30
SHOT_LABEL = 36
SHOT_GAP = 8
COLUMNS = 9                                              # three shots per row


def frames_of(shot):
    return [shot['f0'], (shot['f0'] + shot['f1']) // 2, shot['f1'] - 1]


def _box_gap_px(box_a, box_b):
    if not box_a or not box_b:
        return None
    dx = max(0.0, float(box_a[0] - box_b[2]), float(box_b[0] - box_a[2]))
    dy = max(0.0, float(box_a[1] - box_b[3]), float(box_b[1] - box_a[3]))
    return round(math.hypot(dx, dy), 1)


def analyze_shot_frames(frames_rgb, plates_rgba=None):
    """Compute non-vision QA metrics for a shot's 3 keyframes (start, mid, end)."""
    from PIL import Image, ImageChops, ImageStat

    coverages = []
    gaps = []
    for idx, frame in enumerate(frames_rgb):
        rgb = frame.convert('RGB')
        w, h = rgb.size
        corners = [
            rgb.getpixel((0, 0)),
            rgb.getpixel((w - 1, 0)),
            rgb.getpixel((0, h - 1)),
            rgb.getpixel((w - 1, h - 1)),
        ]
        bg_color = tuple(int(round(sum(c[ch] for c in corners) / 4.0)) for ch in range(3))
        bg_img = Image.new('RGB', (w, h), bg_color)
        diff_l = ImageChops.difference(rgb, bg_img).convert('L')
        mask = diff_l.point(lambda p: 255 if p > 18 else 0)
        hist = mask.histogram()
        fg_pixels = hist[255] if len(hist) > 255 else 0
        coverages.append(100.0 * fg_pixels / max(1, w * h))
        subj_box = mask.getbbox()

        if plates_rgba and idx < len(plates_rgba) and plates_rgba[idx] is not None:
            pl = plates_rgba[idx].convert('RGBA')
            if pl.size != (w, h):
                pl = pl.resize((w, h), Image.LANCZOS)
            alpha_mask = pl.getchannel('A').point(lambda a: 255 if a > 20 else 0)
            label_box = alpha_mask.getbbox()
            gap = _box_gap_px(subj_box, label_box)
            if gap is not None:
                gaps.append(gap)

    motions = []
    for a, b in zip(frames_rgb, frames_rgb[1:]):
        diff = ImageChops.difference(a.convert('RGB'), b.convert('RGB'))
        mean_rgb = ImageStat.Stat(diff).mean
        motions.append(100.0 * (sum(mean_rgb) / 3.0) / 255.0)

    return {
        'subject_coverage_pct': round(sum(coverages) / max(1, len(coverages)), 2),
        'label_gap_px': round(min(gaps), 1) if gaps else None,
        'motion_score': round(sum(motions) / max(1, len(motions)), 3),
    }


def _format_metrics_text(meta_id, mode, shot_metrics):
    lines = [f"QA Metrics: {meta_id} ({mode})", ""]
    for s in shot_metrics:
        gap_str = f"{s['label_gap_px']}px" if s['label_gap_px'] is not None else "n/a"
        lines.append(
            f"- {s['id']} ({s['grammar']}): "
            f"subject_coverage={s['subject_coverage_pct']}%, "
            f"label_gap={gap_str}, "
            f"motion_score={s['motion_score']}"
        )
    return "\n".join(lines) + "\n"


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
    shot_font = ImageFont.truetype(str(doctor.SDK / 'fonts' / 'Vazirmatn-Medium.ttf'), 20)
    written = []
    with tempfile.TemporaryDirectory(prefix='ve_sheet_') as temp:
        work = Path(keep or temp)
        work.mkdir(parents=True, exist_ok=True)
        engine = data.get('meta', {}).get('engine', 'blender')
        for mode in modes:
            still_dir = work / 'out' / data['meta']['id'] / mode / 'stills'
            if engine == 'three':
                from . import three_film
                out_paths = [still_dir / f'still_{f / fps:07.2f}.png' for f in numbers]
                three_film.render_frame_list(data, numbers, out_paths, size=SHOT_TILE,
                                             options={'fastPreview': mode in ('draft', 'preview', 'turbo'), 'mode': mode},
                                             assets_root=project)
            else:
                doctor.run_bpy(doctor.SDK / 'mograph/blender/pipeline.py',
                               ['--project', str(project), '--out', str(work / 'out'), '--audio', 'none', '--mode', mode,
                                '--stills', ','.join(f'{f / fps:.5f}' for f in numbers),
                                '--size', f'{SHOT_TILE[0]}x{SHOT_TILE[1]}'], work / f'sheet_{mode}.log')

            # Overview sheet (270x480 tiles)
            rows = (len(numbers) + COLUMNS - 1) // COLUMNS
            sheet = Image.new('RGB', (COLUMNS * TILE[0] + (COLUMNS // 3 - 1) * 12, rows * (TILE[1] + LABEL)),
                              (20, 22, 26))
            draw = ImageDraw.Draw(sheet)

            shot_metrics = []
            for s_idx, shot in enumerate(shots):
                shot_frames = frames_of(shot)
                shot_sheet = Image.new(
                    'RGB',
                    (3 * SHOT_TILE[0] + 2 * SHOT_GAP, SHOT_TILE[1] + SHOT_LABEL),
                    (20, 22, 26),
                )
                sdraw = ImageDraw.Draw(shot_sheet)
                raw_frames = []
                raw_plates = []
                for k, f in enumerate(shot_frames):
                    i = s_idx * 3 + k
                    still = still_dir / f'still_{f / fps:07.2f}.png'
                    hi_rgb = Image.open(still).convert('RGB').resize(SHOT_TILE, Image.LANCZOS)
                    plate = next((p for p in plates if p['f0'] <= f < p['f1']), None)
                    plate_rgba = (
                        Image.open(plates_dir / plate['file']).convert('RGBA').resize(SHOT_TILE, Image.LANCZOS)
                        if plate is not None else None
                    )
                    raw_frames.append(hi_rgb)
                    raw_plates.append(plate_rgba)

                    hi_comp = hi_rgb.convert('RGBA')
                    if plate_rgba is not None:
                        hi_comp.alpha_composite(plate_rgba)
                    sx = k * (SHOT_TILE[0] + SHOT_GAP)
                    sdraw.text(
                        (sx + 10, 8),
                        f"{shot['id']} {shot['grammar']} {f / fps:.2f}s {mode}",
                        font=shot_font,
                        fill=(235, 238, 242),
                    )
                    shot_sheet.paste(hi_comp.convert('RGB'), (sx, SHOT_LABEL))

                    tile = hi_comp.resize(TILE, Image.LANCZOS)
                    x = (i % COLUMNS) * TILE[0] + (i % COLUMNS) // 3 * 12
                    y = (i // COLUMNS) * (TILE[1] + LABEL)
                    draw.text((x + 6, y + 6), f"{shot['id']} {shot['grammar']} {f / fps:.2f}s {mode}",
                              font=font, fill=(235, 238, 242))
                    sheet.paste(tile.convert('RGB'), (x, y + LABEL))

                shot_path = out / f"{data['meta']['id']}_{mode}_shot_{shot['id']}.jpg"
                shot_sheet.save(shot_path, quality=90)
                written.append(shot_path)

                m = analyze_shot_frames(raw_frames, raw_plates)
                shot_metrics.append({'id': shot['id'], 'grammar': shot['grammar'], **m})

            overview_path = out / f"{data['meta']['id']}_{mode}_sheet.jpg"
            sheet.save(overview_path, quality=88)
            written.append(overview_path)

            metrics_json = out / f"{data['meta']['id']}_{mode}_metrics.json"
            metrics_json.write_text(
                json.dumps({'id': data['meta']['id'], 'mode': mode, 'shots': shot_metrics}, indent=2),
                encoding='utf-8',
            )
            written.append(metrics_json)

            metrics_txt = out / f"{data['meta']['id']}_{mode}_metrics.txt"
            metrics_txt.write_text(_format_metrics_text(data['meta']['id'], mode, shot_metrics), encoding='utf-8')
            written.append(metrics_txt)

    return written
