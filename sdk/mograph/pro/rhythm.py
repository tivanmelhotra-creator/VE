"""EDT-08: Rhythm QA — cut spacing, first-3-second hook, and motion-style repetition checks."""
from __future__ import annotations


def evaluate_rhythm(spec: dict) -> dict:
    """Audit pacing rhythm of an edit spec (cuts, first-3s hook, repeated motion styles)."""
    warnings: list[str] = []
    cuts = spec.get("cuts") or []
    intervals = []
    for c in cuts:
        a = float(c.get("at", c.get("start", 0.0)))
        b = float(c.get("end", a))
        if b > a:
            intervals.append(round(b - a, 3))
    max_gap = max(intervals) if intervals else float(spec.get("duration", 0.0) or 0.0)
    min_gap = min(intervals) if intervals else 0.0
    if max_gap > 6.0:
        warnings.append(f"long static cut stretch ({max_gap:.1f}s > 6.0s); add a visual beat or cut")
    if intervals and min_gap < 0.4:
        warnings.append(f"very short cut ({min_gap:.2f}s < 0.4s) may feel like flicker")

    overlays = spec.get("overlays") or spec.get("layers") or []
    subs = spec.get("subtitles") or spec.get("subs") or []
    # A v14 spec has one caption *style* dict, not a list of timed captions: captions are simply on.
    captions_on = isinstance(subs, dict)
    if captions_on:
        subs = []
    has_hook = captions_on or any(float(x.get("at", x.get("start", 99.0))) <= 3.0 for x in overlays) or any(
        float(x.get("at", x.get("t", 99.0))) <= 3.0 for x in subs
    ) or (len(cuts) >= 2 and float(cuts[0].get("end", 99.0)) <= 3.5)
    if not has_hook:
        warnings.append("no visual hook, cut, or caption in the first 3.0 seconds")

    styles = [str(o.get("style") or o.get("motion") or o.get("type") or "") for o in overlays]
    styles = [s for s in styles if s]
    repeated = []
    run_style, run_len = None, 0
    for st in styles:
        if st == run_style:
            run_len += 1
            if run_len == 3:
                repeated.append(st)
                warnings.append(f"motion style '{st}' repeated 3+ times consecutively")
        else:
            run_style, run_len = st, 1

    return {
        "cut_count": len(intervals),
        "max_cut_gap_s": round(max_gap, 3),
        "min_cut_gap_s": round(min_gap, 3),
        "has_hook_in_3s": has_hook,
        "repeated_styles": repeated,
        "warnings": warnings,
    }
