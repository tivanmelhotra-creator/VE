"""
Spatial Eyes (Math-Coordinate .md Blueprint + Sub-1s Rapid Viewport Stills +
5-Second Motion Preview MP4 Clip Audit) +
Tactile Flat-3D Architectural Arrows (>45 deg camera legibility + zero-reverse CONSTANT loops) +
Mandatory Zero-Interpenetration / No-Clipping Rule +
Mandatory Layer-by-Layer Audit + Blind 6-Zone Vision-Diff Critic +
Mandatory Architectural Safety & Realism Auditor (10% Scientific Correction).
"""

from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

SIX_ZONES: List[Tuple[str, str]] = [
    ("Zone 1 - Roof & All 4 Perimeter Edges / Safety",
     "Check ALL 4 roof edges, parapets, glass guardrails, pool-facing drop-offs, stairs/access steps, and penthouse doors."),
    ("Zone 2 - Bridges, Pools & Structural Junctions",
     "Check L-brackets, seismic bearings, acrylic wall thickness, water surface, and flush seating with zero gaps, clipping, or Z-fighting."),
    ("Zone 3 - Main Front Facade & Open Corners",
     "Check corner columns vs solid walls, balcony railing returns, window mullion geometry ('+'), and louver slat counts."),
    ("Zone 4 - Outer Side & Inner Canyon Walls",
     "Count EVERY punched window/bay on outer sides AND inner facing walls; verify solid concrete cheeks vs open corners."),
    ("Zone 5 - Ground Floor, Inner Return & Connectors",
     "Check how ground-floor glazing turns into the inner courtyard (exact bay count vs solid concrete), colonnades, and rear/front connectors."),
    ("Zone 6 - Plinth, Urban Context & Studio Lighting",
     "Check plinth wood grain & margins (zero cropping), seamless Z=0 shadow catcher or Gorani urban context, and shadow softness."),
]

SAFETY_AUDIT_CHECKLIST: List[str] = [
    "Walk every roof terrace and pool perimeter: is ANY walkable edge an unguarded drop-off lacking a guardrail/parapet or blocked pool entry opening?",
    "Check vertical & horizontal circulation: how does a human physically reach the roof, pool deck, or bridge (stairs, doors, landings)?",
    "Check structural load path: do all cantilevers, bridges, and slabs rest on real columns, shear walls, brackets, or bearings (zero floating geometry)?",
    "Check zero interpenetration: at rest AND at peak animation frames, do any two solid structural meshes pass through or clip into each other (unless explicitly intended)?",
]

MATH_BLUEPRINT_REQUIRED_SECTIONS: Tuple[str, ...] = (
    "Coordinate System & Origin",
    "Bounding Box & Global Dimensions",
    "Parametric Formulas & Grid Spacings",
    "Per-Layer Coordinate & Inventory Table",
    "Contact, Seating & Clearance Equations",
)

ACTIVE_IMAGE_GEN_MODES: Tuple[str, ...] = (
    "1. Detail Zoom & Close-up Extraction (macro close-up of distant facade/joint/clothing details)",
    "2. Hidden Angles & Multi-View Synthesis (back, side, top, or full turnaround preserving form & materials)",
    "3. Texture & PBR Map Generation (seamless/tileable albedo plates + mathematically derived Normal/Roughness/Mask)",
    "4. Editing, Isolation & Expansion (remove occluders, isolate sub-assemblies, or add harmonious structural elements)",
)

LAYER_BY_LAYER_AUDIT_CHECKS: Tuple[str, ...] = (
    "1. Layer Isolation: Toggle/render each semantic layer (Columns, Windows, Slabs, Pool, Guardrails, Louvers) independently without scene clutter.",
    "2. Count & Inventory Verification: Count exact elements per layer against reference/blueprint (zero extra, duplicate, or missing items).",
    "3. Placement & Alignment Check: Confirm correct semantic layer assignment and exact X/Y/Z axis, grid, elevation, and adjacent-layer contact.",
)

