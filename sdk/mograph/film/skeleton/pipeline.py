"""Reference sheet -> skeleton_blueprint.json, skeleton_3d.obj, Blender loader and overlay."""
from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np

from . import elevation, export, facade, fuse, layers as L, overlay, panels, plan, view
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




def _cluster_coords(vals: list[float], tol: float = 0.55) -> list[float]:
    if not vals:
        return []
    s = sorted(vals)
    groups = [[s[0]]]
    for v in s[1:]:
        if v - groups[-1][-1] <= tol:
            groups[-1].append(v)
        else:
            groups.append([v])
    return [round(sum(g) / len(g), 2) for g in groups]


def _synthesize_tower_grids(elements: list[dict]) -> list[dict]:
    """Synthesize per-tower grid_x, grid_y, and per-face face_styles from fused 3D skeleton elements."""
    towers = [e for e in elements if e.get('class') == 'tower']
    if not towers:
        return []
    # Deduplicate stacked tower parts by outer XY footprint (prefer taller/lower base footprint)
    out = []
    for idx, t in enumerate(towers):
        tx0, tx1, ty0, ty1, tz0, tz1 = t['aabb_m']
        cx, cy = (tx0 + tx1) / 2.0, (ty0 + ty1) / 2.0
        # Collect elements attached to this tower's faces
        face_els = {'s': [], 'n': [], 'w': [], 'e': []}
        for e in elements:
            cls = e.get('class')
            if cls not in ('pier', 'window', 'balcony', 'louver', 'panel', 'door'):
                continue
            ex0, ex1, ey0, ey1, ez0, ez1 = e['aabb_m']
            if ez1 <= tz0 + 0.5 or ez0 >= tz1 - 0.5:
                continue
            if ex1 < tx0 - 0.8 or ex0 > tx1 + 0.8 or ey1 < ty0 - 0.8 or ey0 > ty1 + 0.8:
                continue
            # Assign to closest face
            dists = {
                's': abs(ey0 - ty0),
                'n': abs(ey1 - ty1),
                'w': abs(ex0 - tx0),
                'e': abs(ex1 - tx1),
            }
            face = min(dists, key=dists.get)
            if dists[face] <= 1.4:
                face_els[face].append(e)

        def build_axis(axis: str, lo: float, hi: float, center: float, faces: tuple[str, ...]):
            # Use piers and opening edges to infer bay boundaries
            pts = [lo, hi]
            for fc in faces:
                for e in face_els[fc]:
                    if e['class'] == 'pier':
                        a, b = (e['aabb_m'][0], e['aabb_m'][1]) if axis == 'x' else (e['aabb_m'][2], e['aabb_m'][3])
                        pts.append((a + b) / 2.0)
            grid_abs = _cluster_coords([p for p in pts if lo - 0.2 <= p <= hi + 0.2], tol=0.65)
            if len(grid_abs) < 2:
                grid_abs = [round(lo, 2), round(hi, 2)]
            else:
                grid_abs[0] = round(lo, 2)
                grid_abs[-1] = round(hi, 2)
            # Classify each bay interval on each face
            styles = {}
            for fc in faces:
                seq = []
                for k in range(len(grid_abs) - 1):
                    u0, u1 = grid_abs[k], grid_abs[k + 1]
                    span = u1 - u0
                    if span < 0.3:
                        continue
                    votes = {'louver': 0, 'balcony': 0, 'window': 0, 'panel': 0}
                    win_widths = []
                    for e in face_els[fc]:
                        cls = e['class']
                        if cls not in votes:
                            continue
                        a, b = (e['aabb_m'][0], e['aabb_m'][1]) if axis == 'x' else (e['aabb_m'][2], e['aabb_m'][3])
                        ov = min(b, u1) - max(a, u0)
                        if ov > min(0.35, span * 0.22):
                            votes[cls] += 1
                            if cls == 'window':
                                win_widths.append(b - a)
                    if votes['louver'] >= 2:
                        seq.append('louver')
                    elif votes['balcony'] >= 2 and votes['balcony'] >= votes['window'] * 0.5:
                        seq.append('balcony')
                    elif votes['window'] >= 2:
                        avg_w = sum(win_widths) / len(win_widths) if win_widths else span
                        seq.append('narrow' if (span <= 1.9 or avg_w / max(span, 0.1) < 0.52) else 'window')
                    else:
                        seq.append('wall')
                if seq:
                    styles[fc] = '|'.join(seq)
            return [round(v - center, 2) for v in grid_abs], styles

        gx, st_sn = build_axis('x', tx0, tx1, cx, ('s', 'n'))
        gy, st_we = build_axis('y', ty0, ty1, cy, ('w', 'e'))
        all_st = {**st_sn, **st_we}
        out.append({
            'id': t.get('id', f'tower_{idx}'),
            'at': [round(cx, 2), round(cy, 2), round(tz0, 2)],
            'height_m': round(tz1 - tz0, 2),
            'grid_x': gx,
            'grid_y': gy,
            'face_styles': ','.join(f'{k}:{v}' for k, v in all_st.items()),
        })
    return out


def extract(ref_path: str | Path | None, out_dir: str | Path, height_m: float = 0.0,
            view_names: list[str] | None = None, force: bool = False,
            layers_path: str | Path | None = None, grid: str = 'auto') -> dict:
    out = Path(out_dir)
    if ref_path:
        ref = Path(ref_path)
        img = cv2.imread(str(ref), cv2.IMREAD_COLOR)
        if img is None:
            raise FileNotFoundError(f'could not read reference image: {ref}')
    elif layers_path:
        ref = Path(layers_path)
        raw_layers = L.load_rgba_layers(layers_path)
        img = L.composite_layers(raw_layers)
    else:
        raise ValueError('either ref_path or layers_path must be provided')
    sheet = panels.split(img, view_names, grid=grid)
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
        'suggested_grids': _synthesize_tower_grids(model.elements),
        'elements': model.elements,
        'checks': model.checks,
        'warnings': model.warnings,
        'files': {k: str(v) for k, v in files.items()},
    }
    if layers_path:
        front_axis = model.axes.get('FRONT') if hasattr(model, 'axes') else None
        fk = views['FRONT'].k if 'FRONT' in views else 1
        layer_info = L.extract_layer_masks(layers_path, front_axis=front_axis, img_scale=fk)
        manifest_path = out / 'layers_manifest.json'
        manifest_path.write_text(json.dumps(layer_info, indent=1), encoding='utf-8')
        layers_obj = L.write_layers_wireframe_obj(
            layer_info, out / 'layers_3d.obj',
            width_m=blueprint['dimensions_m']['width'],
            depth_m=blueprint['dimensions_m']['depth'],
            height_m=blueprint['dimensions_m']['height'],
        )
        layers_ov = L.render_layers_overlay(layers_path, layer_info, out / 'layers_skeleton_overlay.png')
        blueprint['layers'] = layer_info
        blueprint['files']['layers_manifest'] = str(manifest_path)
        blueprint['files']['layers_obj'] = str(layers_obj)
        blueprint['files']['layers_overlay'] = str(layers_ov)
    files['blueprint'].write_text(json.dumps(blueprint, indent=1), encoding='utf-8')
    return blueprint
