"""
Fast 5-Second Multi-Zone Preview + Blind 6-Zone Vision-Diff Critic +
Mandatory Architectural Safety & Realism Auditor (10% Scientific Correction).

Eliminates:
1. Blind modeling (renders 4-6 zoomed clay/matte crops in ~5 seconds during edits).
2. Confirmation bias in Critic subagents (NEVER sends "verify X was fixed" hint lists;
   enforces an unbiased Blind 6-Zone Grid Sweep across every face & elevation).
3. Unnoticed architectural/safety impossibilities (separate Safety Auditor walks every
   walkable roof, terrace, pool edge, staircase, and ground return as a real human).
"""

from dataclasses import dataclass, field
from typing import Dict, List, Tuple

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


@dataclass
class FastPreviewConfig:
    samples: int = 6
    max_bounces: int = 1
    diffuse_bounces: int = 1
    glossy_bounces: int = 0
    transmission_bounces: int = 0
    transparent_max_bounces: int = 2
    volume_bounces: int = 0
    tile_width: int = 420
    tile_height: int = 520


def apply_fast_preview_settings(scene, cfg: FastPreviewConfig = FastPreviewConfig()) -> None:
    """Configure Cycles CPU for ~1-1.5s/view clay/matte geometry verification."""
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.use_denoising = False
    scene.cycles.samples = cfg.samples
    scene.cycles.max_bounces = cfg.max_bounces
    scene.cycles.diffuse_bounces = cfg.diffuse_bounces
    scene.cycles.glossy_bounces = cfg.glossy_bounces
    scene.cycles.transmission_bounces = cfg.transmission_bounces
    scene.cycles.transparent_max_bounces = cfg.transparent_max_bounces
    scene.cycles.volume_bounces = cfg.volume_bounces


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




ACTIVE_IMAGE_GEN_MODES = (
    "1. Detail Zoom & Close-up Extraction (macro close-up of distant facade/joint/clothing details)",
    "2. Hidden Angles & Multi-View Synthesis (back, side, top, or full turnaround preserving form & materials)",
    "3. Texture & PBR Map Generation (seamless/tileable albedo plates + mathematically derived Normal/Roughness/Mask)",
    "4. Editing, Isolation & Expansion (remove occluders, isolate sub-assemblies, or add harmonious structural elements)",
)

LAYER_BY_LAYER_AUDIT_CHECKS = (
    "1. Layer Isolation: Toggle/render each semantic layer (Columns, Windows, Slabs, Pool, Guardrails, Louvers) independently without scene clutter.",
    "2. Count & Inventory Verification: Count exact elements per layer against reference/blueprint (zero extra, duplicate, or missing items).",
    "3. Placement & Alignment Check: Confirm correct semantic layer assignment and exact X/Y/Z axis, grid, elevation, and adjacent-layer contact.",
)


def build_layer_audit_checklist(expected_counts: dict[str, int], actual_counts: dict[str, int]) -> dict:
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

if __name__ == "__main__":
    p = build_blind_critic_prompt(["ref.png"], ["render_v11.png", "zoom_crops.png"])
    assert "Zone 1" in p and "Zone 6" in p and "unguarded drop-off" in p
    print(f"SMOKE TEST PASS: {len(SIX_ZONES)} blind zones + {len(SAFETY_AUDIT_CHECKLIST)} safety checks.")