TACTILE_FLAT_ARROW_RULES: Tuple[str, ...] = (
    "1. Flat-3D Extruded Slab Arrows ONLY: Beveled rectangular shaft + flat triangular head in satin-matte PBR (NEVER cylindrical/conical neon darts).",
    "2. >45-Degree Camera-Facing Legibility: Orient/animate flat arrow broad face toward active camera whenever view angle exceeds 45 deg.",
    "3. Zero-Reverse CONSTANT Teleport Loops: Use LINEAR forward travel + CONSTANT off-screen reset so looping arrows NEVER fly backwards.",
    "4. Full-Span Framing: Both endpoints of any dimension bar or force span must stay 100% inside the active camera frame.",
)

ZERO_INTERPENETRATION_RULE: str = (
    "MANDATORY ZERO-INTERPENETRATION RULE: Two solid structural meshes must NEVER pass through or clip into each other "
    "(at rest OR at peak animation frames) unless explicitly required as part of the design. Keep bearings bolted to moving "
    "ledges and clamp bend/sway amplitude strictly within physical clearance."
)


@dataclass
class RapidViewportConfig:
    """Empirically benchmarked ~0.8-1.2s/shot headless Blender viewport preview settings."""
    resolution_x: int = 360
    resolution_y: int = 640
    samples: int = 1
    max_bounces: int = 1
    diffuse_bounces: int = 1
    glossy_bounces: int = 0
    transmission_bounces: int = 2
    transparent_max_bounces: int = 4
    volume_bounces: int = 0
    jpeg_quality: int = 82
    world_rgb: Tuple[float, float, float] = (0.90, 0.90, 0.90)
    world_strength: float = 0.80


# Backwards-compatible alias
FastPreviewConfig = RapidViewportConfig


def apply_rapid_viewport_settings(scene, cfg: RapidViewportConfig = RapidViewportConfig()) -> None:
    """Configure headless Cycles CPU for sub-1s to ~1.2s rapid viewport preview screenshots."""
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.use_denoising = False
    scene.cycles.samples = cfg.samples
    scene.cycles.max_bounces = cfg.max_bounces
    scene.cycles.diffuse_bounces = cfg.diffuse_bounces
    scene.cycles.glossy_bounces = cfg.glossy_bounces
    scene.cycles.transmission_bounces = cfg.transmission_bounces
    scene.cycles.transparent_max_bounces = cfg.transparent_max_bounces
    scene.cycles.volume_bounces = cfg.volume_bounces
    scene.cycles.caustics_reflective = False
    scene.cycles.caustics_refractive = False
    scene.render.film_transparent = False
    scene.render.resolution_x = cfg.resolution_x
    scene.render.resolution_y = cfg.resolution_y
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "JPEG"
    scene.render.image_settings.quality = cfg.jpeg_quality
    if scene.world and scene.world.use_nodes:
        bg = scene.world.node_tree.nodes.get("Background")
        if bg:
            r, g, b = cfg.world_rgb
            bg.inputs[0].default_value = (r, g, b, 1.0)
            bg.inputs[1].default_value = cfg.world_strength


apply_fast_preview_settings = apply_rapid_viewport_settings


