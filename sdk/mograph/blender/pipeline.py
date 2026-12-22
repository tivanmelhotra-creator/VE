"""Headless pipeline: build scene -> .blend + .fbx -> resumable PNG frames -> H.264 MP4 with narration.

    blender -b --factory-startup --python-exit-code 1 -P pipeline.py -- --project DIR --out DIR --mode fast
"""
import argparse, hashlib, importlib.util, json, os, shutil, sys, time
from pathlib import Path

import bpy

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from mograph.blender import lib  # noqa: E402


def load_scene(project):
    spec = importlib.util.spec_from_file_location("ve_scene", Path(project) / "scene.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def fingerprint(project, mode):
    h = hashlib.sha1(mode.encode())
    for p in [Path(project) / "scene.py", HERE / "lib.py", *sorted((Path(project) / "assets/parts").glob("*.glb"))]:
        h.update(p.read_bytes())
    return h.hexdigest()[:8]


def render_still(t, path):
    scene = bpy.context.scene
    scene.frame_set(lib.frame(t))
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)


def render_frames(folder, first, last):
    folder.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    started, done = time.time(), 0
    for n in range(first, last + 1):
        target = folder / f"f{n:05d}.png"
        if target.exists() and target.stat().st_size:
            continue
        tmp = folder / f"tmp_{n:05d}.png"
        scene.frame_set(n)
        scene.render.filepath = str(tmp)
        bpy.ops.render.render(write_still=True)
        os.replace(tmp, target)
        done += 1
        per = (time.time() - started) / done
        print(f"VE frame {n}/{last}  {per:.1f}s/frame  ETA {per * (last - n) / 60:.0f} min", flush=True)


def assemble(project, folder, first, last, out_file, size):
    scene = bpy.data.scenes.new("assembly")
    w, h = size
    r = scene.render
    r.resolution_x, r.resolution_y, r.fps = w, h, lib.FPS
    r.image_settings.file_format = "FFMPEG"
    r.ffmpeg.format, r.ffmpeg.codec = "MPEG4", "H264"
    r.ffmpeg.constant_rate_factor = "HIGH"
    r.ffmpeg.audio_codec, r.ffmpeg.audio_bitrate = "AAC", 192
    scene.view_settings.view_transform = "Standard"
    se = scene.sequence_editor_create()
    strips = se.strips if hasattr(se, "strips") else se.sequences
    video = strips.new_image("frames", str(folder / f"f{first:05d}.png"), 1, 1, fit_method="FIT")
    for n in range(first + 1, last + 1):
        video.elements.append(f"f{n:05d}.png")
    total = last - first + 1
    scene.frame_start, scene.frame_end = 1, total
    assets = Path(project) / "assets"
    index = assets / "overlays/overlays.json"
    for i, o in enumerate(json.loads(index.read_text(encoding="utf-8")) if index.exists() else []):
        a = max(1, lib.frame(o["start"]) - first + 1)
        b = min(total + 1, lib.frame(o["end"]) - first + 1)
        if b <= a:
            continue
        s = strips.new_image(f"ov{i}", str(assets / "overlays" / o["file"]), 3 + i % 20, a, fit_method="FIT")
        s.frame_final_duration = b - a
        s.blend_type = "ALPHA_OVER"
    narration = assets / "narration.mp3"
    if narration.exists():
        sound = strips.new_sound("narration", str(narration), 2, 2 - first)
        sound.frame_final_end = min(sound.frame_final_end, total + 1)
    else:
        print("VE WARNING: assets/narration.mp3 not found - the MP4 will have no sound.", flush=True)
    r.filepath = str(out_file)
    bpy.ops.render.render(animation=True, scene=scene.name)


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--project", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--mode", choices=sorted(lib.MODES), default="fast")
    ap.add_argument("--stills", help="'qa' or comma separated seconds")
    ap.add_argument("--name", default="corner_column")
    ap.add_argument("--frames", help="A-B frame range")
    ap.add_argument("--skip-export", action="store_true")
    ap.add_argument("--no-video", action="store_true")
    args = ap.parse_args(argv)
    project, out = Path(args.project).resolve(), Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    module = load_scene(project)
    module.build(project)
    scene = bpy.context.scene
    scene.frame_start, scene.frame_end = 1, lib.frame(module.DURATION) - 1
    print("VE render setup:", lib.configure(scene, args.mode), flush=True)

    if args.stills:
        times = [t for _, t in module.QA_FRAMES] if args.stills == "qa" else [float(v) for v in args.stills.split(",")]
        for t in times:
            render_still(t, out / f"still_{t:06.2f}.png")
        return

    if not args.skip_export:
        blend = str(out / f"{args.name}_studio.blend")
        scene.frame_set(lib.frame(module.FBX_TIME))
        bpy.ops.wm.save_as_mainfile(filepath=blend, compress=True)
        print("VE saved", blend, flush=True)
        lib.export_fbx(out / f"{args.name}_studio.fbx")
        print("VE exported FBX", flush=True)
    if args.no_video:
        return

    first, last = (int(v) for v in args.frames.split("-")) if args.frames else (scene.frame_start, scene.frame_end)
    folder = out / f"_frames_{args.mode}_{fingerprint(project, args.mode)}"
    render_frames(folder, first, last)
    final = out / f"{args.name}_final.mp4"
    assemble(project, folder, first, last, final, lib.MODES[args.mode][1:3])
    if not final.exists() or final.stat().st_size < 1000:
        raise RuntimeError("MP4 was not written")
    print("VE done:", final, flush=True)


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
