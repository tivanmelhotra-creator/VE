"""python3 -m mograph.film new | compile | doctor | sheet | ref-points | match-refs | render | package | blocks-doc  <project>   (PYTHONPATH=sdk)

Blender steps use BLENDER_BIN, else VE_BPY_PYTHON / this Python when it can import bpy."""
import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

from . import blocks, compiler, doctor, ortho_sheet, ortho_skeleton, ref_diff, ref_pose, sheet

SDK = Path(__file__).resolve().parents[2]
ROOT = SDK.parent


RENDER_TARGET_QUESTION = (
    'Where will this video be rendered?\n'
    ' A) In the cloud / agent sandbox -> Three.js   (--engine three)\n'
    ' B) On your Windows PC -> Blender ZIP          (--engine blender)'
)


def scaffold_new(project_id, dest_root=None, engine=None):
    """Copy projects/_template to projects/<project_id>, clearing template flag and title."""
    if engine not in ('three', 'blender'):
        raise ValueError(f'--engine is required (three or blender).\n{RENDER_TARGET_QUESTION}')
    if not re.match(r'^[a-z][a-z0-9_]{2,40}$', project_id):
        raise ValueError(f'bad project id {project_id!r}: use ^[a-z][a-z0-9_]{{2,40}}$')
    root = Path(dest_root) if dest_root else ROOT / 'projects'
    src = root / '_template'
    if not src.is_dir():
        src = ROOT / 'projects' / '_template'
    dst = root / project_id
    if dst.exists():
        raise FileExistsError(f'project already exists: {dst}')
    shutil.copytree(
        src, dst,
        ignore=shutil.ignore_patterns('build', '__pycache__', 'narration.*', 'timing.json'),
    )
    (dst / 'assets').mkdir(exist_ok=True)
    fp = dst / 'film.json'
    film = json.loads(fp.read_text(encoding='utf-8'))
    film['meta']['id'] = project_id
    film['meta']['engine'] = engine
    film['meta'].pop('template', None)
    film['meta'].pop('narration', None)
    film['meta']['title'] = f'TODO: عنوان پروژه {project_id}'
    for i, beat in enumerate(film.get('beats', []), start=1):
        beat['title'] = f'TODO: عنوان بخش {i}'
        if 'claim' in beat:
            beat['claim'] = f'TODO: ادعای بخش {i}'
    for i, sub in enumerate(film.get('subs', []), start=1):
        sub['text'] = f'TODO: زیرنویس شماره {i}'
    for i, chip in enumerate(film.get('chips', []), start=1):
        chip['text'] = f'TODO: برچسب {i}'
    fp.write_text(json.dumps(film, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return dst


def main(argv=None):
    ap = argparse.ArgumentParser(prog='python3 -m mograph.film', description=__doc__)
    sub = ap.add_subparsers(dest='command', required=True)
    p_new = sub.add_parser('new', help='create projects/<id> from projects/_template')
    p_new.add_argument('project_id')
    p_new.add_argument('--dir', dest='dest_root', help='override projects parent folder')
    p_new.add_argument('--engine', choices=('three', 'blender'),
                       help='render target engine (required): three or blender')
    sub.add_parser('blocks-doc', help='print Markdown block table from blocks.py')
    for name in ('compile', 'doctor', 'sheet', 'ortho-sheet', 'skeleton', 'ref-points', 'match-refs', 'render', 'package', 'next', 'preview', 'align', 'voice'):
        p = sub.add_parser(name)
        p.add_argument('project')
        if name == 'doctor':
            p.add_argument('--level', type=int, default=3, choices=(1, 2, 3))
            p.add_argument('--json', dest='json_out')
            p.add_argument('--work', help='keep logs and frames here')
            p.add_argument('--fix', action='store_true', help='auto-fix unambiguous shot gaps, fast subs, blink > 3 Hz')
        if name == 'sheet':
            p.add_argument('--modes', default='draft,turbo')
            p.add_argument('--out', help='folder for the sheets (default <project>/build/qa)')
        if name == 'ortho-sheet':
            p.add_argument('--out', help='output JPEG path (default <project>/build/ortho_sheet/ortho_sheet.jpg)')
            p.add_argument('--size', type=int, default=480, help='per-view tile size in pixels (default 480)')
            p.add_argument('--frame', type=int, default=0, help='0-based frame index to inspect (default 0)')
            p.add_argument('--ref', help='optional AI orthographic reference sheet to stack above renders')
        if name == 'skeleton':
            p.add_argument('--ref', help='5-panel ortho sheet, 2x2 4-view sheet, or front elevation reference image')
            p.add_argument('--layers', help='Nano Banana 3 RGBA layers (.zip or directory of transparent PNGs)')
            p.add_argument('--grid', default='auto', choices=('auto', 'strip', '2x2'),
                           help='panel layout: auto, strip (1xN), or 2x2 (4-view sheet)')
            p.add_argument('--out', help='output folder (default <project>/build/skeleton)')
            p.add_argument('--height', type=float, default=0.0, help='known total building height in metres (0 = auto)')
            p.add_argument('--views', help='panel names left to right, e.g. FRONT,RIGHT,TOP (default: by panel count)')
            p.add_argument('--force', action='store_true', help='run even if the image does not look orthographic')
        if name == 'ref-points':
            p.add_argument('--refs', help='folder with the reference images and points.json')
            p.add_argument('--out', help='output folder (default <project>/build/ref_points)')
            p.add_argument('--sizes', metavar='SHOT', help='also solve block sizes/positions from this shot')
            p.add_argument('--apply', action='store_true', help='write cameras (and --sizes results) into film.json')
            p.add_argument('--height', metavar='BLOCK=M', help='with --sizes: known height(s), comma separated; the first one sets the scale')
            p.add_argument('--unwrap', help='comma-separated block.face to flatten and measure, e.g. tower.right')
            p.add_argument('--locate', metavar='SHOT', help='world position of marks drawn on that reference; needs --on and --at')
            p.add_argument('--on', metavar='PLANE', help='with --locate: <block>.<face> or x=/y=/z=<metres>')
            p.add_argument('--at', nargs='+', metavar='U,V', help='with --locate: image fractions, tail first')
        if name == 'match-refs':
            p.add_argument('--refs', help='folder containing lookdev reference images')
            p.add_argument('--map', dest='ref_map', help='comma-separated shot_id=path pairs')
            p.add_argument('--out', help='output folder (default <project>/build/ref_diff)')
            p.add_argument('--fit-camera', action='store_true', help='search the viewpoint each reference was drawn from')
            p.add_argument('--apply', action='store_true', help='with --fit-camera: write az/el/lens into film.json')
            p.add_argument('--min-fidelity', type=float, default=90.0, help='required feature fidelity (default 90)')
            p.add_argument('--min-score', type=float, default=65.0, help='required pixel score floor (default 65)')
            p.add_argument('--max-excluded', type=float, default=0.10, help='largest share marked ref_error (default 0.10)')
            p.add_argument('--min-region', type=float, default=None,
                           help='box similarity a "match" verdict needs (default: 45-65, from the best box of the shot)')
            p.add_argument('--fit-budget', type=float, default=240.0,
                           help='seconds of camera search per run; the rest resumes on the next run')
        if name == 'preview':
            p.add_argument('--out', help='folder for interactive HTML preview (default <project>/build/preview)')
        if name == 'align':
            p.add_argument('--audio', help='path to narration audio')
            p.add_argument('--script', help='path to narration script text')
            p.add_argument('--lang', default='fa')
            p.add_argument('--model', default='small')
            p.add_argument('--apply', action='store_true', help='write draft subs into film.json')
        if name == 'voice':
            p.add_argument('--provider', default='local', choices=('local', 'draft'))
            p.add_argument('--voice', default='amir')
            p.add_argument('--lang', default='fa')
        if name == 'render':
            p.add_argument('--mode', default='draft')
            p.add_argument('--out', default='out')
        if name == 'package':
            p.add_argument('--out')
            p.add_argument('--with-narration', action='store_true', help='(default) include narration')
            p.add_argument('--without-narration', action='store_true', help='omit narration from ZIP')
            p.add_argument('--force', action='store_true', help='package even if doctor level 1 fails (with warning)')
    args, extra = ap.parse_known_args(argv)
    if extra and args.command != 'render':
        ap.error(f'unknown arguments: {" ".join(extra)}')
    if args.command == 'blocks-doc':
        print(blocks.markdown_table())
        return 0
    if args.command == 'new':
        try:
            dst = scaffold_new(args.project_id, args.dest_root, engine=args.engine)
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
            print(f'next: python3 -m mograph.film doctor {project}')
        elif args.command == 'doctor':
            if args.fix:
                changes = doctor.auto_fix(project)
                if changes:
                    print('auto-fixed: ' + '; '.join(changes))
            report = doctor.run(project, args.level, args.work)
            print(doctor.text(report))
            if args.json_out:
                Path(args.json_out).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
            if not report['summary']['errors']:
                print(f'next: python3 -m mograph.film sheet {project}')
            return 1 if report['summary']['errors'] else 0
        elif args.command == 'next':
            film = compiler.read(project)
            raw = (project / 'film.json').read_text(encoding='utf-8')
            engine = film.get('meta', {}).get('engine', 'blender')
            # the model must match the references before story and editing rules matter
            step = ref_diff.next_step(project)
            if step:
                print(f'next: {step}')
                return 0
            if 'TODO:' in raw:
                print(f'next: replace all TODO: placeholders in {project / "film.json"} (title, beats, subs, chips)')
                return 0
            rep = doctor.run(project, level=1)
            if rep['summary']['errors']:
                print(f'next: fix {rep["summary"]["errors"]} doctor level-1 error(s) — run: python3 -m mograph.film doctor {project} --level 1 --fix')
                return 0
            qa_dir = project / 'build' / 'qa'
            if not qa_dir.is_dir() or not list(qa_dir.glob('*_sheet.jpg')):
                print(f'next: generate QA contact sheet — run: python3 -m mograph.film sheet {project}')
                return 0
            if engine == 'blender':
                print(f'next: package Windows Blender ZIP — run: python3 -m mograph.film package {project}')
            else:
                print(f'next: render Three.js draft preview — run: python3 -m mograph.film render {project} --mode draft')
            return 0
        elif args.command == 'preview':
            from . import preview
            dst = preview.build_preview(project, args.out)
            print(f'interactive preview -> {dst}')
            print(f'next: python3 -m http.server -d {dst} 8080')
        elif args.command == 'align':
            from . import align_bridge
            info = align_bridge.align_project(
                project,
                audio_path=args.audio,
                script_path=args.script,
                language=args.lang,
                model_size=args.model,
                apply_subs=args.apply,
            )
            print(f"aligned {info['word_count']} words -> {info['timing']} ({info['sub_count']} draft subs -> {info['draft_subs']})")
            print(f'next: python3 -m mograph.film doctor {project}')
        elif args.command == 'voice':
            from . import align_bridge
            wav = align_bridge.voice_project(project, provider=args.provider, voice=args.voice, lang=args.lang)
            print(f'synthesized narration -> {wav}')
            print(f'next: python3 -m mograph.film align {project}')
        elif args.command == 'ref-points' and args.locate:
            print('\n'.join(ref_pose.locate(project, args.locate, args.on, args.at, refs_dir=args.refs)))
            return 0
        elif args.command == 'ref-points':
            res = ref_pose.run(project, refs_dir=args.refs, out_dir=args.out, sizes=args.sizes, apply=args.apply,
                               height=args.height,
                               unwrap=[x.strip() for x in (args.unwrap or '').split(',') if x.strip()])
            print(res['status'])
            for path in res['files']:
                print(f'  image: {path}')
            print('\n'.join(res['lines']))
            return {'FIT': 0, 'NEEDS_POINTS': 2, 'CHECK': 2}[res['status']]
        elif args.command == 'match-refs':
            explicit = {}
            if args.ref_map:
                for item in args.ref_map.split(','):
                    if '=' not in item:
                        raise ValueError(f'--map: expected shot_id=path, got {item!r}')
                    k, v = item.split('=', 1)
                    explicit[k.strip()] = Path(v.strip()).resolve()
            if args.apply and not args.fit_camera:
                raise ValueError('--apply needs --fit-camera')
            res = ref_diff.build_match_refs(
                project,
                refs_dir=Path(args.refs).resolve() if args.refs else None,
                explicit_map=explicit,
                out_dir=Path(args.out).resolve() if args.out else None,
                fit=args.fit_camera, apply=args.apply, min_fidelity=args.min_fidelity,
                min_score=args.min_score, max_excluded=args.max_excluded,
                min_region=args.min_region, fit_budget=args.fit_budget,
                progress=lambda line: print(line, flush=True),
            )
            print(f"{res['status']} (iteration {res['iteration']})  sheet: {res['sheet']}")
            for pr in res['pairs']:
                print(f"  {pr['shot_id']}: fidelity={pr['audit']['fidelity']} score={pr['metrics']['score']} sha={pr['render_sha']}")
                if 'camera_fit' in pr:
                    c = pr['camera_fit']
                    print(f"    camera fit: az={c['az']} el={c['el']} lens={c['lens']} frame={c.get('frame')}"
                          + (' (written)' if args.apply else ''))
            for item in res['blockers']:
                print(f'  - {item}')
            print(f"checklist: {res['checklist']}\nnext: {res['next']}")
            return {'PASS': 0, 'REVISE': 2, 'STALLED': 3}[res['status']]
        elif args.command == 'sheet':
            for path in sheet.make(project, args.modes.split(','), args.out):
                print(path)
        elif args.command == 'ortho-sheet':
            res = ortho_sheet.make_ortho_sheet(
                project, out_path=args.out, tile_size=args.size,
                frame_index=args.frame, ref_path=args.ref,
            )
            print(f"ortho-sheet: {res['sheet']} (span={res['span_m']}m, views={len(res['views'])})")
        elif args.command == 'skeleton':
            if not args.ref and not args.layers:
                raise SystemExit('skeleton requires --ref and/or --layers')
            res = ortho_skeleton.extract_skeleton(
                project, ref_path=args.ref, out_dir=args.out, height_m=args.height,
                views=args.views.split(',') if args.views else None, force=args.force,
                layers_path=args.layers, grid=args.grid,
            )
            dims = res['dimensions_m']
            print(f"skeleton: {res['files']['obj']} (storeys={res['storeys']}, elements={len(res['elements'])}, "
                  f"W x D x H = {dims['width']} x {dims['depth']} x {dims['height']} m, {res['scale_source']})")
            print('  ' + ', '.join(f'{k}={v}' for k, v in res['counts'].items()))
            for w in res['warnings']:
                print(f'  warning: {w}')
            print(f"  review: {res['files']['overlay']}")
        elif args.command == 'render':
            compiled = compiler.compile_project(project)
            engine = compiled.get('meta', {}).get('engine', 'blender')
            if engine == 'three':
                from . import three_film
                ep = argparse.ArgumentParser(add_help=False)
                ep.add_argument('--frames', default=None)
                ep.add_argument('--size', default=None)
                ep.add_argument('--audio', default='auto')
                ep.add_argument('--stage', default='all')
                ea, _ = ep.parse_known_args(extra)
                sz = tuple(int(v) for v in ea.size.lower().split('x')) if ea.size else None
                res = three_film.render_project(
                    project,
                    mode=args.mode,
                    out_root=Path(args.out).resolve(),
                    frames_spec=ea.frames,
                    size=sz,
                    audio_mode=ea.audio,
                    stage=ea.stage,
                )
                return 0 if res.get('ok') else 1
            command = doctor.bpy_command(SDK / 'mograph/blender/pipeline.py',
                                         ['--project', str(project), '--out', str(Path(args.out).resolve()),
                                          '--mode', args.mode, *extra])
            if command is None:
                raise doctor.CouldNotRun('no Blender: set BLENDER_BIN or VE_BPY_PYTHON')
            return subprocess.run(command).returncode
        else:
            from ..blender import package_windows
            report = doctor.run(project, level=1)
            errs = report['summary']['errors']
            if errs and not args.force:
                print(doctor.text(report), file=sys.stderr)
                print(f'error: package blocked by {errs} doctor level-1 error(s); fix them or pass --force', file=sys.stderr)
                return 1
            if errs and args.force:
                print(f'WARNING: --force used despite {errs} doctor level-1 error(s)', file=sys.stderr)
            print(package_windows.build(project, args.out, with_narration=not args.without_narration,
                                        doctor_report=report))
    except doctor.CouldNotRun as exc:
        print(f'could not run: {exc}', file=sys.stderr)
        return 2
    except ValueError as exc:
        if args.command not in ('match-refs', 'ref-points', 'skeleton'):
            raise
        print(f'{args.command}: {exc}', file=sys.stderr)
        return 1
    except (FileNotFoundError, RuntimeError) as exc:     # unreadable reference, or no numpy / OpenCV
        if args.command != 'skeleton':
            raise
        print(f'skeleton: {exc}', file=sys.stderr)
        return 1
    except compiler.CompileError as exc:
        for p in exc.problems:
            print(f"{p['where']}: {p['message']} -> {p['fix']}", file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