def capture_rapid_viewport_shots(
    scene,
    shots: Sequence[Tuple[str, Tuple[float, float, float], Tuple[float, float, float], float, Optional[str]]],
    output_dir: str,
    cfg: RapidViewportConfig = RapidViewportConfig(),
) -> List[str]:
    """Capture rapid ~1s viewport preview stills (multi-angle or isolated-layer) in a single Blender session."""
    import os
    import bpy
    from mathutils import Vector

    os.makedirs(output_dir, exist_ok=True)
    apply_rapid_viewport_settings(scene, cfg)
    cam = scene.camera
    if cam is None:
        raise RuntimeError("Scene has no active camera for rapid viewport preview.")

    orig_hide = {col.name: col.hide_render for col in bpy.data.collections}
    saved_paths: List[str] = []
    try:
        for name, loc, target, lens, isolate_col in shots:
            if isolate_col:
                for col in bpy.data.collections:
                    col.hide_render = (col.name != isolate_col)
            else:
                for col in bpy.data.collections:
                    col.hide_render = orig_hide.get(col.name, False)

            cam.location = Vector(loc)
            direction = Vector(target) - cam.location
            cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
            cam.data.lens = lens

            out_path = os.path.join(output_dir, f"vp_{name}.jpg")
            scene.render.filepath = out_path
            bpy.ops.render.render(write_still=True)
            saved_paths.append(out_path)
    finally:
        for col in bpy.data.collections:
            if col.name in orig_hide:
                col.hide_render = orig_hide[col.name]
    return saved_paths


