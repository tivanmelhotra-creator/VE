"""Headless Three.js film renderer matching the Blender pipeline output contract.

Output layout (identical to `mograph.blender.pipeline`):
  out/<id>/<mode>/frames/f00001.png   (1-based frame numbering)
  out/<id>/<mode>/job.json
  out/<id>/<mode>/job_result.json
  out/<id>/<id>_<mode>.mp4
"""
import base64
import hashlib
import json
import os
import subprocess
import tempfile
import time
from fractions import Fraction
from pathlib import Path

from . import compiler, encode_ff

ROOT = Path(__file__).resolve().parents[3]
WORKER = ROOT / "sdk" / "mograph" / "three_scene" / "worker.mjs"

MODES = {
    "preview": {"size": (540, 960), "step": 2, "fast_preview": True, "samples": 1, "final": False},
    "draft": {"size": (540, 960), "step": 2, "fast_preview": True, "samples": 1, "final": False},
    "turbo": {"size": (540, 960), "step": 2, "fast_preview": True, "samples": 1, "final": False},
    "smooth24": {"size": (540, 960), "step": 1, "fast_preview": True, "samples": 1, "final": False},
    "fast": {"size": (720, 1280), "step": 1, "fast_preview": False, "samples": 4, "final": False},
    "eevee_hd": {"size": (1080, 1920), "step": 1, "fast_preview": False, "samples": 4, "final": False},
    "final": {"size": (1080, 1920), "step": 1, "fast_preview": False, "samples": 8, "final": True},
    "hd": {"size": (1080, 1920), "step": 1, "fast_preview": False, "samples": 8, "final": True},
}


def _engine_fingerprint(assets_root=None):
    """Hash of the renderer sources and project GLB parts, so cached frames expire when either changes."""
    files = sorted(WORKER.parent.glob("*.mjs")) + [ROOT / "sdk" / "mograph" / "film" / "studio_lighting.json"]
    if assets_root:
        files += sorted((Path(assets_root) / "assets" / "parts").glob("*.glb"))
    digest = hashlib.sha256()
    for path in files:
        if path.is_file():
            digest.update(path.name.encode("utf-8"))
            digest.update(path.read_bytes())
    return digest.hexdigest()[:16]


def _scene_key(compiled, size, mode, assets_root=None):
    """Hash only 3D scene-affecting inputs so text/subtitle edits keep cached frames."""
    payload = {
        "render": compiled.get("render", {}),
        "size": list(size),
        "mode": mode,
        "engine": "three",
        "code": _engine_fingerprint(assets_root),
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:16]


def _parse_frames_spec(spec, total, step):
    """Return 1-based list of frame numbers to render."""
    if not spec:
        return [i + 1 for i in range(0, total, step)]
    out = []
    for part in str(spec).split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            lo, hi = max(1, int(a)), min(total, int(b))
            out.extend(range(lo, hi + 1))
        else:
            n = int(part)
            if 1 <= n <= total:
                out.append(n)
    return sorted(set(out))


def _find_narration(proj, audio_mode, meta=None):
    if audio_mode == "none":
        return None
    if audio_mode and audio_mode != "auto":
        p = Path(audio_mode)
        if not p.is_file():
            raise FileNotFoundError(f"narration audio not found: {p}")
        return p
    proj = Path(proj)
    named = (meta or {}).get("narration")
    candidates = [proj / named] if named else []
    for folder in (proj / "assets", proj):
        candidates += [folder / f"narration{ext}" for ext in (".wav", ".mp3", ".m4a", ".ogg", ".flac")]
    return next((c for c in candidates if c.is_file()), None)


