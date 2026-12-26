"""Zero-dependency Blender 5.2+ GPU auto-config, live ETA frame progress, VSE MP4 muxer & ASCII-CRLF .bat writer.

Designed so Windows users with Blender 5.2+ (no Pillow, no external ffmpeg.exe on PATH)
get clean GPU Cycles OPTIX/CUDA/HIP detection, live frame/percentage/ETA terminal logging,
resumable PNG rendering, built-in VSE H.264/AAC MP4 muxing, and corruption-free cmd.exe launchers.
"""
from __future__ import annotations

import os
import time
from pathlib import Path


def format_hms(seconds: float) -> str:
    sec = max(0, int(round(seconds)))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


def configure_cycles_gpu(scene, samples: int = 64, use_denoising: bool = True) -> dict:
    """Enable Cycles GPU rendering (OPTIX -> CUDA -> HIP -> METAL -> ONEAPI -> CPU fallback)."""
    import bpy

    scene.render.engine = "CYCLES"
    scene.cycles.samples = int(samples)
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.use_denoising = bool(use_denoising)

    prefs = bpy.context.preferences.addons.get("cycles")
    active_backend = "CPU"
    enabled_devices = []
    if prefs is not None:
        cp = prefs.preferences
        for backend in ("OPTIX", "CUDA", "HIP", "METAL", "ONEAPI"):
            try:
                cp.compute_device_type = backend
                cp.get_devices()
                gpus = [d for d in cp.devices if d.type != "CPU"]
                if gpus:
                    for d in cp.devices:
                        d.use = d.type != "CPU"
                    scene.cycles.device = "GPU"
                    active_backend = backend
                    enabled_devices = [d.name for d in gpus]
                    break
            except Exception:
                continue
    if active_backend == "CPU":
        scene.cycles.device = "CPU"
    print(f"[GPU] Cycles backend={active_backend} devices={enabled_devices or ['CPU']}", flush=True)
    return {"backend": active_backend, "devices": enabled_devices}


def render_animation_with_eta(
    scene,
    out_dir: str | Path,
    frame_start: int,
    frame_end: int,
    prefix: str = "frame_",
    resume: bool = True,
) -> list[Path]:
    """Render PNG frames with live [Frame X/N | % | s/f | Elapsed | ETA] terminal progress."""
    import bpy

    out_p = Path(out_dir)
    out_p.mkdir(parents=True, exist_ok=True)
    scene.render.image_settings.file_format = "PNG"

    total = max(1, int(frame_end) - int(frame_start) + 1)
    t_start = time.monotonic()
    rendered_count = 0
    rendered_sec = 0.0
    paths: list[Path] = []

    for idx, f in enumerate(range(int(frame_start), int(frame_end) + 1), start=1):
        fp = out_p / f"{prefix}{f:04d}.png"
        paths.append(fp)
        if resume and fp.is_file() and fp.stat().st_size > 1024:
            continue
        t0 = time.monotonic()
        scene.frame_set(f)
        scene.render.filepath = str(fp)
        bpy.ops.render.render(write_still=True)
        dt = time.monotonic() - t0
        rendered_count += 1
        rendered_sec += dt
        avg = rendered_sec / max(1, rendered_count)
        rem = (total - idx) * avg
        pct = 100.0 * idx / total
        elapsed = time.monotonic() - t_start
        print(
            f"[Render] Frame {idx:4d}/{total} ({pct:5.1f}%) | {dt:5.2f}s/f "
            f"| Elapsed {format_hms(elapsed)} | ETA {format_hms(rem)}",
            flush=True,
        )
    return paths


def mux_frames_to_mp4_vse(
    frames_dir: str | Path,
    output_mp4: str | Path,
    fps: int = 30,
    audio_path: str | Path | None = None,
    width: int | None = None,
    height: int | None = None,
    crf: str = "HIGH",
) -> Path:
    """Mux a PNG frame sequence (+ optional narration audio) into H.264/AAC MP4 via Blender's built-in VSE."""
    import bpy

    fdir = Path(frames_dir)
    pngs = sorted(p for p in fdir.iterdir() if p.is_file() and p.suffix.lower() == ".png")
    if not pngs:
        raise FileNotFoundError(f"No PNG frames found in {fdir}")

    out_p = Path(output_mp4)
    out_p.parent.mkdir(parents=True, exist_ok=True)

    # Probe frame dimensions from first PNG if not supplied
    if width is None or height is None:
        img = bpy.data.images.load(str(pngs[0]), check_existing=False)
        width, height = int(img.size[0]), int(img.size[1])
        bpy.data.images.remove(img)

    vse_scene = bpy.data.scenes.new("VE_VSE_Mux")
    vse_scene.render.resolution_x = int(width)
    vse_scene.render.resolution_y = int(height)
    vse_scene.render.resolution_percentage = 100
    vse_scene.render.fps = int(fps)
    vse_scene.frame_start = 1
    vse_scene.frame_end = len(pngs)

    vse_scene.sequence_editor_create()
    strips = getattr(vse_scene.sequence_editor, "strips", None)
    if strips is None:
        strips = vse_scene.sequence_editor.sequences

    img_strip = strips.new_image(
        name="Frames",
        filepath=str(pngs[0]),
        channel=1,
        frame_start=1,
    )
    for p in pngs[1:]:
        img_strip.elements.append(p.name)

    has_audio = bool(audio_path and Path(audio_path).is_file())
    if has_audio:
        strips.new_sound(name="Audio", filepath=str(Path(audio_path).resolve()), channel=2, frame_start=1)

    r = vse_scene.render
    r.filepath = str(out_p.resolve())
    r.image_settings.file_format = "FFMPEG"
    r.ffmpeg.format = "MPEG4"
    r.ffmpeg.codec = "H264"
    r.ffmpeg.constant_rate_factor = crf
    r.ffmpeg.ffmpeg_preset = "GOOD"
    r.ffmpeg.audio_codec = "AAC" if has_audio else "NONE"
    if has_audio:
        r.ffmpeg.audio_bitrate = 192

    prev_scene = bpy.context.window.scene if getattr(bpy.context, "window", None) else None
    try:
        if prev_scene is not None:
            bpy.context.window.scene = vse_scene
        bpy.ops.render.render(animation=True, scene=vse_scene.name)
    finally:
        if prev_scene is not None:
            bpy.context.window.scene = prev_scene
        bpy.data.scenes.remove(vse_scene)

    if not out_p.is_file() or out_p.stat().st_size == 0:
        raise RuntimeError(f"Blender VSE mux failed to write {out_p}")
    print(f"[VSE Mux] Saved {out_p} ({out_p.stat().st_size / (1024 * 1024):.2f} MB)", flush=True)
    return out_p


def write_ascii_crlf_bat(path: str | Path, content: str) -> Path:
    """Write a Windows .bat file guaranteed to be pure 7-bit ASCII with strict CRLF (\\r\\n) endings."""
    try:
        content.encode("ascii")
    except UnicodeEncodeError as exc:
        raise ValueError(f"Windows .bat launcher must be pure 7-bit ASCII: {exc}") from exc
    normalized = content.replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\r\n")
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(normalized.encode("ascii"))
    return out
