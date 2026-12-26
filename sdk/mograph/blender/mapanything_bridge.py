"""Meta MapAnything (facebookresearch/map-anything) -> Blender 5.2+ Metric 3D Bridge.

100% non-generative feed-forward metric 3D reconstruction bridge:
- Converts MapAnything OpenCV (+X right, +Y down, +Z forward) cam2world poses -> Blender camera matrices
- Converts recovered pinhole intrinsics K (3x3) -> exact Blender focal length (mm) & principal point shift
- Exports & reads clean ASCII PLY point clouds + metric bounding boxes (in real-world meters)
- Imports metric point-cloud guide + exact calibrated Blender cameras directly into Blender 5.2+
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Sequence

import numpy as np


# OpenCV (+X right, +Y down, +Z forward) -> Blender camera (+X right, +Y up, -Z forward)
_CV_TO_BLENDER_CAM = np.diag([1.0, -1.0, -1.0, 1.0]).astype(np.float64)
# OpenCV world (+Y down, +Z forward) -> Blender world (+Z up, +Y forward)
_CV_TO_BLENDER_WORLD = np.array(
    [
        [1.0,  0.0,  0.0, 0.0],
        [0.0,  0.0,  1.0, 0.0],
        [0.0, -1.0,  0.0, 0.0],
        [0.0,  0.0,  0.0, 1.0],
    ],
    dtype=np.float64,
)


def opencv_points_to_blender(pts_xyz: np.ndarray) -> np.ndarray:
    """Convert OpenCV world 3D points (N, 3) [+X right, +Y down, +Z forward] -> Blender [+X right, +Y forward, +Z up]."""
    pts = np.asarray(pts_xyz, dtype=np.float64).reshape(-1, 3)
    out = np.empty_like(pts)
    out[:, 0] = pts[:, 0]
    out[:, 1] = pts[:, 2]
    out[:, 2] = -pts[:, 1]
    return out


def opencv_to_blender_pose(c2w_4x4: Sequence[Sequence[float]] | np.ndarray) -> np.ndarray:
    """Convert an OpenCV 4x4 cam2world matrix into a Blender world-space 4x4 camera matrix."""
    m = np.asarray(c2w_4x4, dtype=np.float64).reshape(4, 4)
    return _CV_TO_BLENDER_WORLD @ m @ _CV_TO_BLENDER_CAM


def intrinsics_to_blender_lens(
    K_3x3: Sequence[Sequence[float]] | np.ndarray,
    image_w: int,
    image_h: int,
    sensor_width_mm: float = 36.0,
) -> dict[str, float]:
    """Convert a 3x3 pinhole intrinsics matrix into Blender camera lens (mm) & sensor shift."""
    K = np.asarray(K_3x3, dtype=np.float64).reshape(3, 3)
    fx = float(K[0, 0])
    cx = float(K[0, 2])
    cy = float(K[1, 2])
    w = max(1.0, float(image_w))
    h = max(1.0, float(image_h))
    lens_mm = fx * (float(sensor_width_mm) / w)
    shift_x = -(cx - 0.5 * w) / w
    shift_y = (cy - 0.5 * h) / w  # Blender shift_y is normalized by max(w, h) when sensor_fit='HORIZONTAL'
    return {
        "lens_mm": round(lens_mm, 3),
        "sensor_width_mm": float(sensor_width_mm),
        "shift_x": round(shift_x, 5),
        "shift_y": round(shift_y, 5),
    }


def write_ascii_ply(path: str | Path, points_xyz: np.ndarray, colors_rgb: np.ndarray | None = None) -> Path:
    """Write a compact ASCII PLY point cloud (x y z [r g b]) with zero external dependencies."""
    pts = np.asarray(points_xyz, dtype=np.float32).reshape(-1, 3)
    has_col = colors_rgb is not None
    cols = np.clip(np.asarray(colors_rgb, dtype=np.uint8).reshape(-1, 3), 0, 255) if has_col else None

    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    header = [
        "ply",
        "format ascii 1.0",
        f"element vertex {len(pts)}",
        "property float x",
        "property float y",
        "property float z",
    ]
    if has_col:
        header += ["property uchar red", "property uchar green", "property uchar blue"]
    header.append("end_header")

    with out.open("w", encoding="ascii") as fh:
        fh.write("\n".join(header) + "\n")
        if has_col and cols is not None:
            for (x, y, z), (r, g, b) in zip(pts, cols):
                fh.write(f"{x:.5f} {y:.5f} {z:.5f} {int(r)} {int(g)} {int(b)}\n")
        else:
            for x, y, z in pts:
                fh.write(f"{x:.5f} {y:.5f} {z:.5f}\n")
    return out


def read_ply_points(path: str | Path) -> tuple[np.ndarray, np.ndarray | None]:
    """Read an ASCII PLY point cloud back into (points_xyz, colors_rgb | None)."""
    p = Path(path)
    lines = p.read_text(encoding="ascii").splitlines()
    idx = 0
    has_color = False
    while idx < len(lines):
        line = lines[idx].strip()
        if line.startswith("property uchar red"):
            has_color = True
        if line == "end_header":
            idx += 1
            break
        idx += 1
    pts, cols = [], []
    for line in lines[idx:]:
        parts = line.split()
        if len(parts) < 3:
            continue
        pts.append([float(parts[0]), float(parts[1]), float(parts[2])])
        if has_color and len(parts) >= 6:
            cols.append([int(parts[3]), int(parts[4]), int(parts[5])])
    pts_arr = np.asarray(pts, dtype=np.float32).reshape(-1, 3)
    cols_arr = np.asarray(cols, dtype=np.uint8).reshape(-1, 3) if (has_color and cols) else None
    return pts_arr, cols_arr


def export_mapanything_bundle(
    predictions: Sequence[dict[str, Any]],
    out_dir: str | Path,
    conf_percentile: float = 10.0,
    max_points: int = 120_000,
) -> dict[str, Any]:
    """Export MapAnything model.infer() outputs into a clean Blender-ready bundle.

    Writes:
    - metric_cloud.ply (Blender coordinate frame, grounded so min Z = 0.0)
    - cameras.json (exact Blender 4x4 camera matrices + focal lens & principal shift)
    - bounds.json (real-world metric width, depth, height in meters)
    """
    out_p = Path(out_dir)
    out_p.mkdir(parents=True, exist_ok=True)

    all_pts = []
    all_cols = []
    cams = []

    for i, pred in enumerate(predictions):
        pts = np.asarray(pred["pts3d"]).reshape(-1, 3)
        img = np.asarray(pred["img_no_norm"])
        h, w = img.shape[-3], img.shape[-2]
        cols = img.reshape(-1, 3)
        if cols.max() <= 1.05:
            cols = np.clip(cols * 255.0, 0, 255)

        mask = np.ones(len(pts), dtype=bool)
        if "mask" in pred and pred["mask"] is not None:
            mask &= np.asarray(pred["mask"]).reshape(-1) > 0.5
        if "conf" in pred and pred["conf"] is not None and conf_percentile > 0:
            conf = np.asarray(pred["conf"]).reshape(-1)
            thr = float(np.percentile(conf[mask], conf_percentile)) if mask.any() else 0.0
            mask &= conf >= thr

        all_pts.append(opencv_points_to_blender(pts[mask]))
        all_cols.append(cols[mask].astype(np.uint8))

        c2w_bl = opencv_to_blender_pose(np.asarray(pred["camera_poses"]).reshape(4, 4))
        lens_info = intrinsics_to_blender_lens(np.asarray(pred["intrinsics"]).reshape(3, 3), w, h)
        cams.append({
            "view_index": i,
            "image_size": [int(w), int(h)],
            "matrix_world": c2w_bl.tolist(),
            **lens_info,
        })

    pts_cat = np.concatenate(all_pts, axis=0) if all_pts else np.zeros((0, 3), dtype=np.float64)
    cols_cat = np.concatenate(all_cols, axis=0) if all_cols else np.zeros((0, 3), dtype=np.uint8)

    # Ground cloud cleanly onto Z = 0.0 and shift camera heights by the exact same delta
    z_shift = -float(np.percentile(pts_cat[:, 2], 1.0)) if len(pts_cat) > 0 else 0.0
    if len(pts_cat) > 0:
        pts_cat[:, 2] += z_shift
        for cam in cams:
            cam["matrix_world"][2][3] += z_shift

    # Deterministic stride subsample if cloud exceeds max_points
    if len(pts_cat) > max_points > 0:
        step = max(1, len(pts_cat) // max_points)
        pts_cat = pts_cat[::step]
        cols_cat = cols_cat[::step]

    ply_path = write_ascii_ply(out_p / "metric_cloud.ply", pts_cat, cols_cat)
    (out_p / "cameras.json").write_text(json.dumps(cams, indent=2), encoding="utf-8")

    if len(pts_cat) > 0:
        lo = pts_cat.min(axis=0)
        hi = pts_cat.max(axis=0)
        dims = hi - lo
    else:
        lo = hi = dims = np.zeros(3)

    bounds = {
        "point_count": int(len(pts_cat)),
        "z_ground_shift_m": round(z_shift, 4),
        "min_xyz_m": [round(float(v), 4) for v in lo],
        "max_xyz_m": [round(float(v), 4) for v in hi],
        "dimensions_m": [round(float(v), 4) for v in dims],
        "camera_count": len(cams),
        "ply_path": str(ply_path),
    }
    (out_p / "bounds.json").write_text(json.dumps(bounds, indent=2), encoding="utf-8")
    return bounds


def import_mapanything_into_blender(
    bundle_dir: str | Path,
    create_cameras: bool = True,
    collection_name: str = "MapAnything_Guide",
) -> dict[str, Any]:
    """Import a MapAnything bundle (metric_cloud.ply + cameras.json) into Blender 5.2+ as a metric guide."""
    import bpy
    from mathutils import Matrix

    bdir = Path(bundle_dir)
    col = bpy.data.collections.get(collection_name) or bpy.data.collections.new(collection_name)
    if col.name not in bpy.context.scene.collection.children:
        bpy.context.scene.collection.children.link(col)

    pts, _ = read_ply_points(bdir / "metric_cloud.ply")
    mesh = bpy.data.meshes.new("MapAnything_MetricCloud_Mesh")
    mesh.from_pydata([tuple(p) for p in pts.tolist()], [], [])
    mesh.update()
    cloud_obj = bpy.data.objects.new("MapAnything_MetricCloud", mesh)
    col.objects.link(cloud_obj)

    created_cams = []
    cams_file = bdir / "cameras.json"
    if create_cameras and cams_file.is_file():
        for cam_spec in json.loads(cams_file.read_text(encoding="utf-8")):
            cname = f"MapAnything_Cam_{cam_spec['view_index']:02d}"
            cd = bpy.data.cameras.new(cname)
            cd.lens = float(cam_spec["lens_mm"])
            cd.sensor_width = float(cam_spec["sensor_width_mm"])
            cd.shift_x = float(cam_spec["shift_x"])
            cd.shift_y = float(cam_spec["shift_y"])
            co = bpy.data.objects.new(cname, cd)
            co.matrix_world = Matrix(cam_spec["matrix_world"])
            col.objects.link(co)
            created_cams.append(co.name)

    return {"cloud_object": cloud_obj.name, "point_count": len(pts), "cameras": created_cams}
