"""Frames + text plates + narration -> MP4.  FFmpeg when present, else Blender's sequencer.

The video is written to *.partial.mp4, verified, then renamed, so a failed encode never replaces a
good file and can never start a render."""
import json
import math
import os
from fractions import Fraction
from pathlib import Path

import bpy

from ..film.encode_ff import (
    EncodeError,
    Progress,
    ffmpeg_encode,
    find_ffmpeg,
    verify as verify_ff,
)
from . import compat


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


def vse_encode(frames_dir, numbers, layers, layer_width, audio, output, size, fps):
    """layers: [(file path, first output index, end output index, channel)]"""
    total = len(numbers)
    scene = bpy.data.scenes.new('ve_edit')
    try:
        r = scene.render
        r.resolution_x, r.resolution_y, r.resolution_percentage = *size, 100
        fps_frac = Fraction(fps).limit_denominator(1000)
        r.fps = fps_frac.numerator
        r.fps_base = float(fps_frac.denominator)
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


def verify(path, frames, fps, wants_audio, package_root=None):
    if not path.exists():
        raise EncodeError('no video file was written')
    minimum = 200_000 if frames / fps >= 10 else 1000
    if path.stat().st_size < minimum:
        raise EncodeError(f'video is only {path.stat().st_size} bytes')
    raw_head_tail = path.read_bytes()
    if b'ftyp' not in raw_head_tail[:64] or b'moov' not in raw_head_tail:
        raise EncodeError('MP4 is missing ftyp/moov atom (corrupt or truncated on full disk)')
    verify_ff(path, frames, fps, wants_audio, package_root=package_root)
    try:
        clip = bpy.data.movieclips.load(str(path))
    except RuntimeError as exc:
        raise EncodeError(f'video does not open: {exc}') from exc
    found = clip.frame_duration
    bpy.data.movieclips.remove(clip)
    if abs(found - frames) > 1:
        raise EncodeError(f'video has {found} frames, expected {frames}')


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
    verify(partial, len(numbers), fps, bool(audio), package_root=package_root)
    os.replace(partial, output)
    return used
