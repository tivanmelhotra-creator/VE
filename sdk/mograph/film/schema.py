"""film.json (schema 1) validation: every problem comes with a fix hint.  film.schema.json mirrors this."""
import difflib
import re

from . import blocks, camera, cues, fxspec, physics, timing

KEYS = {
    '': ('schema', 'meta', 'style', 'world', 'targets', 'beats', 'shots', 'cues', 'subs', 'chips', 'titles',
         'annotations'),
    'meta': ('id', 'title', 'engine', 'fps', 'size', 'duration', 'narration', 'disclaimer', 'fbx_time', 'template'),
    'style': ('preset', 'accent', 'light', 'backdrop', 'mood', 'grade'),
    'world': ('module', 'nodes', 'blocks', 'fx'),
    'targets': ('nodes', 'boxes', 'points'),
    'beats': ('id', 't0', 't1', 'title', 'tone', 'claim'),
    'shots': ('id', 't0', 't1', 'grammar', 'target', 'boxes', 'slide', 'az', 'el', 'lens', 'hide', 'frame',
              'ref_at'),
    'subs': ('t0', 't1', 'text'),
    'titles': ('t0', 't1', 'text', 'tone'),
    'chips': ('t0', 't1', 'text', 'tone', 'anchor', 'pos'),
    'annotations': ('lines', 'radius', 't'),
}
TONES = ('ink', 'red', 'teal', 'blue', 'amber')
FORBIDDEN = ('bpy.app.version',)

# keys that look meaningful but that no engine draws
NEVER_READ = {'count_up': ('from', 'to'), 'material_to': ('color',), 'play_clip': ('clip', 'speed'),
              'explode': ('axis',), 'implode': ('axis',)}


def problem(where, message, fix):
    return {'where': where, 'message': message, 'fix': fix}

def unknown(found, data, section, where):
    allowed = KEYS[section]
    for key in data:
        if key not in allowed:
            near = difflib.get_close_matches(key, allowed, 1, 0.0)
            found.append(problem(f'{where}.{key}'.lstrip('.'), f'unknown key "{key}"',
                                 f'rename it to "{near[0]}" or delete it'))

