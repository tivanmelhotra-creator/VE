"""Headless Blender pipeline, in separate stages:  render -> PNG frames, encode -> MP4.

    blender -b --factory-startup --python-exit-code 1 -P pipeline.py -- \\
        --project projects/<name> --out out --mode draft [--stage all]

Project folder: film.json (meta), scene.py (build(project_dir)), assets/{narration.mp3, parts/,
overlays/, plates/}.  Output: out/<id>/<mode>/{frames/, job.json, job_result.json}, out/<id>/<id>_<mode>.mp4,
out/<id>/studio/.  Encoding never renders.  job_result.json is the only truth about success.
"""
import argparse
import hashlib
import importlib.util
import json
import math
import os
import shutil
import sys
import time
import traceback
import types
from fractions import Fraction
from pathlib import Path

import bpy

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]                              # .../sdk  (or the package root in the ZIP)
sys.path.insert(0, str(ROOT))
from mograph.blender import compat, encode as E, lib as L, speed  # noqa: E402

PNG_END = b'IEND\xaeB`\x82'
AUDIO_TYPES = ('.mp3', '.wav', '.m4a', '.ogg')


class Fail(Exception):
    def __init__(self, code, message, hint=''):
        super().__init__(message)
        self.code, self.hint = code, hint


# ------------------------------------------------------------------ project and state
def load_meta(project):
    try:
        meta = json.loads((project / 'film.json').read_text(encoding='utf-8'))['meta']
        for key in ('id', 'fps', 'duration'):
            meta[key]
        if not meta['id'].replace('_', '').isalnum():
            raise ValueError('meta.id may only hold letters, digits and _')
    except (OSError, ValueError, KeyError) as exc:
        raise Fail('E_INPUT', f'cannot read {project / "film.json"}: {exc!r}', 'check --project') from exc
    return meta


