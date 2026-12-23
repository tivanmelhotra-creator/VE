"""Closed-loop reference-vs-render matching (mograph.film match-refs).

One run = one iteration of the loop:
  1. render the matching frame of every shot that has a reference image;
  2. optionally search for the camera viewpoint the reference was drawn from (--fit-camera);
  3. measure where the render differs (silhouette, structure, detail, colour, framing);
  4. check the per-feature visual audit in <refs>/checklist.json and the ARCH doctor checks;
  5. answer PASS (exit 0), REVISE (exit 2) or STALLED (exit 3) with a worklist.

Pixel metrics locate differences; they cannot tell whether a door exists. The pass decision therefore
rests on the feature audit, which an agent with vision fills in while looking at pair_<shot>.jpg.
Each verdict is bound to the render it was made on, so it expires when the render changes.
Features where the reference itself is illogical are marked ref_error with a reason: they are built
correctly instead of copied, and may cover at most --max-excluded of the total weight.
"""

from __future__ import annotations

import copy
import hashlib
import io
import json
import math
import re
from pathlib import Path

from . import camera, compiler, doctor, three_film

IMG_EXTS = {'.png', '.jpg', '.jpeg', '.webp'}
CHECKLIST = 'checklist.json'
STATUS_VALUE = {'match': 1.0, 'partial': 0.5, 'missing': 0.0, 'unverified': 0.0}
MIN_FEATURES = 8
GRID = (6, 8)                                   # columns, rows of the hotspot map
WEIGHTS = {'shape': .30, 'structure': .25, 'detail': .20, 'color': .15, 'framing': .10}
STALL_RUNS = 3
MIN_ELEVATION = -45.0                           # references may look up at the subject
ACCENTS = ('red', 'warm', 'cool')
MIN_ACCENT_RECALL = 0.5


# ------------------------------------------------------------------ pairing
def _discover_refs(refs_dir: Path) -> list[Path]:
    if refs_dir.is_file():
        return [refs_dir]
    return sorted(p for p in refs_dir.iterdir()
                  if p.is_file() and p.suffix.lower() in IMG_EXTS and not p.stem.lower().endswith('.mask'))


def _names_shot(stem: str, shot_id: str) -> bool:
    """True when the file name holds the shot id as a whole token (S1 must not match s10)."""
    return re.search(rf'(?<![a-z0-9]){re.escape(shot_id.lower())}(?![a-z0-9])', stem.lower()) is not None


def _resolve_pairs(shots, refs_dir, explicit_map):
    """(pairs, unused reference files). Names win; the rest are matched in order."""
    if explicit_map:
        by_id = {s['id']: s for s in shots}
        for sid, path in explicit_map.items():
            if sid not in by_id:
                raise ValueError(f'--map: unknown shot id {sid!r} (shots: {", ".join(by_id)})')
            if not Path(path).is_file():
                raise ValueError(f'--map: reference image not found: {path}')
        return [(by_id[sid], Path(path)) for sid, path in explicit_map.items()], []
    if not refs_dir or not Path(refs_dir).exists():
        return [], []
    refs = _discover_refs(Path(refs_dir))
    found, used = {}, set()
    for shot in shots:
        hit = next((r for r in refs if r not in used and _names_shot(r.stem, shot['id'])), None)
        if hit:
            found[shot['id']] = hit
            used.add(hit)
    rest = iter(r for r in refs if r not in used)
    for shot in shots:
        if shot['id'] not in found:
            hit = next(rest, None)
            if hit:
                found[shot['id']] = hit
                used.add(hit)
    return [(s, found[s['id']]) for s in shots if s['id'] in found], [r for r in refs if r not in used]


# ------------------------------------------------------------------ image analysis
def _background(rgb):
    import numpy as np
    a = np.asarray(rgb, dtype=np.float32)
    border = np.concatenate([a[:4].reshape(-1, 3), a[-4:].reshape(-1, 3),
                             a[:, :4].reshape(-1, 3), a[:, -4:].reshape(-1, 3)])
    return np.median(border, axis=0)


