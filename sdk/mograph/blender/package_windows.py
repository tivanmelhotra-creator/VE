"""Build the double-click Windows ZIP for a VE Blender project.  Needs Pillow (text plates).

    python3 sdk/mograph/blender/package_windows.py --project projects/corner_column --out out/ve_corner_column.zip
"""
import argparse
import json
import math
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
WINDOWS = HERE / 'windows'
MODULES = ('__init__.py', 'compat.py', 'lib.py', 'speed.py', 'encode.py', 'plates.py', 'pipeline.py', 'adapter.py', 'blocks_bpy.py')
FILM = HERE.parent / 'film'
AUDIO = ('.mp3', '.wav', '.m4a', '.ogg')
sys.path.insert(0, str(HERE.parents[1]))
from mograph.film import compiler, plates  # noqa: E402


def crlf(path):
    data = path.read_bytes().replace(b'\r\n', b'\n').replace(b'\n', b'\r\n')
    data.decode('ascii')                     # cmd.exe and PowerShell 5.1 need pure ASCII
    return data


def version_stamp():
    try:
        return subprocess.run(['git', 'describe', '--always', '--dirty'], cwd=HERE, capture_output=True, text=True,
                              check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return 'unknown'


def build(project, out=None, with_narration=True, doctor_report=None):
    project = Path(project)
    meta = json.loads((project / 'film.json').read_text(encoding='utf-8'))['meta']
    out = Path(out or f"out/ve_{meta['id']}.zip")
    out.parent.mkdir(parents=True, exist_ok=True)
    top = out.stem + '/'
    assets = project / 'assets'
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z, tempfile.TemporaryDirectory() as tmp:
        for name in ('run_render.bat', 'render.ps1', 'README.txt'):
            z.writestr(top + name, crlf(WINDOWS / name))
        fa = WINDOWS / 'README-FA.txt'
        if fa.is_file():
            data = fa.read_bytes().replace(b'\r\n', b'\n').replace(b'\n', b'\r\n')
            if not data.startswith(b'\xef\xbb\xbf'):
                data = b'\xef\xbb\xbf' + data
            z.writestr(top + 'README-FA.txt', data)
        z.writestr(top + 'VERSION.txt', f"{meta['id']} {version_stamp()}\r\n")
        if doctor_report is not None:
            z.writestr(top + 'doctor_report.json', json.dumps(doctor_report, ensure_ascii=False, indent=2) + '\n')
        qa_dir = project / 'build' / 'qa'
        if qa_dir.is_dir():
            for f in sorted(qa_dir.glob('*.png')):
                z.write(f, top + 'qa/' + f.name)
        z.writestr(top + 'mograph/__init__.py', '')
        for name in MODULES:
            z.write(HERE / name, top + 'mograph/blender/' + name)
        for f in sorted([*FILM.glob('*.py'), *FILM.glob('*.json')]):
            z.write(f, top + 'mograph/film/' + f.name)
        if compiler.is_film(compiler.read(project)):
            compiler.compile_project(project)          # the PC has no Pillow: ship the film and its text ready
            build_dir = project / 'build'
            for f in [build_dir / 'film.compiled.json', *sorted((build_dir / 'plates').iterdir())]:
                z.write(f, top + 'project/' + f.relative_to(project).as_posix())
        for name in ('film.json', 'timing.json', 'scene.py'):
            if (project / name).is_file():
                z.write(project / name, top + 'project/' + name)
        for f in sorted(assets.rglob('*')):
            part = f.relative_to(assets)
            if not f.is_file() or part.parts[0] in ('overlays', 'plates'):
                continue
            if f.suffix.lower() in AUDIO and not with_narration:
                continue
            z.write(f, top + 'project/assets/' + part.as_posix())
        if (assets / 'overlays/overlays.json').exists():
            total = int(math.ceil(meta['duration'] * meta['fps'] - 1e-6))
            plates.build(assets / 'overlays', tmp, meta['fps'], total)
            for f in sorted(Path(tmp).iterdir()):
                z.write(f, top + 'project/assets/plates/' + f.name)
    return out


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--project', required=True)
    ap.add_argument('--out')
    ap.add_argument('--with-narration', action='store_true', help='(default) include narration audio')
    ap.add_argument('--without-narration', action='store_true', help='omit narration audio from the ZIP')
    a = ap.parse_args()
    print(build(a.project, a.out, with_narration=not a.without_narration))
