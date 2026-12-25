"""world.fx validation.  The builders and their defaults are read from ../blender/fx_bpy.py (which needs bpy
to import), so a typo is reported at compile time and there is no second list to keep in step."""
import ast
import difflib
import math
from functools import lru_cache
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1] / 'blender' / 'fx_bpy.py'
ANY_LENGTH = ('strike_frames',)


@lru_cache(maxsize=1)
def builders():
    """{fx type: {parameter: default}}"""
    tree = ast.parse(SOURCE.read_text(encoding='utf-8'))
    table = next(n.value for n in tree.body
                 if isinstance(n, ast.Assign) and getattr(n.targets[0], 'id', '') == 'BUILDERS')
    funcs = {n.name: n.args for n in tree.body if isinstance(n, ast.FunctionDef)}
    out = {}
    for key, value in zip(table.keys, table.values):
        args = funcs[value.id].args[1:]                    # [0] is the scene
        out[key.value] = {a.arg: eval(compile(ast.Expression(d), str(SOURCE), 'eval'), {'math': math})
                          for a, d in zip(args, funcs[value.id].defaults[-len(args):])}
    return out


def _number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _wrong(name, value, default):
    """What the value should look like, or None when it is fine."""
    if isinstance(default, bool):
        return None if isinstance(value, bool) else 'true or false'
    if _number(default):
        return None if _number(value) else 'a number'
    if isinstance(default, str):
        return None if isinstance(value, str) else 'a string'
    if isinstance(default, tuple):
        size = None if name in ANY_LENGTH else len(default)
        if isinstance(value, list) and all(map(_number, value)) and size in (None, len(value)):
            return None
        return f'a list of {size or "frame"} numbers'
    return None


def validate(fx, engine):
    """[(where, message, fix)] for film.json -> world.fx."""
    if not isinstance(fx, list):
        return [('world.fx', 'fx must be a list', 'write [{"type": "rain"}]')]
    found = []
    if fx and engine == 'three':
        found.append(('world.fx', 'the three engine does not draw world.fx: the effects would silently be missing',
                      'set meta.engine to "blender" or delete world.fx'))
    for i, spec in enumerate(fx):
        where = f'world.fx[{i}]'
        kind = spec.get('type') if isinstance(spec, dict) else None
        if not isinstance(kind, str) or kind not in builders():
            near = difflib.get_close_matches(str(kind), list(builders()), 1, 0.0)
            found.append((f'{where}.type', f'unknown fx type {kind!r}', f'use "{near[0]}"'))
            continue
        params = builders()[kind]
        allowed = ['type', 'id', *params] + [t for t, f in (('t0', 'f0'), ('t1', 'f1')) if f in params]
        for key, value in spec.items():
            if key in ('type', 'id'):
                continue
            if key not in allowed:
                near = difflib.get_close_matches(key, allowed, 1, 0.0)
                found.append((f'{where}.{key}', f'unknown key "{key}" for {kind}', f'use "{near[0]}"'))
                continue
            expected = 'a time in seconds' if key in ('t0', 't1') and not _number(value) else (
                None if key in ('t0', 't1') else _wrong(key, value, params[key]))
            if expected:
                found.append((f'{where}.{key}', f'{key} must be {expected}, got {value!r}', f'set {key} to {expected}'))
    return found