def _fit(rgb, size):
    """Scale into size keeping the aspect ratio; pad with the image's own background."""
    from PIL import Image
    if rgb.size == size:
        return rgb
    k = min(size[0] / rgb.width, size[1] / rgb.height)
    inner = rgb.resize((max(1, round(rgb.width * k)), max(1, round(rgb.height * k))), Image.LANCZOS)
    canvas = Image.new('RGB', size, tuple(int(v) for v in _background(rgb)))
    canvas.paste(inner, ((size[0] - inner.width) // 2, (size[1] - inner.height) // 2))
    return canvas


def _backdrop(rgb):
    """Boolean map of the studio backdrop: smooth pixels that follow one soft gradient.

    A single background colour fails on graded skies, so a low-order colour surface is grown from the
    top edge (and the other smooth, light border pixels) and refitted a few times.
    """
    import numpy as np
    from PIL import Image, ImageFilter
    small = rgb.resize((270, max(1, round(270 * rgb.height / rgb.width))), Image.BILINEAR)
    a = np.asarray(small.filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float64)
    h, w = a.shape[:2]
    pad = np.pad(a, ((1, 1), (1, 1), (0, 0)), mode='edge')
    step = np.maximum.reduce([np.abs(a - n).max(axis=2) for n in
                              (pad[:-2, 1:-1], pad[2:, 1:-1], pad[1:-1, :-2], pad[1:-1, 2:])])
    smooth = step <= 5.0
    yy, xx = np.mgrid[0:h, 0:w]
    x, y = xx / w - .5, yy / h - .5
    basis = np.stack([np.ones_like(x), x, y, x * x, y * y, x * y], axis=2)
    border = np.zeros((h, w), bool)
    border[:4] = border[-4:] = border[:, :4] = border[:, -4:] = True
    top = a[:4][smooth[:4]]
    ref = np.median(top if len(top) > 20 else a[border], axis=0)
    bg = border & smooth & (np.abs(a - ref).max(axis=2) <= 28)
    for terms in (3, 6, 6, 6, 6):
        if bg.sum() < 50:
            return np.abs(np.asarray(rgb, dtype=np.float64) - ref).max(axis=2) <= 30
        coef = np.linalg.lstsq(basis[bg][:, :terms], a[bg], rcond=None)[0]
        bg = smooth & (np.abs(a - basis[..., :terms] @ coef).max(axis=2) <= 14)
    big = Image.fromarray((bg * 255).astype('uint8')).resize(rgb.size, Image.NEAREST)
    return np.asarray(big) > 127


def _mask(rgb, mask_path=None):
    """Subject mask. A hand-made <ref>.mask.png (white = subject) wins over background keying."""
    import numpy as np
    from PIL import Image, ImageFilter
    if mask_path and Path(mask_path).is_file():
        m = _fit(Image.open(mask_path).convert('RGB'), rgb.size).convert('L')
        return np.asarray(m) > 127
    m = Image.fromarray((~_backdrop(rgb) * 255).astype('uint8'))
    return np.asarray(m.filter(ImageFilter.MedianFilter(7))) > 127      # drops thin floor-grid lines


def _bbox(mask):
    import numpy as np
    ys, xs = np.nonzero(mask)
    if len(xs) < 16:
        return (0, 0, mask.shape[1], mask.shape[0])
    return (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)


def _aligned(rgb, mask, size=(192, 256)):
    """Subject cropped to its box and letterboxed, so framing is ignored but proportions are not."""
    import numpy as np
    from PIL import Image
    box = _bbox(mask)
    crop = rgb.crop(box)
    m = Image.fromarray((mask * 255).astype('uint8')).crop(box)
    k = min(size[0] / crop.width, size[1] / crop.height)
    inner = (max(1, round(crop.width * k)), max(1, round(crop.height * k)))
    at = ((size[0] - inner[0]) // 2, (size[1] - inner[1]) // 2)
    canvas = Image.new('RGB', size, tuple(int(v) for v in _background(rgb)))
    canvas.paste(crop.resize(inner, Image.BILINEAR), at)
    mc = Image.new('L', size, 0)
    mc.paste(m.resize(inner, Image.NEAREST), at)
    return np.asarray(canvas, dtype=np.float32), np.asarray(mc) > 127


def _accent_maps(a, mask):
    """Saturated pixels of the subject by colour family (cracks/arrows, wood, water/steel accents)."""
    import numpy as np
    from PIL import Image
    hsv = np.asarray(Image.fromarray(a.astype('uint8')).convert('HSV'), dtype=np.float32)
    hue, sat = hsv[..., 0] * 360 / 256, hsv[..., 1] / 255
    strong = mask & (sat > .25) & (a.max(axis=2) - a.min(axis=2) > 40)
    return {'red': strong & ((hue < 14) | (hue > 340)) & (sat > .55),
            'warm': strong & (hue >= 14) & (hue < 65),
            'cool': strong & (hue >= 140) & (hue < 260)}


def _accent_recall(a, am, b, bm, cell=16):
    """Per colour family in the reference: share of its grid cells the render also colours nearby."""
    import numpy as np

    def grid(m):
        h, w = m.shape
        return m[:h // cell * cell, :w // cell * cell].reshape(h // cell, cell, w // cell, cell).mean((1, 3)) > .12

    ref, ren = _accent_maps(a, am), _accent_maps(b, bm)
    out = {}
    for name in ACCENTS:
        want, have = grid(ref[name]), grid(ren[name])
        if want.sum() < 2:
            continue
        p = np.pad(have, 1)
        near = np.logical_or.reduce([p[1 + dy:p.shape[0] - 1 + dy, 1 + dx:p.shape[1] - 1 + dx]
                                     for dy in (-1, 0, 1) for dx in (-1, 0, 1)])
        out[name] = round(float((want & near).sum() / want.sum()), 3)
    return out


def _lab(a):
    import numpy as np
    from PIL import Image
    lab = np.asarray(Image.fromarray(a.astype('uint8')).convert('LAB'), dtype=np.float32).copy()
    lab[..., 1:] -= 256 * (lab[..., 1:] > 127)          # PIL stores a/b as signed bytes
    lab[..., 0] *= 100 / 255
    return lab


def _cells(shape):
    cols, rows = GRID
    h, w = shape[:2]
    for r in range(rows):
        for c in range(cols):
            yield c, r, (slice(r * h // rows, (r + 1) * h // rows), slice(c * w // cols, (c + 1) * w // cols))


def compare(ref_rgb, ren_rgb, ref_mask_path=None) -> dict:
    """Similarity of two equally sized RGB images: sub-scores 0..1, a 0..100 score and hotspots."""
    import numpy as np
    mr, mn = _mask(ref_rgb, ref_mask_path), _mask(ren_rgb)
    br, bn = _bbox(mr), _bbox(mn)
    ix = max(0, min(br[2], bn[2]) - max(br[0], bn[0])) * max(0, min(br[3], bn[3]) - max(br[1], bn[1]))
    area = lambda b: (b[2] - b[0]) * (b[3] - b[1])
    framing = ix / max(1, area(br) + area(bn) - ix)

    a, am = _aligned(ref_rgb, mr)
    b, bm = _aligned(ren_rgb, mn)
    shape = float((am & bm).sum()) / max(1, int((am | bm).sum()))

    def grads(x):
        gy, gx = np.gradient(x.mean(axis=2))
        mag = np.hypot(gx, gy)
        ang = (np.arctan2(gy, gx) % math.pi) / math.pi * 8
        return mag, np.minimum(ang.astype(int), 7)

    ga, oa = grads(a)
    gb, ob = grads(b)
    la, lb = _lab(a), _lab(b)
    cells, s_sum, d_sum, c_sum, w_sum = [], 0.0, 0.0, 0.0, 0.0
    for col, row, sl in _cells(a.shape):
        ea, eb = float((ga[sl] > 8).mean()), float((gb[sl] > 8).mean())
        if ea < .01 and eb < .01 and not am[sl].any() and not bm[sl].any():
            continue
        ha = np.bincount(oa[sl].ravel(), weights=ga[sl].ravel(), minlength=8)
        hb = np.bincount(ob[sl].ravel(), weights=gb[sl].ravel(), minlength=8)
        na, nb = float(np.linalg.norm(ha)), float(np.linalg.norm(hb))
        flat_a, flat_b = ea < .01, eb < .01
        struct = 1.0 if flat_a and flat_b else 0.0 if flat_a or flat_b else float(ha @ hb) / (na * nb)
        detail = 1.0 if flat_a and flat_b else (min(ea, eb) + .005) / (max(ea, eb) + .005)
        delta = float(np.linalg.norm(la[sl].reshape(-1, 3).mean(0) - lb[sl].reshape(-1, 3).mean(0)))
        color = max(0.0, 1.0 - delta / 40.0)
        weight = .15 + max(ea, eb)
        s_sum, d_sum, c_sum, w_sum = s_sum + struct * weight, d_sum + detail * weight, c_sum + color * weight, w_sum + weight
        issue = ('render_lacks_detail' if ea > eb * 1.5 + .02 else 'render_has_extra' if eb > ea * 1.5 + .02
                 else 'color_differs' if color < .6 else 'structure_differs' if struct < .7 else None)
        if issue:
            cells.append({'col': col, 'row': row, 'issue': issue,
                          'severity': round((1 - (struct + detail + color) / 3) * weight, 4)})
    norm = max(w_sum, 1e-9)
    parts = {'shape': shape, 'structure': s_sum / norm, 'detail': d_sum / norm, 'color': c_sum / norm,
             'framing': framing}
    return {'score': round(100 * sum(WEIGHTS[k] * v for k, v in parts.items()), 1),
            **{k: round(v, 3) for k, v in parts.items()},
            'hotspots': sorted(cells, key=lambda c: -c['severity'])[:6],
            'accents': _accent_recall(a, am, b, bm), 'ref_box': br, 'render_box': bn}


# ------------------------------------------------------------------ camera fit
def fit_camera(render_row, shot, compare_row, az_span=180, progress=None):
    """Coarse-to-fine search over (az, el, lens). compare_row(row) -> fitness, larger is better."""
    seen = {}

    def score(az, el, lens):
        key = (round(az, 1), round(el, 1), round(lens, 1))
        if key not in seen:
            seen[key] = compare_row(render_row(shot, *key))
        return seen[key]

    base_az, base_el = sum(shot['az']) / 2, sum(shot['el']) / 2
    best = (score(base_az, base_el, shot['lens']), base_az, base_el, float(shot['lens']))

    def consider(az, el, lens):
        nonlocal best
        s = score(az, el, lens)
        if s > best[0] + 1e-9:
            best = (s, az, el, lens)

    for az in range(-az_span, az_span, 20):
        for el in (-30, -15, 5, 18, 32, 48, 66):
            consider(az, el, best[3])
        for el in (-30, -15):                  # worm's-eye views need a wide lens to stay above ground
            consider(az, el, 24)
    for step in (8, 4, 2):
        _, az, el, lens = best
        for daz in (-step, 0, step):
            for de in (-step, 0, step):
                consider(az + daz, max(MIN_ELEVATION, min(camera.MAX_ELEVATION, el + de)), lens)
    for lens in (20, 24, 35, 50, 70, 85, 100, 135):
        consider(best[1], best[2], lens)
    return {'az': round(best[1], 1), 'el': round(best[2], 1), 'lens': round(best[3], 1),
            'fitness': round(best[0], 4), 'tried': len(seen)}


def _camera_row(compiled, shot, az, el, lens):
    """A camera_yup row that frames the shot's subject from the given viewpoint (None if underground)."""
    points = [tuple(p) for p in shot['points']]
    pose = camera.solve(points, az, el, lens)
    if el < 0 and pose.loc[2] < doctor.FLOOR_Z + 0.2:
        return None
    centre, radius = camera.sphere(points)
    near, far = camera.clip(pose, max(radius, 8.0), centre)
    loc, quat = camera.pose_yup(pose)
    return [round(v, 6) for v in (*loc, *quat, pose.lens, near, far)]


def _apply_cameras(project: Path, fits: dict) -> None:
    """Write fitted viewpoints into film.json, keeping each shot's original camera sweep."""
    path = project / 'film.json'
    film = json.loads(path.read_text(encoding='utf-8'))
    for raw in film['shots']:
        fit = fits.get(raw['id'])
        if not fit or raw.get('slide'):
            continue
        _, az, el, _ = camera.GRAMMAR[raw['grammar']]
        for key, default in (('az', az), ('el', el)):
            a, b = raw.get(key, default)
            half = (b - a) / 2
            raw[key] = [round(fit[key] - half, 1), round(fit[key] + half, 1)]
        raw['el'] = [max(MIN_ELEVATION, min(camera.MAX_ELEVATION, v)) for v in raw['el']]
        raw['lens'] = fit['lens']
    path.write_text(json.dumps(film, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')


# ------------------------------------------------------------------ audit and gate
def audit(entry: dict | None, render_sha: str, max_excluded: float) -> dict:
    """Weighted feature fidelity of one shot. Stale or unknown verdicts count as unverified."""
    features = (entry or {}).get('features') or []
    open_items, problems, total, excluded, gained = [], [], 0.0, 0.0, 0.0
    for feat in features:
        name = str(feat.get('name') or feat.get('id') or '?')
        weight = feat.get('weight', 1)
        if not isinstance(weight, (int, float)) or not math.isfinite(weight) or weight <= 0:
            problems.append(f'{name}: weight must be a positive number')
            continue
        status, note = feat.get('status', 'unverified'), str(feat.get('note') or '').strip()
        total += weight
        if status == 'ref_error':
            if len(note) >= 10:
                excluded += weight
                continue
            problems.append(f'{name}: ref_error needs a note saying why the reference is illogical')
            status = 'unverified'
        if status not in STATUS_VALUE:
            problems.append(f'{name}: unknown status {status!r}')
            status = 'unverified'
        if status != 'unverified' and feat.get('render_sha') != render_sha:
            status = 'unverified'                                       # judged on an older render
        gained += weight * STATUS_VALUE[status]
        if status != 'match':
            open_items.append({'name': name, 'status': status, 'weight': weight,
                               'critical': bool(feat.get('critical')), 'note': note})
    if len(features) < MIN_FEATURES:
        problems.append(f'inventory has {len(features)} feature(s); list at least {MIN_FEATURES} visible in the reference')
    share = excluded / total if total else 0.0
    if share > max_excluded + 1e-9:
        problems.append(f'ref_error covers {share:.0%} of the weight (limit {max_excluded:.0%})')
    fidelity = 100.0 * gained / (total - excluded) if total > excluded else 0.0
    open_items.sort(key=lambda f: (not f['critical'], -f['weight']))
    return {'fidelity': round(fidelity, 1), 'excluded_pct': round(100 * share, 1),
            'open': open_items, 'problems': problems}


def _load_checklist(path: Path, shot_ids) -> dict:
    if path.is_file():
        try:
            data = json.loads(path.read_text(encoding='utf-8'))
        except json.JSONDecodeError as exc:
            raise ValueError(f'{path} is not valid JSON: {exc}') from None
    else:
        data = {'shots': {}}
    added = [sid for sid in shot_ids if sid not in data.setdefault('shots', {})]
    for sid in added:
        data['shots'][sid] = {'features': []}
    if added:
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    return data


def lock_inventory(path: Path, checklist: dict) -> dict[str, list[str]]:
    """Once a shot has a full feature list it may grow, but not be trimmed or downgraded to pass."""
    try:
        lock = json.loads(path.read_text(encoding='utf-8'))
    except FileNotFoundError:
        lock = {}
    except json.JSONDecodeError as exc:
        raise ValueError(f'{path} is not valid JSON: {exc}') from None
    before = json.dumps(lock, sort_keys=True)
    problems = {}
    for sid, entry in checklist['shots'].items():
        now = {str(f.get('name') or f.get('id') or '?'): f for f in entry.get('features') or []}
        kept = lock.get(sid)
        if kept is None and len(now) < MIN_FEATURES:
            continue
        kept = lock.setdefault(sid, {})
        for name, old in kept.items():
            f = now.get(name)
            weight = f.get('weight', 1) if f else 0
            if f is None:
                problems.setdefault(sid, []).append(f'{name}: removed from the locked inventory')
            elif (old['critical'] and not f.get('critical')) or (
                    isinstance(weight, (int, float)) and weight < old['weight']):
                problems.setdefault(sid, []).append(f'{name}: weight or critical flag lowered after locking')
        for name, f in now.items():
            weight = f.get('weight', 1)
            if name not in kept and isinstance(weight, (int, float)):
                kept[name] = {'weight': weight, 'critical': bool(f.get('critical'))}
    if json.dumps(lock, sort_keys=True) != before:
        path.write_text(json.dumps(lock, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
    return problems


def _verdict(history: list[dict]) -> bool:
    """True when the last STALL_RUNS changed runs failed to beat the best result before them."""
    if len(history) <= STALL_RUNS:
        return False
    old, new = history[:-STALL_RUNS], history[-STALL_RUNS:]
    return all(max(h[k] for h in new) <= max(h[k] for h in old) + .5 for k in ('fidelity', 'score'))


# ------------------------------------------------------------------ sheet
def _pair_sheet(ref, ren, metrics, title):
    from PIL import Image, ImageDraw
    w, h = ref.size
    diff = Image.blend(ref, ren, .5)
    draw = ImageDraw.Draw(diff)
    x0, y0, x1, y1 = metrics['render_box']
    for i, cell in enumerate(metrics['hotspots'], 1):
        cw, ch = (x1 - x0) / GRID[0], (y1 - y0) / GRID[1]
        box = [x0 + cell['col'] * cw, y0 + cell['row'] * ch, x0 + (cell['col'] + 1) * cw, y0 + (cell['row'] + 1) * ch]
        draw.rectangle(box, outline=(230, 40, 40), width=3)
        draw.text((box[0] + 5, box[1] + 4), str(i), fill=(230, 40, 40))
    canvas = Image.new('RGB', (w * 3 + 16, h + 44), (24, 24, 28))
    text = ImageDraw.Draw(canvas)
    for i, (label, img) in enumerate((('REFERENCE', ref), ('RENDER', ren), ('OVERLAY + HOTSPOTS', diff))):
        canvas.paste(img, (i * (w + 8), 44))
        text.text((i * (w + 8) + 12, 14), label, fill=(245, 240, 225))
    text.text((12, 30), title, fill=(180, 235, 210))
    return canvas


# ------------------------------------------------------------------ one loop iteration
def build_match_refs(project: Path, refs_dir: Path | None = None, explicit_map: dict | None = None,
                     out_dir: Path | None = None, fit: bool = False, apply: bool = False,
                     min_fidelity: float = 90.0, min_score: float = 65.0, max_excluded: float = 0.10) -> dict:
    from PIL import Image

    project = Path(project).resolve()
    refs_dir = Path(refs_dir) if refs_dir else project / 'assets' / 'refs'
    out = Path(out_dir).resolve() if out_dir else project / 'build' / 'ref_diff'
    out.mkdir(parents=True, exist_ok=True)

    compiled = compiler.compile_project(project)
    pairs, unused = _resolve_pairs(compiled['render']['shots'], refs_dir, explicit_map or {})
    if not pairs:
        raise ValueError('No reference images matched to shots. Pass --refs <dir> or --map shot_id=path.')
    film = compiler.read(project)
    resolved = {s['id']: s for s in camera.resolve_shots(film)}
    w, h = compiled['meta']['size']
    size = (540, 960) if h >= w else (960, 540)
    mid = {shot['id']: (shot['f0'] + shot['f1']) // 2 for shot, _ in pairs}

    def mask_of(path):
        return path.with_name(path.stem + '.mask.png')

    def open_ref(path):
        return _fit(Image.open(path).convert('RGB'), size)

    fits = {}
    if fit:
        with three_film.ThreeFilmWorker(compiled, size=(size[0] // 2, size[1] // 2),
                                        options={'fastPreview': True}, assets_root=project) as worker:
            for shot, ref_path in pairs:
                sid = shot['id']
                small = _fit(Image.open(ref_path).convert('RGB'), (size[0] // 2, size[1] // 2))
                ref_mask = mask_of(ref_path)

                def fitness(row):
                    if row is None:
                        return -1.0
                    img = Image.open(io.BytesIO(worker.render_frame_png(mid[sid], row))).convert('RGB')
                    m = compare(small, img, ref_mask)
                    return .55 * m['shape'] + .30 * m['structure'] + .15 * m['detail']

                fits[sid] = fit_camera(lambda s, az, el, lens: _camera_row(compiled, s, az, el, lens),
                                       resolved[sid], fitness)
        if apply:
            _apply_cameras(project, fits)
            compiled = compiler.compile_project(project)

    checklist_path = (refs_dir.parent if refs_dir.is_file() else refs_dir) / CHECKLIST
    checklist_path.parent.mkdir(parents=True, exist_ok=True)
    checklist = _load_checklist(checklist_path, [s['id'] for s, _ in pairs])

    trimmed = lock_inventory(checklist_path.with_name('inventory.lock.json'), checklist)

    report_pairs, sheets = [], []
    with three_film.ThreeFilmWorker(compiled, size=size, assets_root=project) as worker:
        for shot, ref_path in pairs:
            sid = shot['id']
            row = _camera_row(compiled, resolved[sid], **{k: fits[sid][k] for k in ('az', 'el', 'lens')}) \
                if sid in fits and not apply else None
            png = worker.render_frame_png(mid[sid], row)
            sha = hashlib.sha256(png).hexdigest()[:12]
            ren = Image.open(io.BytesIO(png)).convert('RGB')
            ren.save(out / f'render_{sid}.png')
            ref = open_ref(ref_path)
            metrics = compare(ref, ren, mask_of(ref_path))
            result = audit(checklist['shots'][sid], sha, max_excluded)
            result['problems'] += trimmed.get(sid, [])
            sheet = _pair_sheet(ref, ren, metrics,
                                f'{sid} f{mid[sid]} score={metrics["score"]} fidelity={result["fidelity"]} sha={sha}')
            sheet.save(out / f'pair_{sid}.jpg', quality=92)
            sheets.append(sheet)
            report_pairs.append({'shot_id': sid, 'frame': mid[sid], 'ref_file': str(ref_path), 'render_sha': sha,
                                 'pair_image': str(out / f'pair_{sid}.jpg'), 'metrics': metrics, 'audit': result,
                                 **({'camera_fit': fits[sid]} if sid in fits else {})})

    gap = 12
    master = Image.new('RGB', (sheets[0].width, sum(s.height + gap for s in sheets) - gap), (16, 16, 20))
    for i, sheet in enumerate(sheets):
        master.paste(sheet, (0, i * (sheets[0].height + gap)))
    master.save(out / 'ref_vs_render_sheet.jpg', quality=90)

    arch = doctor.Report()
    doctor.check_architecture(arch, compiler.read(project))
    arch_errors = [f'{f["id"]} {f["where"]}: {f["message"]}' for f in arch.findings if f['level'] == 'error']

    blockers = []
    for p in report_pairs:
        sid, a, m = p['shot_id'], p['audit'], p['metrics']
        blockers += [f'{sid}: {x}' for x in a['problems']]
        if a['fidelity'] < min_fidelity:
            blockers.append(f'{sid}: feature fidelity {a["fidelity"]} < {min_fidelity:g}')
        blockers += [f'{sid}: critical feature not matched: {f["name"]} ({f["status"]})' for f in a['open'] if f['critical']]
        blockers += [f'{sid}: {name} coloured parts of the reference are missing from the render '
                     f'(found {v:.0%})' for name, v in m['accents'].items() if v < MIN_ACCENT_RECALL]
        if m['score'] < min_score:
            blockers.append(f'{sid}: pixel score {m["score"]} < {min_score:g}')
    blockers += [f'reference not used by any shot: {p.name}' for p in unused]
    blockers += arch_errors
    if fits and not apply:
        blockers.append('pairs show the fitted camera, film.json does not use it yet: rerun with --apply')

    history_path = out / 'history.json'
    try:
        history = json.loads(history_path.read_text(encoding='utf-8'))
    except (OSError, json.JSONDecodeError):
        history = []
    state = hashlib.sha256(json.dumps([[p['render_sha'] for p in report_pairs], checklist],
                                      sort_keys=True).encode()).hexdigest()[:12]
    if not history or history[-1]['state'] != state:      # re-running unchanged work is not an iteration
        history.append({'state': state,
                        'fidelity': min(p['audit']['fidelity'] for p in report_pairs),
                        'score': min(p['metrics']['score'] for p in report_pairs)})
        history_path.write_text(json.dumps(history, indent=1) + '\n', encoding='utf-8')
    status = 'PASS' if not blockers else 'STALLED' if _verdict(history) else 'REVISE'

    report = {
        'project': project.name, 'status': status, 'iteration': len(history),
        'sheet': str(out / 'ref_vs_render_sheet.jpg'), 'checklist': str(checklist_path),
        'pairs': report_pairs, 'blockers': blockers,
        'next': {'PASS': 'Show the sheet to the user.',
                 'STALLED': f'No progress in {STALL_RUNS} iterations: stop and show the user the sheet and blockers.',
                 'REVISE': 'Open each pair image. In the checklist, list the reference features and set status '
                           '(match / partial / missing / ref_error) with render_sha from this report. '
                           'Fix film.json world.blocks for everything not matched, then run match-refs again.'}[status],
    }
    (out / 'ref_vs_render_report.json').write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
    return report