def load_scene_module(project):
    spec = importlib.util.spec_from_file_location('ve_project_scene', project / 'scene.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def compiled(project):
    """True for a film whose camera, timing and motion live in film.json (scene.py only builds the world)."""
    return bool(read_json(project / 'film.json').get('shots'))


def plates_of(project):
    """Text plates of a compiled film; rebuilt when stale.  Never encodes a film without its text."""
    from mograph.film import compiler
    if not compiler.plates_current(project):
        try:
            compiler.compile_project(project)
        except Exception as exc:
            raise Fail('E_ENCODE', f'the text plates cannot be built: {exc}',
                       'run: python3 -m mograph.film compile <project> (needs Pillow with libraqm)') from exc
    return project / 'build' / 'plates'


def _digest(files, extra=''):
    digest = hashlib.sha256(extra.encode())
    for f in files:
        data = f.read_bytes()
        if f.suffix in ('.py', '.json'):
            data = data.replace(b'\r\n', b'\n')
        digest.update(f.name.encode() + b'\0' + data)
    return digest.hexdigest()[:16]


def _film_scene_extra(project):
    """Render-affecting portion of film.json (excludes text overlays: subs, titles, chips, disclaimer)."""
    raw = read_json(project / 'film.json')
    if not raw:
        return ''
    scene_part = {k: v for k, v in raw.items() if k not in ('subs', 'titles', 'chips')}
    if isinstance(scene_part.get('meta'), dict):
        scene_part['meta'] = {k: v for k, v in scene_part['meta'].items()
                              if k not in ('title', 'disclaimer', 'narration')}
    if isinstance(scene_part.get('beats'), list):
        scene_part['beats'] = [{k: v for k, v in b.items() if k not in ('title', 'claim')}
                               if isinstance(b, dict) else b for b in scene_part['beats']]
    return json.dumps(scene_part, sort_keys=True, ensure_ascii=False)


def _film_text_extra(project):
    """Text-only portion of film.json that affects overlays/plates but never 3D frames."""
    raw = read_json(project / 'film.json')
    if not raw:
        return ''
    text_part = {
        'subs': raw.get('subs', []),
        'titles': raw.get('titles', []),
        'chips': raw.get('chips', []),
        'disclaimer': (raw.get('meta') or {}).get('disclaimer', ''),
    }
    return json.dumps(text_part, sort_keys=True, ensure_ascii=False)


def render_parts(project, meta, mode):
    """What the frames depend on, split so a mismatch can be explained."""
    cfg = L.MODES[mode]
    film_files = []
    extra = f"{meta['fps']}/{meta['duration']}"
    if compiled(project):
        film_files = [HERE / 'adapter.py', HERE / 'blocks_bpy.py']
        if (project / 'timing.json').is_file():
            film_files.append(project / 'timing.json')
        extra += '|' + _film_scene_extra(project)
    return {
        'scene': _digest([p for p in [project / 'scene.py', *film_files, *sorted((project / 'assets/parts').glob('*.glb'))] if p.is_file()],
                         extra),
        'engine code': _digest([HERE / 'lib.py', HERE / 'speed.py', HERE / 'compat.py']),
        'settings': json.dumps(cfg, sort_keys=True),
        'Blender': compat.version()[1],
    }


def overlay_key(project, audio):
    folders = [project / 'assets/overlays', project / 'assets/plates', project / 'build/plates']
    files = sorted(f for d in folders for f in d.glob('*') if f.is_file())
    extra = ('audio' if audio else 'silent') + '|' + _film_text_extra(project)
    return _digest(files + ([audio] if audio else []), extra)


def complete_png(path):
    """A frame is reusable only if it has valid PNG header, non-zero IHDR dimensions, min size, and IEND trailer."""
    try:
        st = os.stat(path)
        if st.st_size < 1024:
            return False
        with open(path, 'rb') as handle:
            head = handle.read(24)
            if len(head) < 24 or head[:8] != b'\x89PNG\r\n\x1a\n' or head[12:16] != b'IHDR':
                return False
            w = int.from_bytes(head[16:20], 'big')
            h = int.from_bytes(head[20:24], 'big')
            if w <= 0 or h <= 0:
                return False
            handle.seek(-len(PNG_END), 2)
            return handle.read() == PNG_END
    except OSError:
        return False


def missing_ranges(folder, frames):
    """Contiguous (first, last) runs of `frames` whose PNG is absent or truncated."""
    runs, previous = [], None
    for index, number in enumerate(frames):
        if complete_png(folder / f'f{number:05d}.png'):
            continue
        if previous == index - 1 and runs:
            runs[-1][1] = number
        else:
            runs.append([number, number])
        previous = index
    return [tuple(r) for r in runs]


def read_json(path):
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')
    temp.replace(path)


class Job:
    def __init__(self, args):
        self.args = args
        self.project = Path(args.project).resolve()
        self.meta = load_meta(self.project)
        self.cfg = L.MODES[args.mode]
        self.base = Path(args.out).resolve() / self.meta['id']
        self.dir = self.base / args.mode
        self.frames = self.dir / 'frames'
        self.video = self.base / f"{self.meta['id']}_{args.mode}.mp4"
        self.total = int(math.ceil(self.meta['duration'] * self.meta['fps'] - 1e-6))
        numbers = list(range(1, self.total + 1, self.cfg['step']))
        if args.frames:
            try:
                a, b = (int(v) for v in args.frames.split('-'))
            except ValueError as exc:
                raise Fail('E_INPUT', f'--frames wants A-B, got {args.frames}') from exc
            numbers = [n for n in numbers if a <= n <= b]
        if not numbers:
            raise Fail('E_INPUT', f'--frames {args.frames} selects nothing', f'use a range inside 1-{self.total}')
        self.numbers = numbers
        self.parts = render_parts(self.project, self.meta, args.mode)
        self.render_key = hashlib.sha256(json.dumps(self.parts, sort_keys=True).encode()).hexdigest()[:16]
        self.state = read_json(self.dir / 'job.json')

    def has_frames(self):
        return self.frames.is_dir() and any(self.frames.glob('f*.png'))

    def changed(self):
        old = self.state.get('parts')
        if not old or not self.has_frames():
            return []
        return [f'{k} ({old.get(k)} -> {v})' if k == 'Blender' else k
                for k, v in self.parts.items() if old.get(k) != v]

    def save(self, **extra):
        self.state.update(extra)
        self.state.setdefault('created', time.strftime('%Y-%m-%dT%H:%M:%S'))
        write_json(self.dir / 'job.json', self.state)

    def fresh(self):
        """Old frames are renamed, never deleted."""
        if not self.has_frames():
            return
        target = self.dir / f"frames_old_{time.strftime('%Y%m%d_%H%M%S')}"
        while target.exists():
            target = target.with_name(target.name + 'x')
        self.frames.rename(target)
        size = sum(f.stat().st_size for f in target.iterdir())
        print(f'[VE] old frames kept in {target} ({size / 1e6:.0f} MB); delete that folder to free the space',
              flush=True)
        self.state = {}

    def guard_stale(self):
        changed = self.changed()
        if changed and not self.args.keep_stale:
            raise Fail('E_FRAMES', f"frames on disk were made with a different {', '.join(changed)}",
                       'use --fresh (old frames are kept) or --keep-stale to mix them')

    # ---------------------------------------------------------- audio
    def source_audio(self):
        """The narration file the user supplied (or the packaged one); None for a silent video."""
        choice = self.args.audio
        if choice == 'none':
            return None
        source = Path(choice).resolve() if choice else self.project / self.meta.get('narration', 'assets/narration.mp3')
        return source if choice or source.is_file() else None

    def audio(self):
        """Copy of the narration inside the output folder; the user's file is never touched."""
        source = self.source_audio()
        if source is None:
            return None
        if not source.is_file() or source.suffix.lower() not in AUDIO_TYPES:
            raise Fail('E_AUDIO', f'narration not found or not {"/".join(AUDIO_TYPES)}: {source}',
                       'pass another file with --audio, or --audio none for a silent video')
        target = self.base / '_job' / f'narration{source.suffix.lower()}'
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        try:
            seconds = E.audio_seconds(target)
        except ValueError as exc:
            raise Fail('E_AUDIO', f'narration is unreadable: {source.name} ({exc})',
                       'pass another file with --audio, or --audio none') from exc
        gap = abs(seconds - self.meta['duration'])
        if gap > 1.0 and not self.args.audio_ok:
            raise Fail('E_AUDIO', f"narration is {seconds:.2f}s but the film is {self.meta['duration']:.2f}s",
                       'use the right file, or --audio-ok (short audio is padded, long audio ends with the film)')
        if gap > 0.25:
            print(f"[VE] WARNING: narration is {seconds:.2f}s, film is {self.meta['duration']:.2f}s", flush=True)
        return target


# ------------------------------------------------------------------ stages
def build_scene(job):
    print('[VE] building scene ...', flush=True)
    if compiled(job.project):
        from mograph.blender import adapter
        scene, _, data = adapter.build(job.project)
        render = data['render']
        module = types.SimpleNamespace(
            BEATS=[tuple(b) for b in data['beats']], FBX_TIME=data['meta'].get('fbx_time', 0.0),
            QA_FRAMES=[(s['id'], (s['f0'] + s['f1']) // 2 / render['fps']) for s in render['shots']])
    else:
        module = load_scene_module(job.project)
        scene = module.build(job.project)
    if scene.frame_end != job.total:
        raise Fail('E_INPUT', f'scene.py ends at frame {scene.frame_end}, film.json gives {job.total}',
                   'make meta.duration match the scene')
    speed.split_materials()
    scene.frame_set(1)
    return module, scene


def export_studio(job, module, scene, force=False):
    """.blend + .fbx, once per render key."""
    studio = job.base / 'studio'
    marker, key = studio / 'key.txt', f"{job.parts['scene']}-{job.parts['engine code']}-{job.parts['Blender']}"
    name = job.meta['id']
    blend, fbx = studio / f'{name}.blend', studio / f'{name}.fbx'
    if not force and marker.exists() and marker.read_text() == key and blend.exists() and fbx.exists():
        return
    studio.mkdir(parents=True, exist_ok=True)
    narration = job.project / job.meta.get('narration', 'assets/narration.mp3')
    if narration.exists():
        compat.strips(scene.sequence_editor_create()).new_sound('narration', str(narration), 1, 1)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(blend), compress=True)
    bpy.ops.file.make_paths_relative()
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_mainfile(compress=True)
    scene.frame_set(L.frame(getattr(module, 'FBX_TIME', 0.0)))
    L.export_fbx(fbx)
    scene.frame_set(1)
    marker.write_text(key)
    print(f'[VE] saved {blend.name} and {fbx.name}', flush=True)


def prepare_render(job, scene):
    L.configure(scene, job.args.mode, job.args.cpu_ok, target_size=job.meta.get('size'))
    if job.args.size:
        scene.render.resolution_x, scene.render.resolution_y = (int(v) for v in job.args.size.split('x'))
    print(f'[VE] render objects: {speed.batch_static(scene)}', flush=True)
    if job.cfg['engine'] == 'WORKBENCH':
        speed.enable_draft()


def render(job):
    if job.args.fresh:
        job.fresh()
    job.guard_stale()
    job.frames.mkdir(parents=True, exist_ok=True)
    runs = missing_ranges(job.frames, job.numbers)
    module = scene = None
    if job.args.stage == 'all' and job.cfg['engine'] != 'WORKBENCH':
        module, scene = build_scene(job)
        export_studio(job, module, scene)
    if not runs:
        print(f'[VE] all {len(job.numbers)} frames are already rendered', flush=True)
        job.save(render_key=job.state.get('render_key', job.render_key), parts=job.state.get('parts', job.parts))
        return
    if scene is None:
        module, scene = build_scene(job)
    prepare_render(job, scene)
    step = job.cfg['step']
    todo = sum((b - a) // step + 1 for a, b in runs)
    have = len(job.numbers) - todo
    if have:
        print(f'[VE] resuming: {have} of {len(job.numbers)} frames already rendered', flush=True)
    job.save(render_key=job.render_key, parts=job.parts, blender=compat.version()[0], gpu=compat.gpu_name(),
             mode=job.args.mode, frames_total=len(job.numbers))
    report, written, started = E.Progress('render', len(job.numbers)), [], time.time()

    def wrote(sc, *_):
        written.append(sc.frame_current)
        report(have + len(written), force=True)

    bpy.app.handlers.render_write.append(wrote)
    try:
        for first, last in runs:
            scene.frame_start, scene.frame_end, scene.frame_step = first, last, step
            scene.render.filepath = str(job.frames / 'f#####')
            scene.render.use_overwrite, scene.render.use_placeholder = True, False
            bpy.ops.render.render(animation=True)
    finally:
        bpy.app.handlers.render_write.remove(wrote)
    left = missing_ranges(job.frames, job.numbers)
    if left:
        raise Fail('E_FRAMES', f'frames still missing or corrupt: {left[:5]}', 'run again to resume')
    job.save(gpu=compat.gpu_name(), spf=round((time.time() - started) / max(1, len(written)), 3))


def do_encode(job):
    left = missing_ranges(job.frames, job.numbers)
    if left:
        raise Fail('E_FRAMES', f'cannot encode, frames are missing: {left[:5]}', 'render (resume) first')
    if job.numbers[0] != 1:
        raise Fail('E_INPUT', '--frames must start at 1 to encode a video')
    audio = job.audio()
    if audio is None:
        print('[VE] WARNING: no narration, encoding a SILENT video', flush=True)
    assets = job.project / 'assets'
    plates_dir = plates_of(job.project) if compiled(job.project) else assets / 'plates'
    if not (plates_dir / 'plates.json').exists():
        plates_dir = None
        if (assets / 'overlays/overlays.json').exists():
            try:
                from mograph.blender import plates
                plates_dir = job.base / '_job/plates'
                plates.build(assets / 'overlays', plates_dir, job.meta['fps'], job.total)
            except ImportError:
                plates_dir = None
    fps = Fraction(int(job.meta['fps']), int(job.cfg['step']))
    try:
        used = E.encode(job.frames, job.numbers, plates_dir, assets / 'overlays', audio, job.video,
                        job.cfg['out'], fps, job.meta['fps'], ROOT, final_quality=job.args.mode == 'final')
    except Exception as exc:
        raise Fail('E_ENCODE', f'{type(exc).__name__}: {exc}', 'frames are kept; run --stage encode again') from exc
    job.save(overlay_key=overlay_key(job.project, job.source_audio()), encoded_frames=len(job.numbers),
             encoder=used)


def stills(job):
    module, scene = build_scene(job)
    prepare_render(job, scene)
    if job.args.size:
        scene.render.resolution_x, scene.render.resolution_y = (int(v) for v in job.args.size.split('x'))
    if job.args.stills == 'qa':
        times = [t for _, t in module.QA_FRAMES]
    else:
        times = [float(v) for v in job.args.stills.split(',')]
    for t in times:
        scene.frame_set(L.frame(t))
        scene.render.filepath = str(job.dir / 'stills' / f'still_{t:07.2f}.png')
        bpy.ops.render.render(write_still=True)
        print(f'[VE] still {t:.2f}s', flush=True)


BENCH = [('baseline', dict(raytracing=True, fill_shadows=True, transparent_shadows=True), False),
         ('no_raytracing', dict(raytracing=False, fill_shadows=True, transparent_shadows=True), False),
         ('no_fill_rim_shadows', dict(raytracing=True, fill_shadows=False, transparent_shadows=True), False),
         ('no_transparent_shadows', dict(raytracing=True, fill_shadows=True, transparent_shadows=False), False),
         ('batching', dict(raytracing=True, fill_shadows=True, transparent_shadows=True), True),
         ('all', L.TURBO, True)]


def bench(job):
    """Time 12 frames from 4 parts of the film under each Turbo switch -> bench.json."""
    module, scene = build_scene(job)
    cfg = L.MODES['turbo']
    L.configure(scene, 'turbo')
    beats = getattr(module, 'BEATS', None)
    spans = [(a, b) for _, a, b in beats] if beats else [(0, job.meta['duration'])]
    picked = [spans[i * len(spans) // 4] for i in range(4)]
    frames = [L.frame(a + (b - a) * u) for a, b in picked for u in (0.25, 0.5, 0.75)]
    if job.args.bench_size:
        scene.render.resolution_x, scene.render.resolution_y = (int(v) for v in job.args.bench_size.split('x'))
    results, batched = [], False
    for name, switches, batching in sorted(BENCH, key=lambda row: row[2]):     # batching is one-way
        if batching and not batched:
            speed.batch_static(scene)
            batched = True
        L.eevee_settings(scene, cfg['samples'], **switches)
        scene.render.filepath = str(job.base / '_job/bench.png')
        scene.frame_set(frames[0])
        bpy.ops.render.render(write_still=True)          # shader warm-up is not measured
        start = time.time()
        for number in frames:
            scene.frame_set(number)
            bpy.ops.render.render(write_still=True)
        spf = (time.time() - start) / len(frames)
        results.append({'name': name, 's_per_frame': round(spf, 4), 'est_minutes': round(spf * job.total / 60, 1),
                        **switches, 'batching': batching})
        print(f'[VE] bench {name}: {spf:.3f} s/frame', flush=True)
        write_json(job.base / 'bench.json', {
            'gpu': compat.gpu_name(), 'blender': compat.version()[0], 'samples': cfg['samples'],
            'size': [scene.render.resolution_x, scene.render.resolution_y], 'frames': frames, 'results': results})


def estimates(job):
    """Whole-film minutes per mode: a measured job on this PC, else bench.json for Turbo; None = unknown."""
    bench_rows = {r['name']: r for r in read_json(job.base / 'bench.json').get('results', [])}
    out = {}
    for mode in ('fast', 'final', 'turbo', 'eevee_hd', 'draft'):
        spf = read_json(job.base / mode / 'job.json').get('spf')
        frames = len(range(0, job.total, L.MODES[mode]['step']))
        out[mode] = round(spf * frames / 60, 1) if spf else None
    if out['turbo'] is None and 'all' in bench_rows:
        out['turbo'] = bench_rows['all']['est_minutes']
    return out


def probe(job):
    """Versions, GPU and the state of this mode's output - no scene build."""
    name = compat.gpu_name()
    if name.startswith('unknown'):                       # < 5.x: a GPU context exists only after a render
        try:
            scene = bpy.context.scene
            compat.engine(scene, 'WORKBENCH')
            camera = bpy.data.objects.new('probe', bpy.data.cameras.new('probe'))
            scene.collection.objects.link(camera)
            scene.camera = camera
            scene.render.resolution_x = scene.render.resolution_y = 16
            bpy.ops.render.render()
            name = compat.gpu_name()
        except RuntimeError as exc:
            raise Fail('E_GPU', f'the GPU could not be started: {exc}') from exc
    have = len(job.numbers) - sum((b - a) // job.cfg['step'] + 1
                                  for a, b in missing_ranges(job.frames, job.numbers))
    changed = job.changed()
    state = 'stale' if changed else 'none' if not have else 'partial' if have < len(job.numbers) else 'complete'
    try:
        job.audio()
        audio_error = ''
    except Fail as exc:
        audio_error = str(exc)
    source = job.source_audio()
    current = overlay_key(job.project, source if source and source.is_file() else None)
    scene = bpy.context.scene
    engines = [i.identifier for i in bpy.types.RenderSettings.bl_rna.properties['engine'].enum_items]
    cycles = getattr(scene, 'cycles', None)
    denoisers = [i.identifier for i in cycles.bl_rna.properties['denoiser'].enum_items] if cycles else []
    return {'gpu': name, 'engines': engines, 'denoisers': denoisers, 'state': state, 'done': have,
            'total': len(job.numbers), 'changed': changed, 'spf': job.state.get('spf'),
            'video': job.video.exists() and job.state.get('encoded_frames') == len(job.numbers),
            'same_overlay': job.state.get('overlay_key') == current, 'video_path': str(job.video),
            'bench': str(job.base / 'bench.json'), 'audio_error': audio_error, 'estimates': estimates(job)}


def run(job):
    stage, extra = job.args.stage, {}
    if stage == 'probe':
        extra = probe(job)
    elif stage == 'bench':
        bench(job)
        extra['output'] = str(job.base / 'bench.json')
    elif stage == 'export':
        module, scene = build_scene(job)
        L.configure(scene, 'turbo')
        export_studio(job, module, scene, force=job.args.fresh)
        extra['output'] = str(job.base / 'studio')
    elif job.args.stills:
        stills(job)
        extra['output'] = str(job.dir / 'stills')
    else:
        if stage in ('all', 'render'):
            render(job)
            extra['output'] = str(job.frames)
        if stage in ('all', 'encode'):
            do_encode(job)
            extra['output'] = str(job.video)
    return extra


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Fail('E_INPUT', message, self.format_usage())


def parse(argv):
    ap = Parser(description=__doc__)
    ap.add_argument('--project', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--mode', default='draft', choices=list(L.MODES))
    ap.add_argument('--stage', default='all', choices=['all', 'render', 'encode', 'export', 'bench', 'probe'])
    ap.add_argument('--fresh', action='store_true', help='keep old frames aside and render again')
    ap.add_argument('--keep-stale', action='store_true', help='reuse frames although the scene changed')
    ap.add_argument('--frames', help='A-B frame range')
    ap.add_argument('--stills', help='comma separated seconds, or "qa"')
    ap.add_argument('--size', help='WxH of --stills')
    ap.add_argument('--audio', help='narration file, or "none"')
    ap.add_argument('--audio-ok', action='store_true', help='accept a length mismatch')
    ap.add_argument('--cpu-ok', action='store_true', help='allow slow CPU rendering in Cycles')
    ap.add_argument('--bench-size', help=argparse.SUPPRESS)
    return ap.parse_args(argv)


def main(argv):
    start, job, args = time.time(), None, None
    for stream in (sys.stdout, sys.stderr):              # Windows pipes default to a code page without Persian
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8', errors='replace')
    result = {'stage': 'start', 'status': 'failed', 'code': '', 'message': '', 'hint': '', 'output': '',
              'gpu': '', 'blender': compat.version()[0]}
    try:
        args = parse(argv)
        result['stage'] = args.stage
        job = Job(args)
        (job.dir / 'job_result.json').unlink(missing_ok=True)     # never leave an old "ok" behind
        result.update(run(job))
        result['status'] = 'ok'
    except Fail as exc:
        result.update(code=exc.code, message=str(exc), hint=exc.hint)
    except L.GpuError as exc:
        result.update(code='E_GPU', message=str(exc), hint='update the GPU driver, or allow CPU with --cpu-ok')
    except OSError as exc:
        traceback.print_exc()
        code = 'E_ENCODE' if args and args.stage == 'encode' else 'E_INPUT'
        result.update(code=code, message=f'cannot read or write a file: {exc}',
                      hint='check free disk space and that the output folder is writable')
    except Exception as exc:
        traceback.print_exc()
        text = f'{type(exc).__name__}: {exc}'
        code = 'E_OOM' if 'out of memory' in text.lower() else 'E_SCENE'
        result.update(code=code, message=text, hint='see the traceback above')
    finally:
        speed.disable_draft()
    result['seconds'] = round(time.time() - start, 1)
    if not result['gpu'] and result['status'] == 'ok' and job:
        result['gpu'] = job.state.get('gpu', '')
    target = job.dir if job else Path(args.out).resolve() if args else None
    if target is None and '--out' in argv[:-1]:
        target = Path(argv[argv.index('--out') + 1]).resolve()
    if target:
        try:
            write_json(target / 'job_result.json', result)
        except OSError as exc:
            print(f'[VE] cannot write job_result.json: {exc}', flush=True)
    if result['status'] == 'ok':
        if result['output']:
            print(f"[VE] DONE {result['output']}", flush=True)
        return 0
    print(f"[VE] FAILED {result['code']}: {result['message']}\n[VE] hint: {result['hint']}", flush=True)
    return 1


if __name__ == '__main__':
    code = main(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else [])
    if code:
        sys.exit(code)