class ThreeFilmWorker:
    """Context manager wrapping `three_scene/worker.mjs` for compiled film rendering."""

    def __init__(self, compiled, size=(540, 960), options=None, assets_root=None):
        self.compiled = compiled
        self.size = tuple(size)
        self.options = dict(options or {})
        self.assets_root = str(assets_root) if assets_root else str(ROOT)
        self.proc = None
        self.backend = None

    def __enter__(self):
        self.errlog = tempfile.TemporaryFile()
        self.proc = subprocess.Popen(
            ["node", str(WORKER)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=self.errlog,
            text=True,
            cwd=str(WORKER.parent),
        )
        msg = {
            "cmd": "init_film",
            "compiled": self.compiled,
            "w": self.size[0],
            "h": self.size[1],
            "options": self.options,
            "assetsRoot": self.assets_root,
        }
        self.proc.stdin.write(json.dumps(msg) + "\n")
        self.proc.stdin.flush()
        line = self.proc.stdout.readline()
        if not line:
            err = self._stderr_tail()
            raise RuntimeError(f"worker.mjs exited during init_film: {err}")
        resp = json.loads(line)
        if "error" in resp:
            raise RuntimeError(f"worker.mjs init_film error: {resp['error']}")
        self.backend = resp.get("backend", "unknown")
        return self

    def _stderr_tail(self, limit=4000):
        self.errlog.seek(0)
        return self.errlog.read().decode("utf-8", "replace")[-limit:]

    def render_frame_png(self, frame_index_0based, camera_row=None):
        msg = {"cmd": "render", "f": int(frame_index_0based)}
        if camera_row is not None:
            msg["camera"] = dict(camera_row) if isinstance(camera_row, dict) else list(camera_row)
        self.proc.stdin.write(json.dumps(msg) + "\n")
        self.proc.stdin.flush()
        line = self.proc.stdout.readline()
        if not line:
            err = self._stderr_tail()
            raise RuntimeError(f"worker.mjs exited during render({frame_index_0based}): {err}")
        resp = json.loads(line)
        if "error" in resp:
            raise RuntimeError(f"worker.mjs render({frame_index_0based}) error: {resp['error']}")
        data_url = resp.get("png") if isinstance(resp, dict) else resp
        if not isinstance(data_url, str) or "," not in data_url:
            raise RuntimeError(f"unexpected render response: {type(resp)}")
        return base64.b64decode(data_url.split(",", 1)[1])

    def __exit__(self, exc_type, exc, tb):
        if self.proc:
            try:
                if self.proc.stdin:
                    self.proc.stdin.close()
                if self.proc.stdout:
                    self.proc.stdout.close()
            finally:
                try:
                    self.proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    self.proc.kill()
                self.errlog.close()
            self.proc = None


def render_frame_list(compiled, frame_indices_0based, out_paths, size=(540, 960), options=None, assets_root=None):
    """Render an arbitrary list of 0-based timeline frames to the given PNG paths."""
    with ThreeFilmWorker(compiled, size=size, options=options, assets_root=assets_root) as worker:
        for f_idx, dst in zip(frame_indices_0based, out_paths):
            dst = Path(dst)
            dst.parent.mkdir(parents=True, exist_ok=True)
            raw = worker.render_frame_png(f_idx)
            tmp = dst.with_suffix(".tmp.png")
            tmp.write_bytes(raw)
            os.replace(tmp, dst)
        return worker.backend


def _valid_png(path):
    if not path.exists() or path.stat().st_size < 100:
        return False
    with open(path, "rb") as fh:
        return fh.read(8) == b"\x89PNG\r\n\x1a\n"


def render_project(
    project,
    mode="draft",
    out_root=None,
    frames_spec=None,
    size=None,
    audio_mode="auto",
    stage="all",
    with_plates=True,
):
    """Compile (if needed), render frames via headless Three.js, and encode MP4."""
    proj = Path(project).resolve()
    compiled = compiler.compile_project(proj, with_plates=with_plates)
    meta = compiled["meta"]
    render_meta = compiled["render"]
    cfg = MODES.get(mode, MODES["draft"])
    render_size = tuple(size) if size else tuple(cfg["size"])
    step = cfg["step"]
    total_timeline = int(render_meta["frames"])
    fps_timeline = int(meta.get("fps", 24))
    numbers = _parse_frames_spec(frames_spec, total_timeline, step)
    if not numbers:
        raise ValueError("No frames selected to render")

    film_id = meta["id"]
    base_out = Path(out_root) if out_root else (ROOT / "out")
    film_out = base_out / film_id
    mode_dir = film_out / mode
    frames_dir = mode_dir / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)

    job_path = mode_dir / "job.json"
    result_path = mode_dir / "job_result.json"
    result_path.unlink(missing_ok=True)

    skey = _scene_key(compiled, render_size, mode, proj)
    prev_job = json.loads(job_path.read_text(encoding="utf-8")) if job_path.exists() else {}
    if prev_job.get("scene_key") != skey:
        # Scene changed: invalidate stale frames
        for old in frames_dir.glob("f*.png"):
            old.unlink(missing_ok=True)

    missing = [n for n in numbers if not _valid_png(frames_dir / f"f{n:05d}.png")]
    skipped = len(numbers) - len(missing)
    rendered = 0
    backend = prev_job.get("backend", "three")
    t0 = time.time()

    if stage in ("all", "render") and missing:
        options = {
            "fastPreview": cfg["fast_preview"],
            "samples": cfg["samples"],
            "mode": mode,
        }
        report = encode_ff.Progress("render", len(numbers))
        if skipped:
            report(skipped, force=True)
        with ThreeFilmWorker(compiled, size=render_size, options=options, assets_root=proj) as worker:
            backend = worker.backend
            for n in missing:
                raw = worker.render_frame_png(n - 1)
                dst = frames_dir / f"f{n:05d}.png"
                tmp = frames_dir / f"f{n:05d}.tmp.png"
                tmp.write_bytes(raw)
                os.replace(tmp, dst)
                rendered += 1
                report(skipped + rendered)
        report(len(numbers), force=True)

    elapsed = time.time() - t0
    spf = round(elapsed / rendered, 4) if rendered else prev_job.get("spf")
    job_data = {
        "id": film_id,
        "engine": "three",
        "mode": mode,
        "scene_key": skey,
        "size": list(render_size),
        "frames": len(numbers),
        "backend": backend,
        "spf": spf,
    }
    job_path.write_text(json.dumps(job_data, indent=2), encoding="utf-8")

    mp4_path = None
    encoder_used = None
    if stage in ("all", "encode"):
        plates_dir = proj / "build" / "plates"
        if not (plates_dir / "plates.ffconcat").exists():
            plates_dir = None
        audio = _find_narration(proj, audio_mode, meta)
        out_step = numbers[1] - numbers[0] if len(numbers) > 1 else 1
        out_fps = Fraction(fps_timeline, out_step)
        mp4_path = film_out / f"{film_id}_{mode}.mp4"
        encoder_used = encode_ff.encode(
            frames_dir=frames_dir,
            numbers=numbers,
            plates_dir=plates_dir,
            audio=audio,
            output=mp4_path,
            size=render_size,
            fps=out_fps,
            package_root=ROOT,
            final_quality=cfg["final"],
        )

    result = {
        "ok": True,
        "engine": "three",
        "backend": backend,
        "mode": mode,
        "rendered": rendered,
        "skipped": skipped,
        "total": len(numbers),
        "encoder": encoder_used,
        "mp4": str(mp4_path) if mp4_path else None,
        "elapsed_s": round(elapsed, 2),
    }
    result_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


