"""Frames + text plates + narration -> MP4.  FFmpeg when present, else Blender's sequencer.

The video is written to *.partial.mp4, verified, then renamed, so a failed encode never replaces a
good file and can never start a render."""
import json
import math
import os
import shutil
import subprocess
import time
from pathlib import Path

import bpy

from . import compat


class EncodeError(RuntimeError):
    pass


class Progress:
    def __init__(self, stage, total):
        self.stage, self.total, self.start, self.last = stage, max(1, total), time.time(), 0.0

    def __call__(self, done, force=False):
        now = time.time()
        if not force and done < self.total and now - self.last < 0.5:
            return
        self.last = now
        done = min(done, self.total)
        eta = int((now - self.start) / done * (self.total - done)) if done else -1
        print(f'[VE:P] stage={self.stage} done={done} total={self.total} '
              f'pct={100 * done / self.total:.1f} eta={eta}', flush=True)


def audio_seconds(path):
    """Length of a narration file as Blender reads it; raises ValueError when unreadable."""
    scene = bpy.data.scenes.new('ve_probe_audio')
    try:
        scene.render.fps, scene.render.fps_base = 100, 1.0
        strip = compat.strips(scene.sequence_editor_create()).new_sound('a', str(path), 1, 1)
        frames = strip.frame_final_duration
        if frames <= 1:
            raise ValueError('no audio samples')
        return frames / 100
    except RuntimeError as exc:
        raise ValueError(str(exc)) from exc
    finally:
        bpy.data.scenes.remove(scene)


def find_ffmpeg(package_root, work):
    """VE_FFMPEG, then _runtime/ffmpeg, then PATH; accepted only if a 5 frame encode works."""
    env = os.environ.get('VE_FFMPEG')
    if env == 'none':
        return None, None
    candidates = [env, Path(package_root) / '_runtime/ffmpeg/ffmpeg.exe', shutil.which('ffmpeg')]
    for exe in (str(c) for c in candidates if c):
        try:
            listed = subprocess.run([exe, '-hide_banner', '-encoders'], capture_output=True, text=True,
                                    errors='replace', timeout=30).stdout
            for codec in ('libx264', 'h264_nvenc'):
                if codec not in listed:
                    continue
                test = Path(work) / 'ffmpeg_test.mp4'
                subprocess.run([exe, '-v', 'error', '-y', '-f', 'lavfi', '-i', 'color=s=256x256:r=24', '-frames:v',
                                '5', '-c:v', codec, str(test)], check=True, capture_output=True, timeout=60)
                test.unlink(missing_ok=True)
                return exe, codec
        except (OSError, subprocess.SubprocessError):
            continue
    return None, None


def ffmpeg_encode(exe, codec, frames_dir, numbers, plates_dir, audio, output, size, fps, final_quality):
    w, h = size
    cmd = [exe, '-hide_banner', '-loglevel', 'error', '-nostats', '-progress', 'pipe:1', '-y']
    step = numbers[1] - numbers[0] if len(numbers) > 1 else 1
    if step == 1:
        cmd += ['-framerate', str(fps), '-start_number', str(numbers[0]), '-i', 'f%05d.png']
    else:                                                  # image2 needs contiguous numbers
        listing = ['ffconcat version 1.0']
        for n in numbers:
            listing += [f'file f{n:05d}.png', f'duration {1 / fps:.7f}']
        (frames_dir / 'frames.ffconcat').write_text('\n'.join(listing) + '\n', encoding='ascii')
        cmd += ['-f', 'concat', '-safe', '0', '-i', 'frames.ffconcat']
    # concat rounds image timestamps to 1/25 s, so both inputs are re-stamped by frame count
    base = f'[0:v]settb=1/{fps},setpts=N,scale={w}:{h}:flags=bilinear,format=gbrp[b]'
    graph = f'{base};[b]'
    if plates_dir:
        cmd += ['-f', 'concat', '-safe', '0', '-i', str(plates_dir / 'plates.ffconcat')]
        # plates are cut on timeline frames: expand to that rate, then keep the frames that were rendered
        graph = (f"[1:v]fps={fps * step},select='not(mod(n,{step}))',settb=1/{fps},setpts=N,"
                 f'scale={w}:{h}:flags=lanczos,format=rgba[o];{base};'
                 f'[b][o]overlay=0:0:eof_action=repeat:format=gbrp,')
    graph += ('scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,'
              'setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709[v]')
    if audio:
        cmd += ['-i', str(audio)]
    cmd += ['-filter_complex', graph, '-map', '[v]']
    if audio:
        cmd += ['-map', f'{2 if plates_dir else 1}:a', '-c:a', 'aac', '-b:a', '192k', '-af', 'apad']
    if codec == 'libx264':
        cmd += ['-c:v', codec, '-preset', 'slow' if final_quality else 'veryfast', '-crf',
                '16' if final_quality else '18']
    else:
        cmd += ['-c:v', codec, '-preset', 'p5', '-cq', '19']
    cmd += ['-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-r', str(fps),
            '-frames:v', str(len(numbers)), '-t', f'{len(numbers) / fps:.6f}', '-movflags', '+faststart', str(output)]
    report = Progress('encode', len(numbers))
    errors = output.with_suffix('.ffmpeg.txt')
    with open(errors, 'w', encoding='utf-8') as err:
        proc = subprocess.Popen(cmd, cwd=frames_dir, stdout=subprocess.PIPE, stderr=err, text=True)
        for line in proc.stdout:
            if line.startswith('frame='):
                report(int(line.split('=')[1]))
        code = proc.wait()
    tail = errors.read_text(encoding='utf-8', errors='replace')[-800:]
    errors.unlink()
    if code:
        raise EncodeError(f'ffmpeg exit {code}: {tail}')
    report(len(numbers), force=True)


