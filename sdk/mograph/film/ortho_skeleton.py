"""Deterministic orthographic reference -> 3D wireframe skeleton (no generative models).

Takes a FRONT | RIGHT | BACK | LEFT | TOP sheet, or a single front elevation, and writes:
  skeleton_blueprint.json   every element (mass, slab, window, louver, cradle, bearing, ...) with its 3D box
  skeleton_3d.obj           wireframe grouped by semantic object (Z-up, metres)
  load_skeleton_blender.py  locked, colour-coded REF_SKELETON layers plus aligned reference images
  skeleton_overlay.png      the 3D elements re-projected onto every view, for visual review

The pipeline lives in `mograph.film.skeleton`; it needs numpy and OpenCV, imported only when used.
"""
from __future__ import annotations

from pathlib import Path


def extract_skeleton(
    project_dir: str | Path,
    ref_path: str | Path | None = None,
    out_dir: str | Path | None = None,
    height_m: float = 0.0,
    views: list[str] | None = None,
    force: bool = False,
    layers_path: str | Path | None = None,
    grid: str = 'auto',
) -> dict:
    """Run the pipeline; output goes to <project>/build/skeleton unless `out_dir` is given."""
    try:
        from .skeleton import pipeline
    except ImportError as exc:  # pragma: no cover - depends on the environment
        raise RuntimeError(f'skeleton needs numpy and OpenCV (pip install -e ".[edit]"): {exc}') from exc
    out = Path(out_dir) if out_dir else Path(project_dir) / 'build' / 'skeleton'
    return pipeline.extract(ref_path, out, height_m=height_m, view_names=views, force=force, layers_path=layers_path, grid=grid)
