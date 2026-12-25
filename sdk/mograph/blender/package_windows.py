"""Build the double-click Windows ZIP for a VE Blender project.  Needs Pillow (text plates).

    python3 sdk/mograph/blender/package_windows.py --project projects/<name> --out out/ve_<name>.zip
"""
import argparse
import ast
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
        for f in sorted(HERE.rglob('*')):
            rel = f.relative_to(HERE)
            if not f.is_file() or any(p in ('__pycache__', 'tests', 'windows') for p in rel.parts):
                continue
            if f.suffix in ('.py', '.json'):
                z.write(f, top + 'mograph/blender/' + rel.as_posix())
        for f in sorted(FILM.rglob('*')):
            rel = f.relative_to(FILM)
            if not f.is_file() or any(p in ('__pycache__', 'tests') for p in rel.parts):
                continue
            if f.suffix in ('.py', '.json'):
                z.write(f, top + 'mograph/film/' + rel.as_posix())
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
    missing = verify_zip_imports(out)
    if missing:
        raise RuntimeError('Packaged ZIP has unresolved mograph imports: ' + ', '.join(missing))
    return out


def verify_zip_imports(zip_path):
    """AST-check every packaged .py file to ensure all internal mograph imports exist in the ZIP."""
    with zipfile.ZipFile(zip_path, 'r') as z:
        names = set(z.namelist())
        top = next((n.split('/')[0] + '/' for n in names if '/' in n), '')
        py_files = [n for n in sorted(names) if n.startswith(top + 'mograph/') and n.endswith('.py')]
        avail = set()
        for n in py_files:
            rel = n[len(top):-3]
            mod = rel.replace('/', '.')
            avail.add(mod)
            if mod.endswith('.__init__'):
                avail.add(mod[:-9])
        missing = []
        for n in py_files:
            rel = n[len(top):-3]
            pkg_parts = rel.split('/')[:-1]
            tree = ast.parse(z.read(n).decode('utf-8'), filename=n)
            nodes_to_check = ast.walk(tree) if '/blender/' in n else tree.body
            for node in nodes_to_check:
                if isinstance(node, ast.ImportFrom):
                    if node.level > 0:
                        base_parts = pkg_parts[:len(pkg_parts) - (node.level - 1)]
                        if node.module:
                            base_parts = base_parts + node.module.split('.')
                        base_mod = '.'.join(base_parts)
                        if base_mod not in avail:
                            for alias in node.names:
                                cand = f'{base_mod}.{alias.name}' if base_mod else alias.name
                                if cand not in avail:
                                    missing.append(f'{n} -> {cand}')
                        else:
                            # If base_mod is a package (__init__.py), check submodule imports that look like modules
                            for alias in node.names:
                                sub = f'{base_mod}.{alias.name}'
                                if (top + sub.replace('.', '/') + '.py') in names or sub in avail:
                                    continue
                                # Could be a symbol inside base_mod; only flag if base_mod is an empty package
                                init_path = top + base_mod.replace('.', '/') + '/__init__.py'
                                if init_path in names and alias.name != '*':
                                    init_src = z.read(init_path).decode('utf-8')
                                    if alias.name not in init_src and sub not in avail:
                                        missing.append(f'{n} -> {sub}')
                    elif node.module and node.module.startswith('mograph.'):
                        if node.module not in avail:
                            missing.append(f'{n} -> {node.module}')
        return sorted(set(missing))


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--project', required=True)
    ap.add_argument('--out')
    ap.add_argument('--with-narration', action='store_true', help='(default) include narration audio')
    ap.add_argument('--without-narration', action='store_true', help='omit narration audio from the ZIP')
    a = ap.parse_args()
    print(build(a.project, a.out, with_narration=not a.without_narration))
