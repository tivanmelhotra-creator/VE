"""EDT-08: Unified `ve make` workflow — STT/words -> silence cuts -> suggested edit spec -> QA."""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

from .audio_qa import build_ducking_filter
from .rhythm import evaluate_rhythm


def detect_speech_cuts(words: list[dict], min_silence: float = 0.8, pad: float = 0.12) -> list[dict]:
    """Group word timestamps into speech segments, removing silences >= min_silence seconds."""
    if not words:
        return []
    norm = []
    for w in words:
        t0 = float(w.get("t", w.get("start", 0.0)))
        t1 = float(w.get("end", t0 + 0.2))
        norm.append((t0, max(t0, t1), str(w.get("w", w.get("text", ""))).strip()))
    norm.sort(key=lambda x: x[0])

    cuts = []
    seg_start, seg_end = max(0.0, norm[0][0] - pad), norm[0][1]
    for t0, t1, _ in norm[1:]:
        if (t0 - seg_end) >= min_silence:
            cuts.append({"at": round(seg_start, 3), "end": round(seg_end + pad, 3)})
            seg_start, seg_end = max(0.0, t0 - pad), t1
        else:
            seg_end = max(seg_end, t1)
    cuts.append({"at": round(seg_start, 3), "end": round(seg_end + pad, 3)})
    return cuts


def _video_duration(path: str) -> float | None:
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
            capture_output=True, text=True, timeout=60,
        ).stdout.strip()
        return float(out) if out else None
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def _relative_to_spec(path: str | Path, spec_dir: Path) -> str:
    """The renderer resolves source paths against the spec's folder, not the shell's cwd."""
    full = Path(path).resolve()
    try:
        return Path(os.path.relpath(full, spec_dir)).as_posix()
    except ValueError:  # different drive on Windows
        return str(full)


def build_auto_edit(
    video_path: str,
    words_path: str | None = None,
    out_spec: str | None = None,
    min_silence: float = 0.8,
    target_lufs: float = -16.0,
) -> dict:
    """Create a suggested edit spec from video + word timestamps, run rhythm QA, and save JSON.

    The spec renders as is with `mograph.pro render`: silences are cut through `source.segments`.
    """
    spec_dir = (Path(out_spec).parent if out_spec else Path(".")).resolve()
    words: list[dict] = []
    if words_path and Path(words_path).is_file():
        raw = json.loads(Path(words_path).read_text(encoding="utf-8"))
        words = raw.get("words", raw) if isinstance(raw, dict) else list(raw)
    else:
        from .. import align as mo_align
        words = mo_align.transcribe_words(video_path)
        words_path = None
        if out_spec:  # keep the transcript: the renderer needs it for captions
            spec_dir.mkdir(parents=True, exist_ok=True)
            words_path = str(spec_dir / f"{Path(video_path).stem}.words.json")
            Path(words_path).write_text(json.dumps({"words": words}, ensure_ascii=False) + "\n", encoding="utf-8")

    cuts = detect_speech_cuts(words, min_silence=min_silence)
    duration = _video_duration(video_path)
    if duration:
        cuts = [{"at": c["at"], "end": round(min(c["end"], duration), 3)} for c in cuts if c["at"] < duration]
    speech_windows = [(c["at"], c["end"]) for c in cuts]
    duck_filter = build_ducking_filter(speech_windows, duck_db=-14.0, target_lufs=target_lufs)
    source = {"src": _relative_to_spec(video_path, spec_dir)}
    if words_path:
        source["words"] = _relative_to_spec(words_path, spec_dir)
    if cuts:
        source["segments"] = [[c["at"], c["end"]] for c in cuts]

    spec = {
        "meta": {"title": Path(video_path).stem, "generated_by": "ve make"},
        "source": source,
        "cuts": cuts,
        "audio": {"lufs": target_lufs, "target_lufs": target_lufs, "ducking_filter": duck_filter},  # renderer reads "lufs"
    }
    if words_path:
        spec["subtitles"] = {"anchor": "chest", "offset": [0, 0.35], "size": 46, "max_words": 4}
    rhythm = evaluate_rhythm(spec)
    spec["qa"] = {"rhythm": rhythm}

    if out_spec:
        Path(out_spec).parent.mkdir(parents=True, exist_ok=True)
        Path(out_spec).write_text(json.dumps(spec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    return {"spec_path": out_spec, "cuts": cuts, "rhythm": rhythm, "ducking_filter": duck_filter}
