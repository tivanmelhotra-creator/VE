"""Shared helpers for the film tests: a tiny project and a pipeline runner.

The pipeline runs with BLENDER_BIN (a Blender executable) when set, else with this Python's `bpy` module."""
import json
import os
import shlex
import struct
import subprocess
import sys
import wave
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BLENDER_DIR = ROOT / 'sdk/mograph/blender'
PIPELINE = BLENDER_DIR / 'pipeline.py'
FILM_ID = 'demo_film'
SECONDS = 5.0                       # 120 frames at 24 fps, 60 in smoke mode

SCENE = '''from mathutils import Vector

from mograph.blender import lib as L

DURATION = %r
FBX_TIME = 0.0
BEATS = [('all', 0.0, DURATION)]
QA_FRAMES = [('start', 0.0)]


def build(project):
    scene = L.reset()
    scene.frame_start, scene.frame_end = 1, int(DURATION * 24)
    L.studio()
    mat = L.material('concrete', '#8a8d91')
    box = L.box('column', (0, 0, 1), (1, 1, 2), mat)
    box['ghost'], box['blink'] = 0.0, 0.0
    cam = L.camera()
    cam.location = (6, -8, 4)
    cam.rotation_euler = (Vector((0, 0, 1)) - cam.location).to_track_quat('-Z', 'Y').to_euler()
    return scene
''' % SECONDS


def write_png(path, width, height, rgba):
    """A solid RGBA image without Pillow (Blender's Python has none)."""
    row = b'\0' + bytes(rgba) * width

    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))

    path.write_bytes(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 6, 0, 0, 0))
                     + chunk(b'IDAT', zlib.compress(row * height)) + chunk(b'IEND', b''))


def write_wav(path, seconds, rate=8000):
    with wave.open(str(path), 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b''.join(struct.pack('<h', 6000 if (i // 20) % 2 else -6000) for i in range(int(rate * seconds))))


def make_project(folder, narration=True):
    project = Path(folder) / 'project'
    (project / 'assets/overlays').mkdir(parents=True)
    meta = {'id': FILM_ID, 'engine': 'blender', 'fps': 24, 'size': [180, 320], 'duration': SECONDS,
            'narration': 'assets/narration.wav'}
    (project / 'film.json').write_text(json.dumps({'schema': 1, 'meta': meta}), encoding='utf-8')
    (project / 'scene.py').write_text(SCENE, encoding='utf-8')
    write_png(project / 'assets/overlays/title.png', 180, 320, (20, 20, 20, 60))
    (project / 'assets/overlays/overlays.json').write_text(json.dumps(
        {'width': 180, 'height': 320, 'items': [{'file': 'title.png', 't0': 0, 't1': SECONDS, 'layer': 0}]}),
        encoding='utf-8')
    if narration:
        write_wav(project / 'assets/narration.wav', SECONDS)
    return project


def command(project, out, *extra):
    blender = os.environ.get('BLENDER_BIN')
    head = ([*shlex.split(blender, posix=os.name != 'nt'), '-b', '--factory-startup', '--python-exit-code', '1', '-P']
            if blender else [sys.executable])
    return [*head, str(PIPELINE), '--', '--project', str(project), '--out', str(out), '--mode', 'smoke', *extra]


def run(project, out, *extra, env=None):
    """(exit code, output, job_result.json)"""
    done = subprocess.run(command(project, out, *extra), capture_output=True, text=True, errors='replace',
                          env={**os.environ, **(env or {})}, timeout=600)
    result = Path(out) / FILM_ID / 'smoke/job_result.json'
    data = json.loads(result.read_text(encoding='utf-8')) if result.exists() else {}
    return done.returncode, done.stdout + done.stderr, data


def frames(out):
    return {f.name: f.stat().st_mtime_ns for f in (Path(out) / FILM_ID / 'smoke/frames').glob('f*.png')}
