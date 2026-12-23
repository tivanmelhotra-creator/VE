"""EDT-08: Global audio loudness (LUFS) measurement and music-ducking filter builder."""
from __future__ import annotations

import re
import subprocess


def measure_lufs(audio_path: str) -> dict:
    """Measure integrated LUFS and true peak of an audio/video file via FFmpeg ebur128."""
    proc = subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-nostats", "-i", str(audio_path),
            "-filter_complex", "ebur128=peak=true", "-f", "null", "-",
        ],
        capture_output=True,
        text=True,
    )
    txt = proc.stderr or ""
    txt = txt.rsplit("Summary:", 1)[-1]  # earlier progress lines start at -70 LUFS
    m_i = re.search(r"I:\s*(-?\d+(?:\.\d+)?)\s*LUFS", txt)
    m_tp = re.search(r"Peak:\s*(-?\d+(?:\.\d+)?)\s*dBFS", txt)
    integrated = float(m_i.group(1)) if m_i else None
    true_peak = float(m_tp.group(1)) if m_tp else None
    return {
        "integrated_lufs": integrated,
        "true_peak_dbfs": true_peak,
        "ok": proc.returncode == 0 and integrated is not None,
    }


def build_ducking_filter(
    speech_windows: list[tuple[float, float]],
    duck_db: float = -14.0,
    target_lufs: float = -16.0,
) -> str:
    """Build an FFmpeg audio filter that ducks music under speech windows and normalizes to target LUFS."""
    if speech_windows:
        cond = "+".join(f"between(t,{a:.3f},{b:.3f})" for a, b in speech_windows)
        vol = f"volume='if({cond},{duck_db:.1f}dB,0dB)':eval=frame"
        return f"{vol},loudnorm=I={target_lufs:.1f}:TP=-1.5:LRA=11"
    return f"loudnorm=I={target_lufs:.1f}:TP=-1.5:LRA=11"


def check_audio_lufs(audio_path: str, target_lufs: float = -16.0, tolerance: float = 3.0) -> dict:
    """Doctor helper: report whether integrated loudness is within target +/- tolerance LUFS."""
    m = measure_lufs(audio_path)
    val = m["integrated_lufs"]
    within = val is not None and abs(val - target_lufs) <= tolerance
    return {**m, "target_lufs": target_lufs, "tolerance_lu": tolerance, "within_target": within}
