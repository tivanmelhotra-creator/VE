"""Automated 90-100% Visual Fidelity Scorer, Local-Window Color SSIM, Heatmap & Multi-Frame QA.

Complements mograph.film.ref_diff by adding:
1. Gaussian Color SSIM (mean + worst local window so localized defects like detached cables
   or missing windows cannot hide behind a high global average).
2. Foreground Silhouette IoU + Gradient/Edge Alignment + Color Histogram Parity -> 0..100 score.
3. Side-by-side Visual Defect Heatmap PNG (Ref | Render | Hot Error Map + Worst-Window Box)
   for instant agent vision self-critique loops.
4. Multi-Frame Start/Mid/End Continuity Audit (detects blank/black frames, exposure flicker,
   and frozen/non-moving animations).
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Sequence

import numpy as np
from PIL import Image, ImageDraw

try:
    import cv2  # type: ignore
except ImportError:
    cv2 = None


def _gauss_blur(arr: np.ndarray, sigma: float = 1.5) -> np.ndarray:
    if cv2 is not None:
        return cv2.GaussianBlur(arr.astype(np.float32), (0, 0), sigmaX=sigma, borderType=cv2.BORDER_REFLECT)
    radius = max(1, int(round(3.0 * sigma)))
    x = np.arange(-radius, radius + 1, dtype=np.float32)
    k = np.exp(-0.5 * (x / sigma) ** 2)
    k /= k.sum()
    pad_x = np.pad(arr.astype(np.float32), ((0, 0), (radius, radius)), mode="reflect")
    tmp = np.apply_along_axis(lambda m: np.convolve(m, k, mode="valid"), axis=1, arr=pad_x)
    pad_y = np.pad(tmp, ((radius, radius), (0, 0)), mode="reflect")
    return np.apply_along_axis(lambda m: np.convolve(m, k, mode="valid"), axis=0, arr=pad_y)


def _foreground_mask(rgb: np.ndarray, tol: float = 16.0) -> np.ndarray:
    """Estimate foreground mask by measuring Euclidean distance from border median backdrop color."""
    arr = rgb.astype(np.float32)
    border = np.concatenate([arr[0, :], arr[-1, :], arr[:, 0], arr[:, -1]], axis=0)
    bg = np.median(border, axis=0)
    dist = np.linalg.norm(arr - bg[None, None, :], axis=2)
    return dist > float(tol)


def compute_silhouette_iou(ref_rgb: np.ndarray, ren_rgb: np.ndarray) -> float:
    m1 = _foreground_mask(ref_rgb)
    m2 = _foreground_mask(ren_rgb)
    union = int((m1 | m2).sum())
    if union == 0:
        return 1.0
    return float((m1 & m2).sum()) / float(union)


def compute_color_ssim(
    ref_rgb: np.ndarray,
    ren_rgb: np.ndarray,
    sigma: float = 1.5,
    grid: tuple[int, int] = (6, 6),
) -> dict[str, Any]:
    """Gaussian Color SSIM returning mean SSIM, worst local window SSIM, its box, and per-pixel map."""
    a = ref_rgb.astype(np.float32)
    b = ren_rgb.astype(np.float32)
    c1 = (0.01 * 255.0) ** 2
    c2 = (0.03 * 255.0) ** 2

    ssim_channels = []
    for ch in range(3):
        x = a[..., ch]
        y = b[..., ch]
        mu_x = _gauss_blur(x, sigma)
        mu_y = _gauss_blur(y, sigma)
        mu_x2 = mu_x * mu_x
        mu_y2 = mu_y * mu_y
        mu_xy = mu_x * mu_y
        sig_x2 = np.maximum(0.0, _gauss_blur(x * x, sigma) - mu_x2)
        sig_y2 = np.maximum(0.0, _gauss_blur(y * y, sigma) - mu_y2)
        sig_xy = _gauss_blur(x * y, sigma) - mu_xy
        num = (2.0 * mu_xy + c1) * (2.0 * sig_xy + c2)
        den = (mu_x2 + mu_y2 + c1) * (sig_x2 + sig_y2 + c2)
        ssim_channels.append(np.clip(num / np.maximum(den, 1e-6), 0.0, 1.0))

    ssim_map = np.mean(ssim_channels, axis=0)
    h, w = ssim_map.shape
    cols, rows = grid
    worst_val = 1.0
    worst_box = (0.0, 0.0, 1.0, 1.0)
    worst_label = "center"

    for r in range(rows):
        y0, y1 = r * h // rows, (r + 1) * h // rows
        for c in range(cols):
            x0, x1 = c * w // cols, (c + 1) * w // cols
            val = float(ssim_map[y0:y1, x0:x1].mean())
            if val < worst_val:
                worst_val = val
                worst_box = (round(x0 / w, 3), round(y0 / h, 3), round(x1 / w, 3), round(y1 / h, 3))
                v_pos = "top" if r < rows / 3 else ("bottom" if r >= 2 * rows / 3 else "middle")
                h_pos = "left" if c < cols / 3 else ("right" if c >= 2 * cols / 3 else "center")
                worst_label = f"{v_pos}-{h_pos}"

    return {
        "ssim_mean": float(ssim_map.mean()),
        "ssim_worst_window": float(worst_val),
        "worst_box_norm": worst_box,
        "worst_region": worst_label,
        "ssim_map": ssim_map,
    }


def compute_edge_alignment(ref_rgb: np.ndarray, ren_rgb: np.ndarray) -> float:
    """Cosine similarity of gradient magnitude fields (measures structural & silhouette alignment)."""
    g1 = ref_rgb.astype(np.float32).mean(axis=2)
    g2 = ren_rgb.astype(np.float32).mean(axis=2)
    gy1, gx1 = np.gradient(_gauss_blur(g1, 1.0))
    gy2, gx2 = np.gradient(_gauss_blur(g2, 1.0))
    m1 = np.hypot(gx1, gy1).ravel()
    m2 = np.hypot(gx2, gy2).ravel()
    n1 = float(np.linalg.norm(m1))
    n2 = float(np.linalg.norm(m2))
    if n1 < 1e-4 and n2 < 1e-4:
        return 1.0
    if n1 < 1e-4 or n2 < 1e-4:
        return 0.0
    return float(np.clip(np.dot(m1, m2) / (n1 * n2), 0.0, 1.0))


def compute_color_histogram_parity(ref_rgb: np.ndarray, ren_rgb: np.ndarray, bins: int = 24) -> float:
    """Histogram intersection parity (0..1) across RGB channels on foreground pixels."""
    m = _foreground_mask(ref_rgb) | _foreground_mask(ren_rgb)
    if int(m.sum()) < 32:
        m = np.ones(ref_rgb.shape[:2], dtype=bool)
    scores = []
    for ch in range(3):
        h1, _ = np.histogram(ref_rgb[..., ch][m], bins=bins, range=(0, 256), density=False)
        h2, _ = np.histogram(ren_rgb[..., ch][m], bins=bins, range=(0, 256), density=False)
        p1 = h1.astype(np.float64) / max(1, h1.sum())
        p2 = h2.astype(np.float64) / max(1, h2.sum())
        scores.append(float(np.minimum(p1, p2).sum()))
    return float(np.mean(scores))


def _save_heatmap_panel(
    ref_rgb: np.ndarray,
    ren_rgb: np.ndarray,
    ssim_map: np.ndarray,
    worst_box_norm: tuple[float, float, float, float],
    score: float,
    out_path: Path,
):
    """Save a 3-panel visual critique image: Reference | 3D Render | Defect Heatmap + Worst Box."""
    h, w = ref_rgb.shape[:2]
    err = np.clip(1.0 - ssim_map, 0.0, 1.0)
    # Hot colormap (dark blue -> yellow -> bright red)
    heat = np.zeros((h, w, 3), dtype=np.uint8)
    heat[..., 0] = np.clip(err * 2.2 * 255.0, 0, 255).astype(np.uint8)
    heat[..., 1] = np.clip(np.maximum(0.0, 1.0 - np.abs(err - 0.5) * 2.4) * 255.0, 0, 255).astype(np.uint8)
    heat[..., 2] = np.clip((1.0 - err * 1.6) * 180.0, 0, 255).astype(np.uint8)
    blended = np.clip(0.45 * ren_rgb.astype(np.float32) + 0.55 * heat.astype(np.float32), 0, 255).astype(np.uint8)

    panel = Image.new("RGB", (w * 3, h + 28), (24, 24, 28))
    panel.paste(Image.fromarray(ref_rgb), (0, 28))
    panel.paste(Image.fromarray(ren_rgb), (w, 28))
    panel.paste(Image.fromarray(blended), (w * 2, 28))

    draw = ImageDraw.Draw(panel)
    draw.text((8, 6), "REFERENCE", fill=(230, 230, 235))
    draw.text((w + 8, 6), "3D RENDER", fill=(230, 230, 235))
    draw.text((w * 2 + 8, 6), f"DEFECT HEATMAP  (Score: {score:.1f}%)", fill=(255, 210, 120))

    x0, y0, x1, y1 = worst_box_norm
    bx0, by0 = int(w * 2 + x0 * w), int(28 + y0 * h)
    bx1, by1 = int(w * 2 + x1 * w), int(28 + y1 * h)
    draw.rectangle([bx0, by0, bx1, by1], outline=(255, 40, 40), width=3)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    panel.save(out_path)


def audit_render_vs_ref(
    ref_path: str | Path,
    ren_path: str | Path,
    out_heatmap_path: str | Path | None = None,
    pass_threshold: float = 90.0,
    eval_width: int = 512,
) -> dict[str, Any]:
    """Compare a 3D render against its target reference image and return a 0..100 fidelity report."""
    ref_im = Image.open(ref_path).convert("RGB")
    ren_im = Image.open(ren_path).convert("RGB")
    w = min(int(eval_width), ref_im.width)
    h = max(64, int(round(ref_im.height * (w / max(1, ref_im.width)))))
    ref_rgb = np.asarray(ref_im.resize((w, h), Image.Resampling.LANCZOS), dtype=np.uint8)
    ren_rgb = np.asarray(ren_im.resize((w, h), Image.Resampling.LANCZOS), dtype=np.uint8)

    sil_iou = compute_silhouette_iou(ref_rgb, ren_rgb)
    ssim_res = compute_color_ssim(ref_rgb, ren_rgb)
    edge_align = compute_edge_alignment(ref_rgb, ren_rgb)
    color_par = compute_color_histogram_parity(ref_rgb, ren_rgb)

    # Weighted 0..100 composite score (penalizes localized worst-window defects too)
    composite = 100.0 * (
        0.32 * ssim_res["ssim_mean"]
        + 0.13 * ssim_res["ssim_worst_window"]
        + 0.25 * sil_iou
        + 0.18 * edge_align
        + 0.12 * color_par
    )

    defects = []
    if sil_iou < 0.88:
        defects.append(f"Silhouette mismatch (IoU={sil_iou:.2f}) — check overall proportions, stance, or camera framing.")
    if ssim_res["ssim_worst_window"] < 0.72:
        defects.append(
            f"Localized structural/material mismatch in {ssim_res['worst_region']} "
            f"(worst window SSIM={ssim_res['ssim_worst_window']:.2f}, box={ssim_res['worst_box_norm']})."
        )
    if edge_align < 0.80:
        defects.append(f"Edge/detail alignment low ({edge_align:.2f}) — add missing silhouette bevels, mullions, or fine parts.")
    if color_par < 0.82:
        defects.append(f"Material color/albedo drift ({color_par:.2f}) — recalibrate albedo tint, lighting exposure, or roughness.")

    if out_heatmap_path is not None:
        _save_heatmap_panel(
            ref_rgb, ren_rgb, ssim_res["ssim_map"], ssim_res["worst_box_norm"], composite, Path(out_heatmap_path)
        )

    return {
        "composite_score": round(composite, 2),
        "passed": bool(composite >= float(pass_threshold)),
        "pass_threshold": float(pass_threshold),
        "ssim_mean": round(ssim_res["ssim_mean"], 4),
        "ssim_worst_window": round(ssim_res["ssim_worst_window"], 4),
        "worst_region": ssim_res["worst_region"],
        "worst_box_norm": list(ssim_res["worst_box_norm"]),
        "silhouette_iou": round(sil_iou, 4),
        "edge_alignment": round(edge_align, 4),
        "color_parity": round(color_par, 4),
        "actionable_defects": defects,
        "heatmap_path": str(out_heatmap_path) if out_heatmap_path else None,
    }


def audit_multiframe_sequence(
    frame_paths: Sequence[str | Path],
    expect_motion: bool = True,
    max_luma_jump: float = 45.0,
) -> dict[str, Any]:
    """Audit Start / Mid / End (or full) rendered keyframes for blank frames, flicker, or frozen motion."""
    if not frame_paths:
        return {"passed": False, "issues": ["No frames provided."], "frames": []}

    stats = []
    issues = []
    prev_arr = None
    motion_deltas = []

    for fp in frame_paths:
        p = Path(fp)
        if not p.is_file():
            issues.append(f"Missing frame file: {p.name}")
            continue
        arr = np.asarray(Image.open(p).convert("RGB").resize((256, 144)), dtype=np.float32)
        mean_luma = float(arr.mean())
        std_luma = float(arr.std())
        stats.append({"file": p.name, "mean_luma": round(mean_luma, 2), "std_luma": round(std_luma, 2)})

        if std_luma < 2.0:
            issues.append(f"Blank or uniform frame detected: {p.name} (std={std_luma:.2f})")
        if mean_luma < 6.0:
            issues.append(f"Near-black underexposed frame detected: {p.name} (mean={mean_luma:.2f})")
        if prev_arr is not None:
            luma_jump = abs(mean_luma - float(prev_arr.mean()))
            if luma_jump > max_luma_jump:
                issues.append(f"Sudden exposure/lighting jump before {p.name} (delta_luma={luma_jump:.1f})")
            motion_deltas.append(float(np.abs(arr - prev_arr).mean()))
        prev_arr = arr

    max_motion = max(motion_deltas) if motion_deltas else 0.0
    if expect_motion and len(stats) >= 2 and max_motion < 0.35:
        issues.append(f"Animation appears frozen across Start/Mid/End frames (max pixel delta={max_motion:.3f}).")

    return {
        "passed": len(issues) == 0,
        "frame_count": len(stats),
        "max_motion_delta": round(max_motion, 3),
        "issues": issues,
        "frames": stats,
    }