def benchmark_eta(project, mode="final", sample_frames=10, size=None):
    """Time `sample_frames` evenly across the timeline and estimate total render time on this host."""
    proj = Path(project).resolve()
    compiled = compiler.compile_project(proj, with_plates=False)
    cfg = MODES.get(mode, MODES["final"])
    render_size = tuple(size) if size else tuple(cfg["size"])
    total_timeline = int(compiled["render"]["frames"])
    total_frames = len(range(0, total_timeline, cfg["step"]))
    n = max(1, min(sample_frames, total_timeline))
    indices = [int(i * (total_timeline - 1) / max(1, n - 1)) for i in range(n)] if n > 1 else [0]
    options = {"fastPreview": cfg["fast_preview"], "samples": cfg["samples"], "mode": mode}
    t0 = time.time()
    with ThreeFilmWorker(compiled, size=render_size, options=options, assets_root=proj) as worker:
        backend = worker.backend
        t_render = time.time()
        for f_idx in indices:
            worker.render_frame_png(f_idx)
        elapsed = max(1e-4, time.time() - t_render)
    spf = elapsed / len(indices)
    return {
        "mode": mode,
        "backend": backend,
        "size": list(render_size),
        "sample_frames": len(indices),
        "total_frames": total_frames,
        "spf": round(spf, 4),
        "estimated_seconds": round(spf * total_frames, 1),
        "startup_seconds": round(t_render - t0, 2),
    }
