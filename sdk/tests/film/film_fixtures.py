"""Tiny compiled films for the ve_doctor and compiler tests."""
import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'sdk'))
CORNER = ROOT / 'sdk/tests/fixtures/corner_column_fixture'

BASE = {
    'schema': 1,
    'meta': {'id': 'tiny_film', 'engine': 'blender', 'fps': 24, 'size': [1080, 1920], 'duration': 6.0},
    'targets': {'pier': {'boxes': [[[-1.0, -1.0, 0.0], [1.0, 1.0, 4.0]]]}},
    'beats': [{'id': 'all', 't0': 0, 't1': 6.0}],
    'shots': [{'id': 'S01', 't0': 0, 't1': 3.0, 'grammar': 'column_push', 'target': 'pier'},
              {'id': 'S02', 't0': 3.0, 't1': 6.0, 'grammar': 'sag_closeup', 'target': 'pier', 'az': [10, 2]}],
    'cues': [{'at': 0, 'verb': 'pulse', 'node': 'n', 'dur': 6.0}],
}

WORLD = '''def build_world(ctx):
    L = ctx.L
    a = L.material('a', '#808080')
    b = L.material('b', '#a06040')
    glass = L.material('glass', '#90b0c0', alpha=0.3)

    def box(name, at, size, mat=a, **flags):
        return ctx.add(L.box(name, at, size, mat, bevel=0), 'n', **flags)

    box('pier', (0, 0, 1.0), (0.8, 0.8, 2.0))
%s
'''

def film(**changes):
    data = copy.deepcopy(BASE)
    data.update(copy.deepcopy(changes))
    return data

def write(folder, data, extra=''):
    project = Path(folder)
    project.mkdir(parents=True, exist_ok=True)
    (project / 'film.json').write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
    body = ''.join(f'    {line}\n' for line in extra.splitlines())
    (project / 'scene.py').write_text(WORLD % body, encoding='utf-8')
    return project
