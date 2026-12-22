"""python3 -m mograph.film new | compile | doctor | sheet | render | package | blocks-doc  <project>   (PYTHONPATH=sdk)

Blender steps use BLENDER_BIN, else VE_BPY_PYTHON / this Python when it can import bpy."""
import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

from . import blocks, compiler, doctor, sheet

SDK = Path(__file__).resolve().parents[2]
ROOT = SDK.parent


def scaffold_new(project_id, dest_root=None):
    """Copy projects/_template to projects/<project_id>, clearing template flag and title."""
    if not re.match(r'^[a-z][a-z0-9_]{2,40}$', project_id):
        raise ValueError(f'bad project id {project_id!r}: use ^[a-z][a-z0-9_]{{2,40}}$')
    root = Path(dest_root) if dest_root else ROOT / 'projects'
    src = root / '_template'
    if not src.is_dir():
        src = ROOT / 'projects' / '_template'
    dst = root / project_id
    if dst.exists():
        raise FileExistsError(f'project already exists: {dst}')
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns('build', '__pycache__'))
    fp = dst / 'film.json'
    film = json.loads(fp.read_text(encoding='utf-8'))
    film['meta']['id'] = project_id
    film['meta'].pop('template', None)
    film['meta']['title'] = f'عنوان پروژه {project_id}'
    fp.write_text(json.dumps(film, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return dst


def main(argv=None):
    ap = argparse.ArgumentParser(prog='python3 -m mograph.film', description=__doc__)
    sub = ap.add_subparsers(dest='command', required=True)
    p_new = sub.add_parser('new', help='create projects/<id> from projects/_template')
    p_new.add_argument('project_id')
    p_new.add_argument('--dir', dest='dest_root', help='override projects parent folder')
    sub.add_parser('blocks-doc', help='print Markdown block table from blocks.py')
    for name in ('compile', 'doctor', 'sheet', 'render', 'package'):
        p = sub.add_parser(name)
        p.add_argument('project')
        if name == 'doctor':
            p.add_argument('--level', type=int, default=3, choices=(1, 2, 3))
            p.add_argument('--json', dest='json_out')
            p.add_argument('--work', help='keep logs and frames here')
        if name == 'sheet':
            p.add_argument('--modes', default='draft,turbo')
            p.add_argument('--out', help='folder for the sheets (default <project>/build/qa)')
        if name == 'render':
            p.add_argument('--mode', default='draft')
            p.add_argument('--out', default='out')
        if name == 'package':
            p.add_argument('--out')
            p.add_argument('--with-narration', action='store_true')
    args, extra = ap.parse_known_args(argv)
    if extra and args.command != 'render':
        ap.error(f'unknown arguments: {" ".join(extra)}')
    if args.command == 'blocks-doc':
        print(blocks.markdown_table())
        return 0
    if args.command == 'new':
        try:
            dst = scaffold_new(args.project_id, args.dest_root)
        except (ValueError, FileExistsError) as exc:
            print(f'error: {exc}', file=sys.stderr)
            return 1
        print(f'created {dst}')
        print(f'next: edit {dst / "film.json"} then run: python3 -m mograph.film doctor {dst}')
        return 0
    project = Path(args.project).resolve()
    try:
        if args.command == 'compile':
            data = compiler.compile_project(project)
            print(f"compiled {data['render']['frames']} frames, {len(data['render']['shots'])} shots -> "
                  f"{project / 'build'}")
        elif args.command == 'doctor':
            report = doctor.run(project, args.level, args.work)
            print(doctor.text(report))
            if args.json_out:
                Path(args.json_out).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
            return 1 if report['summary']['errors'] else 0
        elif args.command == 'sheet':
            for path in sheet.make(project, args.modes.split(','), args.out):
                print(path)
        elif args.command == 'render':
            compiler.compile_project(project)
            command = doctor.bpy_command(SDK / 'mograph/blender/pipeline.py',
                                         ['--project', str(project), '--out', str(Path(args.out).resolve()),
                                          '--mode', args.mode, *extra])
            if command is None:
                raise doctor.CouldNotRun('no Blender: set BLENDER_BIN or VE_BPY_PYTHON')
            return subprocess.run(command).returncode
        else:
            from ..blender import package_windows
            print(package_windows.build(project, args.out, args.with_narration))
    except doctor.CouldNotRun as exc:
        print(f'could not run: {exc}', file=sys.stderr)
        return 2
    except compiler.CompileError as exc:
        for p in exc.problems:
            print(f"{p['where']}: {p['message']} -> {p['fix']}", file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
