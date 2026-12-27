"""
Spatial Eyes (Math-Coordinate .md Blueprint + 1-Second Rapid Viewport Screenshots) +
Mandatory Layer-by-Layer Audit + Blind 6-Zone Vision-Diff Critic +
Mandatory Architectural Safety & Realism Auditor (10% Scientific Correction).

Eliminates:
1. Blind modeling: enforces a Mathematical & Coordinate .md Blueprint BEFORE coding AND
   1-second headless viewport preview screenshots (~1.0-1.5s/shot; 10 multi-angle or
   isolated-layer shots in ~11s inside a single Blender session, no full render needed).
2. Hidden clutter defects: enforces isolated Layer-by-Layer Audit (isolation, exact count
   inventory, X/Y/Z placement & alignment) before full-scene approval.
3. Confirmation bias in Critic subagents: NEVER sends "verify X was fixed" hint lists;
   enforces an unbiased Blind 6-Zone Grid Sweep across every face & elevation.
4. Unnoticed architectural/safety impossibilities: separate Safety Auditor walks every
   walkable roof, terrace, pool edge, staircase, and ground return as a real human.
"""

from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

SIX_ZONES: List[Tuple[str, str]] = [
    ("Zone 1 - Roof & All 4 Perimeter Edges / Safety",
     "Check ALL 4 roof edges, parapets, glass guardrails, pool-facing drop-offs, stairs/access steps, and penthouse doors."),
    ("Zone 2 - Bridges, Pools & Structural Junctions",
     "Check L-brackets, seismic bearings, acrylic wall thickness, water surface, and flush seating with zero gaps or Z-fighting."),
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
    "Walk every roof terrace and pool perimeter: is ANY walkable edge an unguarded drop-off lacking a guardrail/parapet?",
    "Check vertical & horizontal circulation: how does a human physically reach the roof, pool deck, or bridge (stairs, doors, landings)?",
    "Check structural load path: do all cantilevers, bridges, and slabs rest on real columns, shear walls, brackets, or bearings (zero floating geometry)?",
    "Check openings & clearances: do ground-floor entrances, penthouse doors, and balconies have realistic human scale and unobstructed swings?",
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


@dataclass
class RapidViewportConfig:
    """Empirically benchmarked ~1.0-1.2s/shot headless Blender viewport preview settings."""
    resolution_x: int = 640
    resolution_y: int = 360
    samples: int = 2
    max_bounces: int = 1
    diffuse_bounces: int = 1
    glossy_bounces: int = 0
    transmission_bounces: int = 2
    transparent_max_bounces: int = 4
    volume_bounces: int = 0
    jpeg_quality: int = 85
    world_rgb: Tuple[float, float, float] = (0.94, 0.94, 0.94)
    world_strength: float = 0.85


# Backwards-compatible alias
FastPreviewConfig = RapidViewportConfig


def apply_rapid_viewport_settings(scene, cfg: RapidViewportConfig = RapidViewportConfig()) -> None:
    """Configure headless Cycles CPU for ~1.0-1.2s/shot rapid viewport preview screenshots."""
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


# Backwards-compatible alias
apply_fast_preview_settings = apply_rapid_viewport_settings


def capture_rapid_viewport_shots(
    scene,
    shots: Sequence[Tuple[str, Tuple[float, float, float], Tuple[float, float, float], float, Optional[str]]],
    output_dir: str,
    cfg: RapidViewportConfig = RapidViewportConfig(),
) -> List[str]:
    """
    Capture rapid ~1s viewport preview screenshots inside a single Blender session.
    Each entry in `shots` is: (name, cam_loc, target_loc, lens_mm, isolate_collection_name_or_None).
    Returns list of saved JPEG paths.
    """
    import os
    import bpy
    from mathutils import Vector

    os.makedirs(output_dir, exist_ok=True)
    apply_rapid_viewport_settings(scene, cfg)
    cam = scene.camera
    if cam is None:
        raise RuntimeError("Scene has no active camera for rapid viewport preview.")

    # Save original collection hide_render states so isolation is cleanly restored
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
    """
    Generate a ZERO-BIAS Vision-Diff Critic prompt.
    Deliberately omits any list of 'recent fixes' so the Critic cannot suffer
    from confirmation bias and MUST audit all 6 zones independently.
    """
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
        "- Verdict: `FAIL` (if ANY fixable geometry, per-face count, safety/railing, or major material flaw exists) or `PASS`.\n"
        "- Per-zone Defect List ordered by CRITICAL / MAJOR / MINOR with exact location and concrete Blender/Python fix."
    )


if __name__ == "__main__":
    p = build_blind_critic_prompt(["ref.png"], ["render_v30.png", "zoom_crops.png"])
    assert "Zone 1" in p and "Zone 6" in p and "unguarded drop-off" in p
    sample_bp = "\n".join(f"## {s}\n- verified" for s in MATH_BLUEPRINT_REQUIRED_SECTIONS)
    assert validate_math_blueprint_md(sample_bp)["passed"] is True
    assert build_layer_audit_checklist({"Columns": 12}, {"Columns": 12})["passed"] is True
    print(
        f"SMOKE TEST PASS: {len(SIX_ZONES)} blind zones + {len(SAFETY_AUDIT_CHECKLIST)} safety checks + "
        f"{len(MATH_BLUEPRINT_REQUIRED_SECTIONS)} math blueprint sections + 1s rapid viewport helper."
    )
