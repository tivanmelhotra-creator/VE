"""Compiled film -> bpy scene: the world module builds geometry, then the baked camera and cue channels
are written as plain LINEAR keyframes (no handlers), so the saved .blend stays editable.

world.module contract:  build_world(ctx) creates geometry and registers it with ctx.add(obj, *nodes)."""
import importlib.util
import math
from pathlib import Path

import bpy

from ..film import compiler, cues
from . import blocks_bpy, compat, fx_bpy
from . import lib as L

class Context:
    def __init__(self, project):
        self.project = Path(project)
        self.parts_dir = self.project / 'assets' / 'parts'
        self.L = L
        self.entries = {}                                   # object name -> (object, [nodes])

    def add(self, obj, *nodes, annotation=False, column=False):
        entry = self.entries.setdefault(obj.name, (obj, []))
        entry[1].extend(n for n in nodes if n not in entry[1])
        if annotation:
            obj['ve_note'] = 1
        if column:
            obj['ve_column'] = 1
            obj['ve_rest'] = tuple(obj.location)
        return obj

def load_module(path):
    spec = importlib.util.spec_from_file_location('ve_world', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def _linear(owner, constant=False):
    for curve in compat.fcurves(owner):
        for point in curve.keyframe_points:
            point.interpolation = 'CONSTANT' if constant else 'LINEAR'

def _keys(obj, path, keys, value=lambda v: v, index=-1):
    """keys: sparse [[frame0, v]] from cues.sparse."""
    for f, v in keys:
        setattr(obj, path, value(v))
        obj.keyframe_insert(path, frame=f + 1, index=index)

def _rigid_keys(obj, tracks, body, pivot, total):
    """Turn position and orientation about a 3D point, then translate: many objects move as one body.
    ``body`` (the block's / storey's own cues) moves the position; ``tracks`` (everything) turns the part.
    A 4th pivot element means scale pulls the position toward the point too (scale_to on a whole block)."""
    from mathutils import Euler, Vector
    rx, ry, rz = (cues.dense(tracks[k], total) if k in tracks else [0.0] * total for k in ('rot_x', 'rot_y', 'rot_z'))
    bx, by, bz = (cues.dense(body[k], total) if k in body else [0.0] * total for k in ('rot_x', 'rot_y', 'rot_z'))
    loc = cues.dense(tracks['loc'], total) if 'loc' in tracks else [(0.0, 0.0, 0.0)] * total
    size = cues.dense(body['scale'], total) if len(pivot) == 4 and 'scale' in body else [1.0] * total
    centre, base, previous = Vector(pivot[:3]), obj.location.copy(), obj.rotation_euler.copy()
    orientation = previous.to_matrix()
    places, angles = [], []
    for f in range(total):
        turn = Euler((rx[f], ry[f], rz[f]), 'XYZ').to_matrix()
        swing = Euler((bx[f], by[f], bz[f]), 'XYZ').to_matrix()
        places.append(tuple(centre + swing @ ((base - centre) * size[f]) + Vector(loc[f])))
        previous = (turn @ orientation).to_euler('XYZ', previous)
        angles.append(tuple(previous))
    _keys(obj, 'location', cues.sparse(places))
    _keys(obj, 'rotation_euler', cues.sparse(angles))

def _painted(obj, kids):
    """obj plus the descendants that are not registered on their own.  Blender inherits transforms from a
    parent but not hide_render or the ghost / blink properties, so a group's channels are keyed on each."""
    out = [obj]
    for child in kids.get(obj.name, ()):
        out += _painted(child, kids)
    return out

def apply_channels(ctx, channels, total, pivots=None):
    cache, bodies, kids = {}, {}, {}
    for child in bpy.data.objects:
        if child.parent is not None and child.name not in ctx.entries:
            kids.setdefault(child.parent.name, []).append(child)
    for obj, nodes in ctx.entries.values():
        key = tuple(nodes)
        if key not in cache:
            tracks = cues.merged(channels, nodes, total)
            visible = tracks.get('visible', [1] * total)
            grow, scale = tracks.get('grow'), tracks.get('scale')
            if grow or scale or 'visible' in tracks:
                visible = [int(visible[f] and (not grow or grow[f] > 0.001) and (not scale or scale[f] > 0.02))
                           for f in range(total)]
                tracks['visible'] = visible
            cache[key] = {name: cues.sparse(data) for name, data in tracks.items()}
        tracks = cache[key]
        painted = _painted(obj, kids) if tracks else [obj]
        for target in painted:
            if 'visible' in tracks:
                for path in ('hide_render', 'hide_viewport'):
                    _keys(target, path, tracks['visible'], lambda v: not v)
            for name in ('ghost', 'blink'):
                if name in tracks:
                    for f, v in tracks[name]:
                        target[name] = float(v)
                        target.keyframe_insert(f'["{name}"]', frame=f + 1)
            if target is not obj:
                _linear(target)
        base_loc, base_rot, base_scale = obj.location.copy(), obj.rotation_euler.copy(), obj.scale.copy()
        pivot, body = None, {}
        turns = any(k in tracks for k in ('rot_x', 'rot_y', 'rot_z'))
        names = [name for n in nodes for name in cues.chain(n) if name in (pivots or {})]
        if names and obj.parent is None:
            pivot = pivots[max(names, key=lambda name: name.count('.'))]   # a storey's pivot before the block's
            # only the block's and storey's cues move the body; a part's own cues stay about its origin
            owners = (names[0].split('.')[0], *names)
            if owners not in bodies:
                bodies[owners] = {k: cues.sparse(d) for k, d in cues.merged(channels, owners, total).items()}
            body = bodies[owners]
            if not ({'rot_x', 'rot_y', 'rot_z'} & set(body) or len(pivot) == 4 and 'scale' in body):
                pivot = None
        rigid = pivot is not None and len(pivot) >= 3
        if rigid:
            _rigid_keys(obj, tracks, body, pivot, total)
        elif 'rot_z' in body and pivot is not None:
            cx, cy = pivot[0], pivot[1]
            dx, dy = base_loc.x - cx, base_loc.y - cy
            if abs(dx) > 1e-5 or abs(dy) > 1e-5:
                rot_dense = cues.dense(body['rot_z'], total)
                loc_dense = cues.dense(tracks['loc'], total) if 'loc' in tracks else [(0.0, 0.0, 0.0)] * total
                comb = []
                for f in range(total):
                    ang = rot_dense[f]
                    ca, sa = math.cos(ang), math.sin(ang)
                    lx, ly, lz = loc_dense[f]
                    comb.append((cx + dx * ca - dy * sa + lx, cy + dx * sa + dy * ca + ly, base_loc.z + lz))
                _keys(obj, 'location', cues.sparse(comb))
            elif 'loc' in tracks:
                _keys(obj, 'location', tracks['loc'], lambda v: [a + b for a, b in zip(base_loc, v)])
        elif 'loc' in tracks:
            _keys(obj, 'location', tracks['loc'], lambda v: [a + b for a, b in zip(base_loc, v)])
        if turns and not rigid:
            rx_d = cues.dense(tracks['rot_x'], total) if 'rot_x' in tracks else [0.0] * total
            ry_d = cues.dense(tracks['rot_y'], total) if 'rot_y' in tracks else [0.0] * total
            rz_d = cues.dense(tracks['rot_z'], total) if 'rot_z' in tracks else [0.0] * total
            eul = [(base_rot.x + rx_d[f], base_rot.y + ry_d[f], base_rot.z + rz_d[f]) for f in range(total)]
            _keys(obj, 'rotation_euler', cues.sparse(eul))
        grow = tracks.get('grow')
        if grow and obj.get('ve_grow_x'):                   # flat arrows stretch along their own X
            _keys(obj, 'scale', grow, lambda v: (base_scale.x * max(0.02, v), base_scale.y, base_scale.z))
        elif grow and obj.type == 'CURVE':
            _keys(obj.data, 'bevel_factor_end', grow)
            _linear(obj.data)
        elif grow and not obj.get('ve_tip'):
            start = next((f for f, v in grow if v > 0), 0)
            full = next((f for f, v in grow if v >= 1 and f >= start), total - 1)
            if full > start:
                mod = obj.modifiers.new('grow', 'BUILD')
                mod.frame_start, mod.frame_duration = start + 1, full - start
                mod.use_random_order = False
        if 'scale' in tracks:
            _keys(obj, 'scale', tracks['scale'], lambda v: [a * v for a in base_scale])
        if grow and obj.get('ve_tip'):
            if obj.get('ve_tip_delta') and 'loc' not in tracks:  # ride glued to the leading end of the growing stem
                dx, dy, dz = obj['ve_tip_delta']
                _keys(obj, 'location', grow, lambda v: (base_loc.x + (v - 1.0) * dx,
                                                        base_loc.y + (v - 1.0) * dy,
                                                        base_loc.z + (v - 1.0) * dz))
            else:                                                # fallback: appear when the stem arrives
                first = next((f for f, v in grow if v >= 1), total - 1)
                shown = cues.dense(tracks['visible'], total)
                shown = [int(v and f >= first) for f, v in enumerate(shown)]
                for target in painted:
                    for path in ('hide_render', 'hide_viewport'):
                        _keys(target, path, cues.sparse(shown), lambda v: not v)
        if 'sag' in tracks and obj.type == 'MESH' and obj.data.shape_keys:
            block = obj.data.shape_keys.key_blocks['sag']
            for f, v in tracks['sag']:
                block.value = v
                block.keyframe_insert('value', frame=f + 1)
            _linear(obj.data.shape_keys)
        _linear(obj)

def bake_camera(data):
    render = data['render']
    camera = L.camera()
    camera.data.shift_y = render['shift_y']
    camera.rotation_mode = 'QUATERNION'
    for f, row in enumerate(render['camera']):
        camera.location = row[0:3]
        camera.rotation_quaternion = row[3:7]
        camera.data.lens, camera.data.clip_start, camera.data.clip_end = row[7:10]
        camera.keyframe_insert('location', frame=f + 1)
        camera.keyframe_insert('rotation_quaternion', frame=f + 1)
        for path in ('lens', 'clip_start', 'clip_end'):
            camera.data.keyframe_insert(path, frame=f + 1)
    _linear(camera)
    _linear(camera.data)

def bake_cyc(data):
    centre = bpy.data.objects['cyc_centre']
    for shot in data['render']['shots']:
        radius = max(shot['radius'], 1.0)
        centre.location = (shot['centre'][0], shot['centre'][1], 0.0)
        centre.scale = (radius, radius, radius)
        centre.keyframe_insert('location', frame=shot['f0'] + 1)
        centre.keyframe_insert('scale', frame=shot['f0'] + 1)
    _linear(centre, constant=True)

def build(project, data=None):
    """Returns (scene, context, compiled data)."""
    project = Path(project)
    data = data or compiler.load(project)
    render = data['render']
    scene = L.reset()
    scene.render.fps = L.FPS = render['fps']
    scene.frame_start, scene.frame_end = 1, render['frames']
    L.studio(look=data['render'].get('style'))
    ctx = Context(project)
    if render.get('blocks'):
        blocks_bpy.build_blocks(ctx, render['blocks'], look=data['render'].get('style'))
    mod_path = project / render['module']
    world_mod = load_module(mod_path) if mod_path.is_file() else None
    if world_mod is not None and hasattr(world_mod, 'build_world'):
        world_mod.build_world(ctx)
    bpy.context.view_layer.update()
    for obj, _ in ctx.entries.values():
        obj['tex_off'] = tuple(obj.matrix_world.translation)
    apply_channels(ctx, {node: {ch: cues.dense(k, render['frames']) for ch, k in tracks.items()}
                         for node, tracks in render['channels'].items()}, render['frames'], pivots=render.get('pivots'))
    bake_camera(data)
    bake_cyc(data)
    if render.get('fx'):
        fx_bpy.build_fx(scene, ctx, render['fx'], render['frames'])
    if world_mod is not None and hasattr(world_mod, 'build_blender_fx'):
        world_mod.build_blender_fx(scene, ctx, data)
    scene.frame_set(1)
    return scene, ctx, data
