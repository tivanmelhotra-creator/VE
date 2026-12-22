"""Seconds and anchors -> integer frames.  frame = floor(t * fps + 0.5), zero based, half open [f0, f1).
Blender frame = f + 1.  Python's round() (banker's rounding) is never used."""
import json
import math
import re
from pathlib import Path

ANCHOR = re.compile(r'^@([a-z][a-z0-9_]*)(\.end)?(?:([+-])(\d+(?:\.\d+)?))?$')

def frame_of(t, fps):
    return int(math.floor(t * fps + 0.5 + 1e-9))

def frame_count(duration, fps):
    return int(math.ceil(duration * fps - 1e-6))

def load_words(project):
    """Optional timing.json: {"words": [{"text", "start"}]}."""
    path = Path(project) / 'timing.json'
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding='utf-8'))['words']

def seconds(value, beats, words=None):
    """A time value: number | "@beat[.end][+-s]" | "w:word[#n]"."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    if isinstance(value, str):
        match = ANCHOR.match(value)
        if match:
            name, end, sign, offset = match.groups()
            if name not in beats:
                raise ValueError(f'{value}: no beat "{name}" (have: {", ".join(beats)})')
            t = beats[name][1 if end else 0]
            return t + (float(offset) * (1 if sign == '+' else -1) if sign else 0.0)
        if value.startswith('w:'):
            if words is None:
                raise ValueError(f'{value}: word anchors need timing.json in the project')
            word, _, nth = value[2:].partition('#')
            hits = [w['start'] for w in words if w['text'].strip('.,،؟!') == word]
            index = int(nth or 1) - 1
            if not 0 <= index < len(hits):
                raise ValueError(f'{value}: word occurs {len(hits)} times')
            return float(hits[index])
    raise ValueError(f'bad time value {value!r}: use seconds, "@beat+1.2", "@beat.end-0.5" or "w:word"')
