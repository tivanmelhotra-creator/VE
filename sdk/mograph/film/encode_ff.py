"""Frames + text plates + narration -> MP4 via FFmpeg/ffprobe (no bpy dependency).

Shared by both the Blender pipeline (`mograph.blender.encode`) and the headless
Three.js film runner (`mograph.film.three_film`).
"""
import json
import os
import shutil
import subprocess
import time
from fractions import Fraction
from pathlib import Path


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


def find_ffprobe(package_root=None):
    """Locate ffprobe alongside VE_FFMPEG, _runtime/ffmpeg, or PATH."""
    env = os.environ.get('VE_FFPROBE')
    candidates = [env]
    ff = os.environ.get('VE_FFMPEG')
    if ff and ff != 'none':
        p = Path(ff)
        candidates.append(p.with_name('ffprobe.exe' if p.suffix.lower() == '.exe' else 'ffprobe'))
    if package_root:
        candidates.append(Path(package_root) / '_runtime/ffmpeg/ffprobe.exe')
    candidates.append(shutil.which('ffprobe'))
    for c in candidates:
        if c and Path(c).exists():
            return str(c)
    return shutil.which('ffprobe')


def audio_seconds(path, package_root=None):
    """Duration of an audio file in seconds via ffprobe; raises ValueError when unreadable."""
    probe = find_ffprobe(package_root)
    if not probe:
        raise ValueError('ffprobe not found on PATH')
    try:
        res = subprocess.run(
            [probe, '-v', 'error', '-select_streams', 'a:0',
             '-show_entries', 'stream=duration:format=duration',
             '-of', 'json', str(path)],
            capture_output=True, text=True, timeout=30,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError(str(exc)) from exc
    if res.returncode != 0:
        raise ValueError(res.stderr.strip() or f'ffprobe exit {res.returncode}')
    try:
        data = json.loads(res.stdout or '{}')
    except json.JSONDecodeError as exc:
        raise ValueError(f'ffprobe invalid JSON: {exc}') from exc
    dur = None
    streams = data.get('streams') or []
    if streams and streams[0].get('duration') not in (None, 'N/A'):
        dur = float(streams[0]['duration'])
    elif (data.get('format') or {}).get('duration') not in (None, 'N/A'):
        dur = float(data['format']['duration'])
    if dur is None or dur <= 0.01:
        raise ValueError('no audio samples')
    return dur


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
    fps_frac = Fraction(fps).limit_denominator(1000)
    fps_str = str(fps_frac)
    tb_str = str(Fraction(1, 1) / fps_frac)
    fps_float = float(fps_frac)
    cmd = [exe, '-hide_banner', '-loglevel', 'error', '-nostats', '-progress', 'pipe:1', '-y']
    step = numbers[1] - numbers[0] if len(numbers) > 1 else 1
    if step == 1:
        cmd += ['-framerate', fps_str, '-start_number', str(numbers[0]), '-i', 'f%05d.png']
    else:                                                  # image2 needs contiguous numbers
        listing = ['ffconcat version 1.0']
        for n in numbers:
            listing += [f'file f{n:05d}.png', f'duration {1.0 / fps_float:.7f}']
        (Path(frames_dir) / 'frames.ffconcat').write_text('\n'.join(listing) + '\n', encoding='ascii')
        cmd += ['-f', 'concat', '-safe', '0', '-i', 'frames.ffconcat']
    # concat rounds image timestamps to 1/25 s, so both inputs are re-stamped by frame count
    base = f'[0:v]settb={tb_str},setpts=N,scale={w}:{h}:flags=bilinear,format=gbrp[b]'
    graph = f'{base};[b]'
    if plates_dir:
        cmd += ['-f', 'concat', '-safe', '0', '-i', str(Path(plates_dir) / 'plates.ffconcat')]
        # plates are cut on timeline frames: expand to that rate, then keep the frames that were rendered
        graph = (f"[1:v]fps={fps_frac * step},select='not(mod(n,{step}))',settb={tb_str},setpts=N,"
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
        cmd += ['-c:v', codec, '-pix_fmt', 'yuv420p', '-profile:v', 'high', '-level', '4.1',
                '-preset', 'slow' if final_quality else 'veryfast', '-crf',
                '16' if final_quality else '18']
    else:
        cmd += ['-c:v', codec, '-pix_fmt', 'yuv420p', '-profile:v', 'high', '-level', '4.1',
                '-preset', 'p5', '-cq', '19']
    cmd += ['-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-r', fps_str,
            '-frames:v', str(len(numbers)), '-t', f'{len(numbers) / fps_float:.6f}', '-movflags', '+faststart', str(output)]
    report = Progress('encode', len(numbers))
    errors = Path(output).with_suffix('.ffmpeg.txt')
    with open(errors, 'w', encoding='utf-8') as err:
        proc = subprocess.Popen(cmd, cwd=frames_dir, stdout=subprocess.PIPE, stderr=err, text=True)
        for line in proc.stdout:
            if line.startswith('frame='):
                report(int(line.split('=')[1]))
        code = proc.wait()
    tail = errors.read_text(encoding='utf-8', errors='replace')[-800:]
    errors.unlink(missing_ok=True)
    if code:
        raise EncodeError(f'ffmpeg exit {code}: {tail}')
    report(len(numbers), force=True)


def verify(path, frames, fps, wants_audio, package_root=None):
    """Verify encoded MP4 without bpy using ffprobe."""
    path = Path(path)
    if not path.exists():
        raise EncodeError('no video file was written')
    minimum = 200_000 if frames / float(fps) >= 10 else 1000
    if path.stat().st_size < minimum:
        raise EncodeError(f'video is only {path.stat().st_size} bytes')
    probe = find_ffprobe(package_root)
    if probe:
        res = subprocess.run(
            [probe, '-v', 'error', '-count_frames', '-select_streams', 'v:0',
             '-show_entries', 'stream=nb_read_frames,nb_frames', '-of', 'json', str(path)],
            capture_output=True, text=True, timeout=60,
        )
        if res.returncode != 0:
            raise EncodeError(f'video does not open: {res.stderr.strip()}')
        data = json.loads(res.stdout or '{}')
        streams = data.get('streams') or []
        if not streams:
            raise EncodeError('video has no video stream')
        raw_count = streams[0].get('nb_read_frames') or streams[0].get('nb_frames')
        if raw_count and str(raw_count).isdigit():
            found = int(raw_count)
            if abs(found - frames) > 1:
                raise EncodeError(f'video has {found} frames, expected {frames}')
        if wants_audio:
            ares = subprocess.run(
                [probe, '-v', 'error', '-select_streams', 'a',
                 '-show_entries', 'stream=codec_type', '-of', 'json', str(path)],
                capture_output=True, text=True, timeout=30,
            )
            adata = json.loads(ares.stdout or '{}') if ares.returncode == 0 else {}
            if not (adata.get('streams') or []):
                raise EncodeError('video has no audio track')
    elif wants_audio and b'soun' not in path.read_bytes():
        raise EncodeError('video has no audio track')


def encode(frames_dir, numbers, plates_dir, audio, output, size, fps, package_root, final_quality=False):
    """Standalone FFmpeg encode + verify (no bpy required)."""
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    partial = output.with_name(output.stem + '.partial.mp4')
    partial.unlink(missing_ok=True)
    exe, codec = find_ffmpeg(package_root, output.parent)
    if not exe:
        raise EncodeError('ffmpeg with libx264/h264_nvenc not found')
    used = f'ffmpeg/{codec}'
    print(f'[VE] encoder: {used}', flush=True)
    ffmpeg_encode(exe, codec, frames_dir, numbers, plates_dir, audio, partial, size, fps, final_quality)
    verify(partial, len(numbers), fps, bool(audio), package_root=package_root)
    os.replace(partial, output)
    return used