def validate(film):
    """List of problems; empty means the film can be compiled."""
    found = []
    if not isinstance(film, dict):
        return [problem('', 'film.json must hold an object', 'see film.schema.json')]
    unknown(found, film, '', '')
    if film.get('schema') != 1:
        found.append(problem('schema', 'schema must be 1', 'add "schema": 1'))
    meta = film.get('meta')
    if not isinstance(meta, dict):
        return found + [problem('meta', 'meta is missing', 'add meta with id, engine, fps, duration')]
    unknown(found, meta, 'meta', 'meta')
    if not re.match(r'^[a-z][a-z0-9_]{2,40}$', str(meta.get('id', ''))):
        found.append(problem('meta.id', f'bad id {meta.get("id")!r}', 'use ^[a-z][a-z0-9_]{2,40}$'))
    if meta.get('engine') not in ('blender', 'three'):
        found.append(problem('meta.engine', 'engine is required', 'set meta.engine to "blender" or "three"'))
    for key in ('fps', 'duration'):
        if isinstance(meta.get(key), bool) or not isinstance(meta.get(key), (int, float)) or meta.get(key, 0) <= 0:
            found.append(problem(f'meta.{key}', f'{key} must be a positive number', f'set meta.{key}'))
    if meta.get('fps') not in (24, 30, 60) and not any(x['where'] == 'meta.fps' for x in found):
        found.append(problem('meta.fps', f'unsupported fps {meta.get("fps")!r}', 'set meta.fps to 24, 30, or 60'))
    if 'size' in meta:
        sz = meta.get('size')
        valid_sz = (
            isinstance(sz, list) and len(sz) == 2
            and all(isinstance(v, int) and not isinstance(v, bool) and 320 <= v <= 7680 and v % 2 == 0 for v in sz)
        )
        if not valid_sz:
            found.append(problem('meta.size', f'unsupported size {sz!r} (expected even [width, height] between 320 and 7680)',
                                 'set meta.size to [1920, 1080], [1080, 1920], or [1080, 1080]'))
    for section in ('style', 'world'):
        if section in film:
            unknown(found, film[section], section, section)
    look = film.get('style') or {}
    light, backdrop = look.get('light'), look.get('backdrop')
    if light is not None and not (isinstance(light, dict) and set(light) <= {'azimuth', 'elevation'}
                                  and all(isinstance(v, (int, float)) for v in light.values())
                                  and 5 <= light.get('elevation', 45) <= 85):
        found.append(problem('style.light', f'bad light {light!r}',
                             'write {"azimuth": -45, "elevation": 45} (azimuth: negative = from the left)'))
    mood, grade = look.get('mood'), look.get('grade')
    if mood is not None and mood not in ('studio', 'golden_hour', 'twilight', 'night'):
        found.append(problem('style.mood', f'bad mood {mood!r}',
                             'set style.mood to studio, golden_hour, twilight, or night'))
    if grade is not None and grade not in ('none', 'filmic'):
        found.append(problem('style.grade', f'bad grade {grade!r}',
                             'set style.grade to none or filmic'))
    if backdrop is not None and not (isinstance(backdrop, dict) and set(backdrop) <= {'top', 'bottom'} and all(
            isinstance(v, str) and len(v) == 7 and v[0] == '#' and all(c in '0123456789abcdefABCDEF' for c in v[1:])
            for v in backdrop.values())):
        found.append(problem('style.backdrop', f'bad backdrop {backdrop!r}',
                             'write {"top": "#d8d4ca", "bottom": "#f2efe7"}'))
    for name, target in film.get('targets', {}).items():
        unknown(found, target, 'targets', f'targets.{name}')
    for name, item in film.get('annotations', {}).items():
        unknown(found, item, 'annotations', f'annotations.{name}')
    for section in ('beats', 'shots', 'subs', 'titles', 'chips'):
        for i, item in enumerate(film.get(section, [])):
            where = f'{section}[{i}]'
            unknown(found, item, section, where)
            required = {'beats': ('id', 't0', 't1'), 'shots': ('id', 't0', 't1', 'grammar')}.get(
                section, ('t0', 't1', 'text'))
            for key in required:
                if key not in item:
                    found.append(problem(where, f'"{key}" is missing', f'add {where}.{key}'))
            if item.get('tone', 'ink') not in TONES:
                found.append(problem(f'{where}.tone', 'unknown tone', f'use one of {", ".join(TONES)}'))
    if 'fx' in (film.get('world') or {}):
        found.extend(problem(*p) for p in fxspec.validate(film['world']['fx'], meta.get('engine')))
    block_problems = blocks.validate_blocks(film)
    found.extend(block_problems)
    derived_targets = blocks.expand_world_blocks(film)[0] if not block_problems else {}
    targets = {**derived_targets, **film.get('targets', {})}
    for i, shot in enumerate(film.get('shots', [])):
        where = f'shots[{i}]'
        if shot.get('grammar') not in camera.GRAMMAR:
            near = difflib.get_close_matches(str(shot.get('grammar')), list(camera.GRAMMAR), 1, 0.0)
            found.append(problem(f'{where}.grammar', f'unknown grammar {shot.get("grammar")!r}', f'use "{near[0]}"'))
        subjects = [k for k in ('target', 'boxes', 'slide') if k in shot]
        if len(subjects) != 1:
            found.append(problem(where, f'needs exactly one of target/boxes/slide, has {subjects}',
                                 'keep one subject'))
        names = shot.get('target', [])
        for name in [names] if isinstance(names, str) else names:
            if name not in targets:
                found.append(problem(f'{where}.target', f'no target "{name}"', f'add targets.{name}'))
        for key in ('el',):
            if key in shot and max(shot[key]) > camera.MAX_ELEVATION:
                found.append(problem(f'{where}.el', 'elevation above 82', 'use at most 82 degrees'))
        if 'frame' in shot:
            fv = shot['frame']
            if not (isinstance(fv, list) and len(fv) == 3 and all(
                    not isinstance(v, bool) and isinstance(v, (int, float)) and lo <= v <= hi
                    for v, (lo, hi) in zip(fv, camera.FRAME_LIMITS))):
                found.append(problem(f'{where}.frame', f'bad frame {fv!r}',
                                     'use [zoom 0.3..8, x -2..2, y -2..2], e.g. [1.6, 0.1, -0.05]'))
        if 'ref_at' in shot:
            rv = shot['ref_at']
            if isinstance(rv, bool) or not isinstance(rv, (int, float)) or not 0 <= rv <= 1:
                found.append(problem(f'{where}.ref_at', f'ref_at must be 0..1, got {rv!r}',
                                     'set the fraction of the shot that the reference image shows'))
        if 'lens' in shot:
            lv = shot['lens']
            if isinstance(lv, bool) or not isinstance(lv, (int, float)) or lv <= 0:
                found.append(problem(f'{where}.lens', f'lens must be > 0, got {lv!r}', 'set lens to a positive mm value (e.g. 50)'))
    for i, cue in enumerate(film.get('cues', [])):
        where = f'cues[{i}]'
        verb = cue.get('verb')
        if verb not in cues.VERBS:
            near = difflib.get_close_matches(str(verb), list(cues.VERBS), 1, 0.0)
            found.append(problem(f'{where}.verb', f'unknown verb {verb!r}', f'use "{near[0]}"'))
            continue
        allowed = cues.COMMON + cues.VERBS[verb][0]
        if verb == 'collapse_fracture' and not physics.has_mujoco():
            found.append(problem(f'{where}.verb', physics.NEEDS_MUJOCO, 'pip install mujoco, then compile again'))
        if 'ease' in cue:
            ease = cue['ease']
            if verb not in cues.EASED:
                found.append(problem(f'{where}.ease', f'{verb} has a fixed curve and ignores ease', 'remove "ease"'))
            elif ease not in cues.EASES:
                near = difflib.get_close_matches(str(ease), list(cues.EASES), 1, 0.0)
                found.append(problem(f'{where}.ease', f'unknown ease {ease!r}', f'use "{near[0]}"'))
        for key in cue:
            if key not in allowed:
                if key in NEVER_READ.get(verb, ()):
                    found.append(problem(f'{where}.{key}', f'"{key}" is not implemented for {verb}: it changes nothing',
                                         f'remove "{key}"'))
                    continue
                near = difflib.get_close_matches(key, allowed, 1, 0.0)
                found.append(problem(f'{where}.{key}', f'unknown key "{key}" for {verb}', f'use "{near[0]}"'))
        for key in ('at', 'node'):
            if key not in cue:
                found.append(problem(where, f'"{key}" is missing', f'add {where}.{key}'))
        if 'dur' in cue:
            dv = cue['dur']
            if isinstance(dv, bool) or not isinstance(dv, (int, float)) or dv < 0:
                found.append(problem(f'{where}.dur', f'dur must be >= 0, got {dv!r}', 'set dur to a non-negative duration in seconds'))
        # ANI-01: validate cue.node against declared blocks/tags when project is block-only
        world = film.get('world') or {}
        kinds = {b.get('id'): b.get('type') for b in world.get('blocks') or [] if isinstance(b, dict)}
        # these verbs move named parts that only some blocks have: on anything else nothing would happen
        target = kinds.get(str(cue.get('node', '')).split('.')[0])
        if verb == 'collapse_fracture' and target and target != 'fracture_tower':
            found.append(problem(f'{where}.node', f'collapse_fracture breaks a fracture_tower, not a {target}',
                                 'use verb "collapse", or make the block a fracture_tower'))
        if verb == 'sway_tmd' and 'building' in cue and kinds and not world.get('module') \
                and kinds.get(cue['building']) not in ('rc_building', 'fracture_tower'):
            found.append(problem(f'{where}.building', f'no building block "{cue["building"]}"',
                                 'use the id of an rc_building or fracture_tower block'))
        if 'node' in cue and world.get('blocks') and not world.get('module') and not block_problems:
            valid_nodes = blocks.valid_cue_nodes(film)
            node_val = str(cue['node'])
            # Allow indexed sub-node like "<id>.<tag>.0" or "<id>.0" if base is valid
            parts = node_val.split('.')
            base_ok = (node_val in valid_nodes) or (len(parts) >= 2 and parts[-1].isdigit() and '.'.join(parts[:-1]) in valid_nodes)
            if not base_ok:
                near = difflib.get_close_matches(node_val, sorted(valid_nodes), 1, 0.0)
                hint = f'use "{near[0]}"' if near else 'use a declared block id or <block_id>.<tag>'
                found.append(problem(f'{where}.node', f'unknown cue node "{node_val}"', hint))
    for i, chip in enumerate(film.get('chips', [])):
        if 'anchor' in chip and chip['anchor'] not in targets:
            found.append(problem(f'chips[{i}].anchor', f'no target "{chip["anchor"]}"',
                                 f'add targets["{chip["anchor"]}"] with a point'))
    return found

