"""Headless Blender pipeline:  scene.py -> .blend + .fbx -> PNG frames -> MP4 with narration.

    blender -b --factory-startup --python-exit-code 1 -P pipeline.py -- \
        --project projects/corner_column --out out --mode fast

Project folder: scene.py (build(project_dir), DURATION, QA_FRAMES), assets/{narration.mp3, parts/,
overlays/overlays.json}.  Frames are resumable: existing PNGs are never re-rendered for the same
scene source + mode.
"""
import argparse
import hashlib
import importlib.util
import json
import math
import sys
import time
from pathlib import Path

import bpy

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))          # .../sdk  (or the package root in the ZIP)
from mograph.blender import compat, lib as L  # noqa: E402
from mograph.blender.compat import strips  # noqa: E402


def load_project(project):
    spec = importlib.util.spec_from_file_location('ve_project_scene', Path(project) / 'scene.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def fingerprint(project, mode):
    digest = hashlib.sha1(mode.encode())
    files = [Path(project) / 'scene.py', HERE / 'lib.py', *sorted((Path(project) / 'assets' / 'parts').glob('*.glb'))]
    for f in files:
        digest.update(f.read_bytes().replace(b'\r\n', b'\n'))
    return digest.hexdigest()[:10]


def add_narration(scene, audio, channel=1):
    editor = scene.sequence_editor_create()
    return strips(editor).new_sound('narration', str(audio), channel, 1)


def complete_png(path):
    """A frame is reusable only if the file reaches the PNG end chunk (not truncated)."""
    return path.exists() and path.read_bytes()[-8:] == b'IEND\xaeB`\x82'


def render_frames(scene, numbers, folder):
    folder.mkdir(parents=True, exist_ok=True)
    start, done = time.time(), 0
    for index, number in enumerate(numbers):
        path = folder / f'f{number:05d}.png'
        if complete_png(path):
            continue
        scene.frame_set(number)
        temp = folder / f'tmp_{number:05d}.png'    # atomic: an interrupted write is never "done"
        scene.render.filepath = str(temp)
        bpy.ops.render.render(write_still=True)
        temp.replace(path)
        done += 1
        rate = (time.time() - start) / done
        left = int(rate * (len(numbers) - index - 1))
        print(f'[VE] frame {index + 1}/{len(numbers)}  {rate:.1f}s/frame  ETA {left // 3600}h{left % 3600 // 60:02d}m',
              flush=True)


def assemble(folder, total, overlays_dir, audio, output, size):
    """Frames + pre-shaped Persian overlays + narration -> H.264/AAC, using Blender's own FFmpeg."""
    scene = bpy.data.scenes.new('ve_edit')
    w, h = size
    r = scene.render
    r.resolution_x, r.resolution_y, r.resolution_percentage = w, h, 100
    r.fps = L.FPS
    scene.frame_start, scene.frame_end = 1, total
    scene.view_settings.view_transform = 'Standard'
    scene.sequencer_colorspace_settings.name = 'sRGB'
    editor = scene.sequence_editor_create()
    seq = strips(editor)
    first = seq.new_image('render', str(folder / 'f00001.png'), 2, 1)
    for n in range(2, total + 1):
        first.elements.append(f'f{n:05d}.png')
    meta = json.loads((overlays_dir / 'overlays.json').read_text(encoding='utf-8'))
    for i, item in enumerate(meta['items']):
        a = max(1, L.frame(item['t0']))
        b = min(total + 1, L.frame(item['t1']))
        if b <= a:
            continue
        strip = seq.new_image(f'ov{i}', str(overlays_dir / item['file']), 3 + item['layer'], a)
        compat.set_strip_length(strip, b - a)
        strip.blend_type = 'ALPHA_OVER'
        strip.transform.scale_x = strip.transform.scale_y = w / meta['width']
    if audio.exists():
        seq.new_sound('narration', str(audio), 1, 1)
    r.use_sequencer = True
    compat.set_video_output(r)
    ff = r.ffmpeg
    ff.format, ff.codec, ff.constant_rate_factor = 'MPEG4', 'H264', 'HIGH'
    ff.audio_codec, ff.audio_bitrate = ('AAC' if audio.exists() else 'NONE'), 192
    partial = output.with_name(output.stem + '.partial.mp4')   # an old MP4 survives a failed encode
    partial.unlink(missing_ok=True)
    r.filepath = str(partial)
    r.use_file_extension = False
    bpy.ops.render.render(animation=True, scene=scene.name)
    bpy.data.scenes.remove(scene)
    verify_movie(partial, total)
    partial.replace(output)


def verify_movie(path, total):
    """The encoded file must open as a movie with exactly the expected number of frames."""
    if not path.exists() or path.stat().st_size < 1000:
        raise SystemExit('[VE] video encoding failed')
    clip = bpy.data.movieclips.load(str(path))
    found = clip.frame_duration
    bpy.data.movieclips.remove(clip)
    if found != total:
        raise SystemExit(f'[VE] video encoding failed: {found} frames, expected {total}')


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--project', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--mode', default='fast', choices=sorted(L.MODES))
    ap.add_argument('--stills', help='comma separated seconds, or "qa": render stills only')
    ap.add_argument('--name', default='corner_column')
    ap.add_argument('--skip-export', action='store_true')
    ap.add_argument('--no-video', action='store_true', help='build .blend/.fbx only')
    ap.add_argument('--frames', help='A-B frame range (smoke test)')
    args = ap.parse_args(argv)

    project = Path(args.project).resolve()
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    module = load_project(project)
    print('[VE] building scene ...', flush=True)
    scene = module.build(project)
    audio = project / 'assets' / 'narration.mp3'
    scene.frame_set(1)
    L.configure(scene, args.mode)              # the saved .blend keeps these render settings

    if not args.skip_export and not args.stills:
        if audio.exists():
            add_narration(scene, audio)
        blend = out / f'{args.name}_studio.blend'
        bpy.context.preferences.filepaths.save_version = 0      # no .blend1 copy in the output folder
        bpy.ops.wm.save_as_mainfile(filepath=str(blend), compress=True)
        bpy.ops.file.make_paths_relative()
        bpy.ops.file.pack_all()
        bpy.ops.wm.save_mainfile(compress=True)
        print(f'[VE] saved {blend.name}', flush=True)
        t = time.time()
        scene.frame_set(L.frame(getattr(module, 'FBX_TIME', 0.0)))
        L.export_fbx(out / f'{args.name}_studio.fbx')
        scene.frame_set(1)
        print(f'[VE] saved {args.name}_studio.fbx in {time.time() - t:.1f}s', flush=True)
    if args.no_video:
        return

    total = scene.frame_end
    if args.stills:
        times = [t for _, t in module.QA_FRAMES] if args.stills == 'qa' else [float(v) for v in args.stills.split(',')]
        for t in times:
            scene.frame_set(L.frame(t))
            scene.render.filepath = str(out / f'still_{t:07.2f}.png')
            bpy.ops.render.render(write_still=True)
            print(f'[VE] still {t:.2f}s', flush=True)
        return

    numbers = list(range(1, total + 1))
    if args.frames:
        a, b = (int(v) for v in args.frames.split('-'))
        numbers, total = list(range(a, b + 1)), b - a + 1
        if a != 1:
            raise SystemExit('--frames must start at 1')
    folder = out / f'_frames_{args.mode}_{fingerprint(project, args.mode)}'
    render_frames(scene, numbers, folder)
    final = out / f'{args.name}_final.mp4'
    print('[VE] encoding video with narration ...' if audio.exists() else
          '[VE] WARNING: no narration.mp3, encoding a SILENT video ...', flush=True)
    cfg = L.MODES[args.mode]
    assemble(folder, total, project / 'assets' / 'overlays', audio, final, (cfg['w'], cfg['h']))
    print(f'[VE] DONE {final}', flush=True)


if __name__ == '__main__':
    main(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else [])
