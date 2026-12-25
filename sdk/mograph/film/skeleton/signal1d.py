"""Small 1-D signal helpers (NumPy only)."""
from __future__ import annotations

import numpy as np

def runs(flags: np.ndarray) -> list[tuple[int, int]]:
    """[start, end) runs of True values."""
    d = np.diff(np.concatenate([[0], np.asarray(flags, np.int8), [0]]))
    return list(zip(np.where(d == 1)[0].tolist(), np.where(d == -1)[0].tolist()))

def merge_runs(spans: list[tuple[int, int]], gap: float) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    for a, b in spans:
        if out and a - out[-1][1] <= gap:
            out[-1] = (out[-1][0], b)
        else:
            out.append((a, b))
    return out

def smooth(x: np.ndarray, width: int) -> np.ndarray:
    width = max(1, int(width) | 1)
    if width == 1 or len(x) < width:
        return np.asarray(x, np.float64)
    pad = width // 2
    return np.convolve(np.pad(np.asarray(x, np.float64), pad, mode='edge'), np.ones(width) / width, 'valid')

def peaks(x: np.ndarray, min_height: float, min_dist: int) -> list[int]:
    """Local maxima above min_height, strongest first suppression."""
    x = np.asarray(x, np.float64)
    if len(x) < 3:
        return []
    cand = [i for i in range(1, len(x) - 1) if x[i] >= min_height and x[i] >= x[i - 1] and x[i] > x[i + 1]]
    kept: list[int] = []
    for i in sorted(cand, key=lambda i: -x[i]):
        if all(abs(i - j) >= min_dist for j in kept):
            kept.append(i)
    return sorted(kept)

def autocorr_pitch(profile: np.ndarray, lo: int, hi: int) -> float:
    """Dominant repetition period of a profile within [lo, hi] samples (0 when not periodic)."""
    p = np.asarray(profile, np.float64)
    p = p - p.mean()
    n = len(p)
    hi = min(hi, n // 2)
    if hi <= lo + 2 or not np.any(p):
        return 0.0
    ac = np.correlate(p, p, 'full')[n - 1:]
    ac = ac / np.maximum(np.arange(n, 0, -1), 1)          # unbiased
    if ac[0] <= 0:
        return 0.0
    ac = ac / ac[0]
    cand = [i for i in range(max(lo, 1), hi) if ac[i] >= ac[i - 1] and ac[i] >= ac[i + 1] and ac[i] > 0.15]
    if not cand:
        return 0.0
    best = max(ac[i] for i in cand)
    return float(next(i for i in cand if ac[i] >= 0.7 * best))     # smallest strong period, not a multiple