def times(film, words=None):
    """Copy of the film with every time value resolved to seconds; returns (film, problems)."""
    found, beats = [], {}
    out = dict(film)

    def resolve(value, where):
        try:
            return timing.seconds(value, beats, words)
        except (ValueError, TypeError) as exc:
            found.append(problem(where, str(exc), 'fix the time value'))
            return 0.0

    resolved = []
    for i, beat in enumerate(film.get('beats', [])):
        item = dict(beat, t0=resolve(beat.get('t0'), f'beats[{i}].t0'))
        beats[beat.get('id', str(i))] = (item['t0'], item['t0'])
        item['t1'] = resolve(beat.get('t1'), f'beats[{i}].t1')
        beats[beat.get('id', str(i))] = (item['t0'], item['t1'])
        resolved.append(item)
    out['beats'] = resolved
    for section in ('shots', 'subs', 'titles', 'chips'):
        if section in film:
            out[section] = [dict(item, t0=resolve(item.get('t0'), f'{section}[{i}].t0'),
                                 t1=resolve(item.get('t1'), f'{section}[{i}].t1'))
                            for i, item in enumerate(film[section])]
    out['cues'] = [dict(c, at=resolve(c.get('at'), f'cues[{i}].at')) for i, c in enumerate(film.get('cues', []))]
    return out, found

def lint_world(source):
    """world.module has full native Blender modeling & animation freedom (keyframes, shape keys, modifiers); keep Blender version checks in compat.py."""
    found = []
    for number, line in enumerate(source.splitlines(), 1):
        code = line.split('#')[0]
        for word in FORBIDDEN:
            if word in code:
                found.append(problem(f'world.module:{number}', f'{word} is not allowed in world.module',
                                     'move it to film.json (shots/cues) or compat.py'))
    return found