def capture_rapid_motion_preview_mp4(
    scene,
    frame_start: int,
    frame_end: int,
    output_mp4: str,
    num_samples_frames: int = 18,
    playback_fps: int = 6,
    portrait: bool = True,
) -> str:
    """
    Screen-record a rapid 5-6s animated preview MP4 clip across [frame_start, frame_end]
    inside a single Blender session so the agent can watch its own animation via view_file
    and catch mesh interpenetration, detached bearings, framing crops, or reverse loops.
    """
    import os
    import subprocess
    import tempfile
    import bpy

    cfg = RapidViewportConfig(
        resolution_x=240 if portrait else 426,
        resolution_y=426 if portrait else 240,
        samples=1,
        max_bounces=1,
    )
    apply_rapid_viewport_settings(scene, cfg)
    os.makedirs(os.path.dirname(os.path.abspath(output_mp4)), exist_ok=True)

    step = max(1, (frame_end - frame_start) // max(1, num_samples_frames - 1))
    frames = list(range(frame_start, frame_end + 1, step))[:num_samples_frames]

    with tempfile.TemporaryDirectory(prefix="ve_motion_vp_") as tmpdir:
        for idx, fr in enumerate(frames):
            scene.frame_set(fr)
            scene.render.filepath = os.path.join(tmpdir, f"m_{idx:03d}.jpg")
            bpy.ops.render.render(write_still=True)

        subprocess.run(
            [
                "ffmpeg", "-y", "-framerate", str(playback_fps),
                "-i", os.path.join(tmpdir, "m_%03d.jpg"),
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "24",
                output_mp4,
            ],
            check=True,
            capture_output=True,
        )
    return output_mp4


def check_mesh_interpenetration_audit(
    bbox_pairs: Sequence[Tuple[str, Tuple[float, float, float, float, float, float], str, Tuple[float, float, float, float, float, float]]],
    tolerance: float = 0.02,
) -> Dict[str, object]:
    """
    Verify ZERO unintended solid-mesh interpenetration across evaluated bounding boxes.
    Each bbox is (xmin, xmax, ymin, ymax, zmin, zmax).
    """
    collisions = []
    for name_a, a, name_b, b in bbox_pairs:
        ox = min(a[1], b[1]) - max(a[0], b[0])
        oy = min(a[3], b[3]) - max(a[2], b[2])
        oz = min(a[5], b[5]) - max(a[4], b[4])
        if ox > tolerance and oy > tolerance and oz > tolerance:
            collisions.append({
                "pair": (name_a, name_b),
                "overlap_xyz": (round(ox, 4), round(oy, 4), round(oz, 4)),
            })
    return {
        "passed": len(collisions) == 0,
        "collisions": collisions,
        "rule": ZERO_INTERPENETRATION_RULE,
    }


def validate_math_blueprint_md(markdown_text: str) -> Dict[str, object]:
    """Verify that a Mathematical & Coordinate .md Blueprint contains all required Spatial Eyes sections."""
    lowered = markdown_text.lower()
    missing = [sec for sec in MATH_BLUEPRINT_REQUIRED_SECTIONS if sec.lower() not in lowered]
    return {
        "passed": len(missing) == 0,
        "missing_sections": missing,
        "required_sections": list(MATH_BLUEPRINT_REQUIRED_SECTIONS),
    }


def build_layer_audit_checklist(expected_counts: Dict[str, int], actual_counts: Dict[str, int]) -> Dict[str, object]:
    """Verify exact per-layer element inventory before full-scene Critic approval."""
    mismatches = {}
    for layer, expected in expected_counts.items():
        actual = actual_counts.get(layer, 0)
        if actual != expected:
            mismatches[layer] = {"expected": expected, "actual": actual, "delta": actual - expected}
    extra_layers = sorted(set(actual_counts.keys()) - set(expected_counts.keys()))
    return {
        "passed": (len(mismatches) == 0 and len(extra_layers) == 0),
        "mismatches": mismatches,
        "extra_layers": extra_layers,
        "checks": list(LAYER_BY_LAYER_AUDIT_CHECKS),
    }


def build_blind_critic_prompt(reference_paths: List[str], render_paths: List[str]) -> str:
    """Generate a ZERO-BIAS Vision-Diff Critic prompt covering all 6 zones + 4 safety checks."""
    refs = "\n".join(f"  - {p}" for p in reference_paths)
    rends = "\n".join(f"  - {p}" for p in render_paths)
    zones = "\n".join(f"  {i+1}. **{title}**: {desc}" for i, (title, desc) in enumerate(SIX_ZONES))
    safety = "\n".join(f"  - {item}" for item in SAFETY_AUDIT_CHECKLIST)
    return (
        "You are a HOSTILE, ZERO-MERCY Blind Vision-Diff & Architectural Safety Critic.\n"
        "You have ZERO knowledge of what the builder changed. NEVER praise effort. NEVER rubber-stamp.\n\n"
        f"Reference image(s):\n{refs}\n\n"
        f"3D Render image(s) (including zoomed crops):\n{rends}\n\n"
        "MANDATORY BLIND 6-ZONE SWEEP (inspect EVERY zone — do NOT skip any zone):\n"
        f"{zones}\n\n"
        "MANDATORY ARCHITECTURAL SAFETY & REALISM AUDIT (10% Scientific Correction):\n"
        f"{safety}\n\n"
        "Output ONLY:\n"
        "- Verdict: `FAIL` (if ANY fixable geometry, per-face count, interpenetration, safety/railing, or major material flaw exists) or `PASS`.\n"
        "- Per-zone Defect List ordered by CRITICAL / MAJOR / MINOR with exact location and concrete Blender/Python fix."
    )


if __name__ == "__main__":
    p = build_blind_critic_prompt(["ref.png"], ["render_v30.png", "zoom_crops.png"])
    assert "Zone 1" in p and "Zone 6" in p and "interpenetration" in p
    sample_bp = "\n".join(f"## {s}\n- verified" for s in MATH_BLUEPRINT_REQUIRED_SECTIONS)
    assert validate_math_blueprint_md(sample_bp)["passed"] is True
    assert build_layer_audit_checklist({"Columns": 12}, {"Columns": 12})["passed"] is True
    assert check_mesh_interpenetration_audit([("A", (0, 1, 0, 1, 0, 1), "B", (2, 3, 0, 1, 0, 1))])["passed"] is True
    assert check_mesh_interpenetration_audit([("A", (0, 1, 0, 1, 0, 1), "B", (0.5, 2, 0, 1, 0, 1))])["passed"] is False
    print(
        f"SMOKE TEST PASS: {len(SIX_ZONES)} zones + {len(SAFETY_AUDIT_CHECKLIST)} safety checks + "
        f"{len(TACTILE_FLAT_ARROW_RULES)} flat-arrow rules + motion preview MP4 + zero-interpenetration audit."
    )