def vse_encode(frames_dir, numbers, layers, layer_width, audio, output, size, fps):
    """layers: [(file path, first output index, end output index, channel)]"""
    total = len(numbers)
    scene = bpy.data.scenes.new('ve_edit')
    try:
        r = scene.render
        r.resolution_x, r.resolution_y, r.resolution_percentage = *size, 100
        r.fps = fps
        scene.frame_start, scene.frame_end = 1, total
        scene.view_settings.view_transform = 'Standard'
        scene.sequencer_colorspace_settings.name = 'sRGB'
        seq = compat.strips(scene.sequence_editor_create())
        first = seq.new_image('render', str(frames_dir / f'f{numbers[0]:05d}.png'), 2, 1)
        for n in numbers[1:]:
            first.elements.append(f'f{n:05d}.png')
        first.transform.scale_x = first.transform.scale_y = size[0] / bpy.data.images.load(
            str(frames_dir / f'f{numbers[0]:05d}.png'), check_existing=True).size[0]
        for i, (path, a, b, channel) in enumerate(layers):
            strip = seq.new_image(f'ov{i}', str(path), 3 + channel, a + 1)
            compat.strip_length(strip, b - a)
            strip.blend_type = 'ALPHA_OVER'
            strip.transform.scale_x = strip.transform.scale_y = size[0] / layer_width
        if audio:
            seq.new_sound('narration', str(audio), 1, 1)
        r.use_sequencer = True
        compat.output_format(r, 'MP4')
        ff = r.ffmpeg
        ff.format, ff.codec, ff.constant_rate_factor = 'MPEG4', 'H264', 'HIGH'
        ff.audio_codec, ff.audio_bitrate = ('AAC' if audio else 'NONE'), 192
        r.filepath = str(output)
        r.use_file_extension = False
        report = Progress('encode', total)

        def wrote(sc, *_):
            report(sc.frame_current)

        bpy.app.handlers.render_write.append(wrote)
        try:
            bpy.ops.render.render(animation=True, scene=scene.name)
        finally:
            bpy.app.handlers.render_write.remove(wrote)
        report(total, force=True)
    finally:
        bpy.data.scenes.remove(scene)


def verify(path, frames, fps, wants_audio):
    if not path.exists():
        raise EncodeError('no video file was written')
    minimum = 50_000 if frames / fps >= 10 else 1000
    if path.stat().st_size < minimum:
        raise EncodeError(f'video is only {path.stat().st_size} bytes')
    try:
        clip = bpy.data.movieclips.load(str(path))
    except RuntimeError as exc:
        raise EncodeError(f'video does not open: {exc}') from exc
    found = clip.frame_duration
    bpy.data.movieclips.remove(clip)
    if abs(found - frames) > 1:
        raise EncodeError(f'video has {found} frames, expected {frames}')
    if wants_audio and b'soun' not in path.read_bytes():
        raise EncodeError('video has no audio track')


def layers_from(plates_dir, overlays_dir, numbers, fps_timeline):
    """Text layers for the sequencer in output-frame indices: plates if built, else raw overlays."""
    step = numbers[1] - numbers[0] if len(numbers) > 1 else 1
    total = len(numbers)

    def span(f0, f1):                                      # timeline frames -> output indices
        return max(0, math.ceil((f0 - numbers[0] + 1) / step)), min(total, math.ceil((f1 - numbers[0] + 1) / step))

    out = []
    if plates_dir:
        meta = json.loads((plates_dir / 'plates.json').read_text(encoding='utf-8'))
        for p in meta['plates']:
            a, b = span(p['f0'], p['f1'])
            if b > a:
                out.append((plates_dir / p['file'], a, b, 0))
        return out, meta['width']
    if not (overlays_dir / 'overlays.json').exists():
        return out, 1080
    meta = json.loads((overlays_dir / 'overlays.json').read_text(encoding='utf-8'))
    for item in meta['items']:
        a, b = span(math.floor(item['t0'] * fps_timeline + .5), math.floor(item['t1'] * fps_timeline + .5))
        if b > a:
            out.append((overlays_dir / item['file'], a, b, item['layer']))
    return out, meta['width']


def encode(frames_dir, numbers, plates_dir, overlays_dir, audio, output, size, fps, fps_timeline,
           package_root, final_quality=False):
    """Returns the name of the encoder used."""
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    partial = output.with_name(output.stem + '.partial.mp4')
    partial.unlink(missing_ok=True)
    exe, codec = find_ffmpeg(package_root, output.parent)
    # FFmpeg wants plates: without them (repo checkout without Pillow) the sequencer composites
    if exe and (plates_dir or not (overlays_dir / 'overlays.json').exists()):
        used = f'ffmpeg/{codec}'
        print(f'[VE] encoder: {used}', flush=True)
        ffmpeg_encode(exe, codec, frames_dir, numbers, plates_dir, audio, partial, size, fps, final_quality)
    else:
        used = 'blender-vse'
        print(f'[VE] encoder: {used}', flush=True)
        layers, width = layers_from(plates_dir, overlays_dir, numbers, fps_timeline)
        vse_encode(frames_dir, numbers, layers, width, audio, partial, size, fps)
    verify(partial, len(numbers), fps, bool(audio))
    os.replace(partial, output)
    return used
