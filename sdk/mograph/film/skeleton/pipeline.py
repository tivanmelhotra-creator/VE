"""Reference sheet -> skeleton_blueprint.json, skeleton_3d.obj, Blender loader and overlay."""
from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np

from . import elevation, export, facade, fuse, overlay, panels, plan, view
from . import segment as S

ELEVATIONS = ('FRONT', 'RIGHT', 'BACK', 'LEFT')
MIN_MANHATTAN = 0.75
MASSES = ('plinth', 'tower', 'penthouse', 'railing', 'span', 'cradle', 'bearing', 'link')


def _palette(v, el) -> dict:
    conc = v.img[(v.mat == S.CONCRETE) & v.fg]
    b, g, r = (int(q) for q in np.median(conc, axis=0)) if len(conc) else (160, 160, 160)
    body = slice(0, el.ground)
    wood = float(((v.mat[body] == S.WOOD) & v.fg[body]).sum() / max(v.fg[body].sum(), 1))
    plinth = 'none'
    if el.plinth:
        x0, y0, x1, y1 = el.plinth
        plinth = 'wood' if (v.mat[y0:y1, x0:x1] == S.WOOD).mean() > 0.3 else 'concrete'
    return {'concrete_hex': f'#{r:02x}{g:02x}{b:02x}', 'wood_facade_ratio': round(wood, 3),
            'has_wood_louvers': wood > 0.07, 'plinth_material': plinth}


def extract(ref_path: str | Path, out_dir: str | Path, height_m: float = 0.0,
            view_names: list[str] | None = None, force: bool = False) -> dict:
    ref, out = Path(ref_path), Path(out_dir)
    img = cv2.imread(str(ref), cv2.IMREAD_COLOR)
    if img is None:
        raise FileNotFoundError(f'could not read reference image: {ref}')
    sheet = panels.split(img, view_names)
    views = {p.name: view.prepare(p) for p in sheet}
    if 'FRONT' not in views:
        raise ValueError('a FRONT view is required (name the panels with --views)')
    score = views['FRONT'].manhattan
    if score < MIN_MANHATTAN and not force:
        raise ValueError(
            f'{ref.name} is not an orthographic elevation: only {score:.0%} of its long edges are horizontal or '
            'vertical (perspective, isometric or close-up view). Give a front elevation or a '
            'FRONT|RIGHT|BACK|LEFT|TOP sheet, or pass --force.')
    els = {'FRONT': elevation.analyse(views['FRONT'])}
    front = els['FRONT']
    if not front.towers:
        raise ValueError('no building mass with repeating floor slabs was found in the FRONT view')
    pitch = float(np.median([t.pitch for t in front.towers])) / views['FRONT'].k
    for name in ELEVATIONS[1:]:
        if name in views:
            els[name] = elevation.analyse(views[name], pitch * views[name].k)
    top = plan.analyse(views['TOP']) if 'TOP' in views else None
    mods = {n: facade.analyse(views[n], els[n]) for n in els if els[n].towers}
    model = fuse.fuse(els, top, mods, height_m)

    out.mkdir(parents=True, exist_ok=True)
    boxes = np.array([e['aabb_m'] for e in model.elements])
    lo, hi = boxes.min(axis=0), boxes.max(axis=0)
    bounds = (lo[0], hi[1], lo[2], hi[3], lo[4], hi[5])
    images = {}
    for name, v in views.items():
        if name not in model.axes:
            continue
        h, w = v.img.shape[:2]
        cv2.imwrite(str(out / f'ref_{name}.png'), cv2.resize(v.img, (w // v.k, h // v.k), interpolation=cv2.INTER_AREA))
        images[name] = export.image_plane(name, model.axes[name], w, h, v.k, bounds)
    files = {'obj': out / 'skeleton_3d.obj', 'blender_loader': out / 'load_skeleton_blender.py',
             'overlay': out / 'skeleton_overlay.png', 'blueprint': out / 'skeleton_blueprint.json'}
    export.write_obj(files['obj'], model.elements)
    export.write_blender_loader(files['blender_loader'], images)
    sheet_img, support = overlay.render(views, model)
    cv2.imwrite(str(files['overlay']), sheet_img)
    model.checks['edge_support'] = support

    counts: dict = {}
    for e in model.elements:
        counts[e['class']] = counts.get(e['class'], 0) + 1
    built = [e['aabb_m'] for e in model.elements if e['class'] != 'plinth']
    b = np.array(built)
    blueprint = {
        'version': 2,
        'source_ref': str(ref),
        'panels_detected': [p.name for p in sheet],
        'frame': 'Z-up metres; +X right in FRONT, +Y away from the FRONT camera, Z=0 on the ground line',
        'dimensions_m': {'width': round(float(b[:, 1].max() - b[:, 0].min()), 2),
                         'depth': round(float(b[:, 3].max() - b[:, 2].min()), 2),
                         'height': round(float(b[:, 5].max()), 2)},
        'scale_source': 'given height' if height_m > 0.1 else f'assumed {fuse.STOREY_M} m per storey',
        'storeys': max(len(t.floors()) for t in front.towers),
        'slab_z_m': sorted({round((e['aabb_m'][4] + e['aabb_m'][5]) / 2, 2) for e in model.of('slab')}),
        'palette_hints': _palette(views['FRONT'], front),
        'counts': counts,
        'masses_3d': [dict(e, kind=e.get('kind', e['class'])) for e in model.elements if e['class'] in MASSES],
        'elements': model.elements,
        'checks': model.checks,
        'warnings': model.warnings,
        'files': {k: str(v) for k, v in files.items()},
    }
    files['blueprint'].write_text(json.dumps(blueprint, indent=1), encoding='utf-8')
    return blueprint
