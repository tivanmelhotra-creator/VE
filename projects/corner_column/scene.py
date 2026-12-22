"""Corner-column removal, 9:16, 101.09 s. +X right, -Y front, Z up; the removed column is at (+X, -Y)."""
import math
from pathlib import Path

import bpy
from mathutils import Vector

from mograph.blender import lib

DURATION, FBX_TIME = 101.09, 93.0
H, N = 1.7, 5
XS, YS = (-3.9, 0.0, 3.9), (-3.5, 0.0, 3.5)
HX, HY = 4.2, 3.8
CORE = (-2.7, 2.3)
MACRO_X = 60.0
# close-up beats stand on their own small plinth so the camera can move in without cropping it
DETAIL_BASES = {"rebar_base": (-1.5, 4.7, -4.3, 1.5), "jacket_base": (-0.75, 4.65, -4.25, 0.75)}
CS = 0.34                                   # column side
BEATS = {"intro": (0, 12.3), "cantilever": (12.3, 16.25), "load": (16.25, 28), "torsion": (28, 45.25),
         "rebar": (45.25, 56.9), "jacket": (56.9, 62.1), "brace": (62.1, 66.6), "macro": (66.6, 84.6),
         "final": (84.6, DURATION)}
QA_FRAMES = [("1a corner column blinking", 1.7), ("1b column removal", 4.2), ("1c panoramic corner", 7.2),
             ("1d two cantilevers", 15.4), ("2 deflection + load path", 27.2), ("3 seismic torsion CR/CM", 39.0),
             ("4 rebar cage", 53.0), ("5a steel jackets x2", 61.6), ("5b balancing braces", 65.5),
             ("6a creep: rigid vs slip", 72.0), ("6b cracked vs intact", 83.0), ("6c strengthened summary", 93.0)]

ITEMS = []                                  # (object, tag, storey)
M = {}
PARTS = {}


def add(ob, tag, storey=0):
    for o in ob if isinstance(ob, list) else [ob]:
        o.name = f"{tag}_{len(ITEMS):04d}"
        ITEMS.append((o, tag, storey))
    return ob


def materials():
    m = lib.material
    M.update(
        concrete=m("concrete", "#c9c5bc", 0.82, noise=0.09, noise_scale=5),
        slab=m("slab", "#d8d4cb", 0.8, noise=0.07, noise_scale=4),
        ghost_concrete=m("xray_concrete", "#b9bfc4", 0.6, alpha=0.12),
        stone=m("stone", "#c9bda6", 0.85, noise=0.16, noise_scale=3),
        core=m("core", "#b3aea4", 0.85, noise=0.08),
        frame=m("frame", "#33383d", 0.38, 0.7),
        glass=m("glass", "#6f8d9c", 0.06, 0.4, alpha=0.48),
        rail=m("rail", "#b9d4da", 0.05, 0.3, alpha=0.3),
        pane=m("pane", "#7f9ea8", 0.05, 0.35, alpha=0.42),
        wood=m("wood", "#8a4f27", 0.55, noise=0.3, noise_scale=9),
        interior=m("interior", "#e8ddcb", 0.9),
        plant=m("plant", "#4d6b35", 0.9, noise=0.3, noise_scale=20),
        steel=m("steel", "#2f4a57", 0.34, 0.85),
        bolt=m("bolt", "#aeb4b8", 0.28, 1.0),
        rebar=m("rebar", "#5d646b", 0.32, 0.95),
        stirrup=m("stirrup", "#3b444d", 0.35, 0.9),
        anchor=m("anchor", "#12c4d6", 0.3, 0.6, emit=0.8),
        red=m("red", "#e8402f", 0.45, emit=0.35),
        orange=m("orange", "#f59a14", 0.45, emit=0.35),
        teal=m("teal", "#0f8f82", 0.45, emit=0.3),
        blue=m("blue", "#2447b5", 0.35, emit=0.25),
        crack=m("crack", "#ffffff", 0.3, emit=0.8),
        gasket=m("gasket", "#14d6bd", 0.5, emit=1.5),
        track=m("track", "#4a525c", 0.32, 0.85, alpha=0.3),
    )


def parts(project):
    folder = Path(project) / "assets/parts"
    for name, mat in (("hex_bolt", "bolt"), ("batten_strap", "steel"), ("l_angle", "steel"), ("base_plate", "steel"),
                      ("head_bracket", "frame"), ("slip_track", "track"), ("gusset", "steel")):
        PARTS[name] = lib.import_part(folder / f"{name}.glb", M[mat])


def sag(x, y):
    return -0.34 * max(0.0, x / HX) ** 2 * max(0.0, -y / HY) ** 2


# ---- structure and architecture ---------------------------------------------

def columns():
    for k in range(N):
        for x in XS:
            for y in YS:
                if (x, y) == (-3.9, 3.5):
                    continue                # inside the shear core
                corner = (x, y) == (3.9, -3.5)
                edge = (x, y) in ((3.9, 0.0), (0.0, -3.5))
                tag = "corner_col" if corner else "edge_col" if edge else "col"
                h = H - 0.18
                add(lib.box("c", (CS, CS, h), (x, y, k * H + h / 2), M["concrete"]), tag, k)
        add(lib.box("core", (1.9, 1.9, H - 0.18), (CORE[0] - 0.4, CORE[1] + 0.4, k * H + (H - 0.18) / 2), M["core"]),
            "core", k)


def slabs_and_beams():
    add(lib.box("base", (10.6, 9.8, 0.46), (0, 0, -0.23), M["stone"], bevel=0.05), "base")
    for tag, (x0, x1, y0, y1) in DETAIL_BASES.items():
        add(lib.box("base", (x1 - x0, y1 - y0, 0.46), ((x0 + x1) / 2, (y0 + y1) / 2, -0.23), M["stone"], bevel=0.05), tag)
    # the free-corner joint keeps the isolated frame of the jacket shot continuous
    for z in (H, 2 * H):
        add(lib.box("joint", (CS, CS, 0.24), (3.9, -3.5, z - 0.3), M["concrete"], 0), "jacket_base")
    for tag in DETAIL_BASES:
        for x, y in ((3.9, 0.0), (0.0, -3.5)):
            add(lib.box("joint", (CS, CS, 0.18), (x, y, H - 0.09), M["concrete"], 0), tag)
    for k in range(N):
        z = (k + 1) * H
        add(lib.grid_slab("s", -HX, HX, -HY, HY, z - 0.18, z, M["slab"], sag), "slab", k)
        zb = z - 0.42
        for x0, x1, y, tag in ((-3.9, 0, -3.5, "beam"), (0, 3.9, -3.5, "corner_beam"), (-3.9, 0, 3.5, "beam"),
                               (0, 3.9, 3.5, "beam"), (-3.9, 0, 0, "beam"), (0, 3.9, 0, "beam")):
            add(lib.grid_slab("b", x0 + CS / 2, x1 - CS / 2, y - 0.15, y + 0.15, zb, z - 0.18, M["concrete"], sag,
                              nx=16, ny=2), tag, k)
        for y0, y1, x, tag in ((-3.5, 0, 3.9, "corner_beam"), (0, 3.5, 3.9, "beam"), (-3.5, 0, -3.9, "beam"),
                               (0, 3.5, -3.9, "beam"), (-3.5, 0, 0, "beam"), (0, 3.5, 0, "beam")):
            add(lib.grid_slab("b", x - 0.15, x + 0.15, y0 + CS / 2, y1 - CS / 2, zb, z - 0.18, M["concrete"], sag,
                              nx=2, ny=16), tag, k)


def window(a, b, z0, z1, tag, k):
    """Glazed bay between two plan points: glass, mullions and rails."""
    a, b = Vector((a[0], a[1], 0)), Vector((b[0], b[1], 0))
    d = b - a
    length, mid = d.length, (a + b) / 2
    along_x = abs(d.x) > abs(d.y)
    size = lambda l, t, h: (l, t, h) if along_x else (t, l, h)
    add(lib.box("g", size(length, 0.025, z1 - z0), (mid.x, mid.y, (z0 + z1) / 2), M["glass"], 0), tag, k)
    for z in (z0, z1):
        add(lib.box("r", size(length, 0.07, 0.06), (mid.x, mid.y, z), M["frame"], 0), tag, k)
    n = max(1, round(length / 0.85))
    for i in range(n + 1):
        p = a + d * i / n
        add(lib.box("m", size(0.05, 0.07, z1 - z0), (p.x, p.y, (z0 + z1) / 2), M["frame"], 0), tag, k)


def facade():
    for k in range(N):
        z0, z1 = k * H + 0.04, (k + 1) * H - 0.2
        front, right = -HY + 0.12, HX - 0.12
        window((-4.0, front), (-0.1, front), z0, z1, "facade_bay", k)      # left front bay (braced later)
        window((0.1, front), (1.75, front), z0, z1, "facade", k)
        window((1.85, front), (HX - 0.14, front), z0, z1, "corner_glass", k)
        window((right, -HY + 0.14), (right, -1.55), z0, z1, "corner_glass", k)
        window((right, -1.45), (right, 1.6), z0, z1, "facade", k)
        window((right, 1.7), (right, 3.7), z0, z1, "facade", k)
        window((-4.0, HY - 0.12), (4.0, HY - 0.12), z0, z1, "facade", k)
        window((-HX + 0.12, -3.6), (-HX + 0.12, 0.9), z0, z1, "facade", k)
        for i in range(5):                  # timber louvres
            add(lib.box("w", (0.05, 0.2, z1 - z0), (HX + 0.06, 1.75 + i * 0.16, (z0 + z1) / 2), M["wood"]), "facade", k)
            add(lib.box("w", (0.07, 0.16, z1 - z0), (-0.55 + i * 0.16, -HY - 0.02, (z0 + z1) / 2), M["wood"]),
                "facade", k)
        if k:                               # balconies
            z = k * H
            add(lib.box("bs", (0.5, 3.0, 0.09), (HX + 0.25, 0.1, z - 0.06), M["slab"]), "facade", k)
            add(lib.box("br", (0.025, 3.0, 0.55), (HX + 0.49, 0.1, z + 0.27), M["rail"], 0), "facade", k)
            add(lib.box("bh", (0.05, 3.0, 0.04), (HX + 0.49, 0.1, z + 0.56), M["frame"], 0), "facade", k)
        # interior: partitions and furniture read through the glass
        add(lib.box("i", (0.1, 3.2, 1.25), (-1.2, -0.4, k * H + 0.64), M["interior"]), "interior", k)
        add(lib.box("i", (2.4, 0.1, 1.25), (1.4, 1.5, k * H + 0.64), M["interior"]), "interior", k)
        add(lib.box("i", (1.2, 0.55, 0.42), (1.6, -1.2, k * H + 0.22), M["wood"]), "interior", k)


def panoramic_outline():
    for k in range(N):
        z0, z1 = k * H + 0.06, (k + 1) * H - 0.22
        y, x = -HY + 0.06, HX - 0.06
        for pts in ([(1.85, y, z0), (x, y, z0), (x, y, z1), (1.85, y, z1)],
                    [(x, y, z0), (x, -1.55, z0), (x, -1.55, z1), (x, y, z1)]):
            add(lib.tube("o", pts, 0.026, M["red"], cyclic=True), "pano_outline", k)


def roof():
    z = N * H
    for x, y, w, d in ((0, -HY + 0.05, 2 * HX, 0.1), (0, HY - 0.05, 2 * HX, 0.1),
                       (-HX + 0.05, 0, 0.1, 2 * HY - 0.2), (HX - 0.05, 0, 0.1, 2 * HY - 0.2)):
        add(lib.box("p", (w, d, 0.2), (x, y, z + 0.1), M["slab"]), "roof", N - 1)
        add(lib.box("p", (w, 0.03 if d < 0.5 else d, 0.34) if d < 0.5 else (0.03, d, 0.34),
                    (x, y, z + 0.38), M["rail"], 0), "roof", N - 1)
    add(lib.box("h", (1.8, 1.7, 1.0), (CORE[0] - 0.4, CORE[1] + 0.4, z + 0.5), M["slab"]), "roof", N - 1)
    add(lib.box("h", (2.0, 1.9, 0.1), (CORE[0] - 0.4, CORE[1] + 0.4, z + 1.05), M["core"]), "roof", N - 1)
    add(lib.box("h", (0.5, 0.04, 0.75), (CORE[0] - 0.1, CORE[1] - 0.47, z + 0.38), M["frame"]), "roof", N - 1)
    for x in (0.5, 3.3):
        for y in (-2.0, 0.2):
            add(lib.box("p", (0.1, 0.1, 1.0), (x, y, z + 0.5), M["frame"]), "roof", N - 1)
    for i in range(12):
        add(lib.box("p", (0.1, 2.5, 0.08), (0.45 + i * 0.263, -0.9, z + 1.04), M["wood"]), "roof", N - 1)
    add(lib.box("pl", (0.55, 0.55, 0.3), (-2.8, -2.6, z + 0.15), M["core"]), "roof", N - 1)
    for dx, dz, s in ((0, 0.55, 0.5), (0.18, 0.72, 0.34), (-0.16, 0.74, 0.3)):
        add(lib.box("t", (s, s, s), (-2.8 + dx, -2.6, z + dz), M["plant"], s * 0.22), "roof", N - 1)


# ---- beat rigs ----------------------------------------------------------------

def load_rig():
    z = 2 * H + 0.3
    c = (3.9, -3.5, z)
    g = {"spread": [], "down": [], "drop": [], "moment": []}
    g["spread"] += lib.arrow("flow", [(3.55, -3.5, z), (0.45, -3.5, z)], 0.095, M["orange"])
    g["spread"] += lib.arrow("flow", [(3.9, -3.15, z), (3.9, -0.45, z)], 0.095, M["orange"])
    g["down"] += lib.arrow("flow", [(0, -HY - 0.4, z), (0, -HY - 0.4, 0.25)], 0.085, M["teal"])
    g["down"] += lib.arrow("flow", [(HX + 0.4, 0, z), (HX + 0.4, 0, 0.25)], 0.085, M["teal"])
    g["drop"] += lib.arrow("deflection", [(HX + 0.3, -HY - 0.3, z), (HX + 0.3, -HY - 0.3, H - 0.3)], 0.1, M["red"])
    for cx, cy, rot in ((0.0, -HY - 0.45, 0), (HX + 0.45, 0.0, 90)):
        pts = []
        for i in range(13):
            a = math.radians(-60 + i * 22)
            u, v = 0.34 * math.cos(a), 0.34 * math.sin(a)
            pts.append((cx + (u if rot == 0 else 0), cy + (u if rot else 0), H + v))
        g["moment"] += lib.arrow("flow", pts, 0.05, M["red"])
    for objs in g.values():
        add(objs, "load_rig")
    return g


def pin(name, at, mat, top):
    x, y, z = at
    objs = [lib.cylinder(name, (x, y, z), (x, y, top), 0.05, mat)]
    objs.append(lib.tube(name, [(x, y, top + d) for d in (-0.02, 0.0)], 0.02, mat))
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.34, location=(x, y, top + 0.28), segments=24, ring_count=12)
    ball = bpy.context.object
    ball.data.materials.append(mat)
    ball["ghost"], ball["blink"] = 0.0, 0.0
    bpy.ops.object.shade_smooth()
    return objs + [ball]


def torsion_rig():
    z = N * H
    cr = pin("CR_pin", (CORE[0] + 0.85, CORE[1] - 0.85, z + 0.25), M["blue"], z + 3.1)
    cm = pin("CM_pin", (1.5, -1.7, z + 1.25), M["orange"], z + 2.6)
    pts = []
    radius = 4.7
    for i in range(33):
        a = math.radians(-105 + i * 3.6)
        pts.append((CORE[0] + 1.9 + radius * math.cos(a), CORE[1] - 1.9 + radius * math.sin(a), z + 1.75))
    arc = lib.arrow("torsion_arc", pts, 0.13, M["red"])
    for objs in (cr, cm, arc):
        add(objs, "torsion_rig")
    return {"cr": cr, "cm": cm, "arc": arc}


def cage(axis, fixed, a0, a1, z, tag="rebar_rig"):
    """Rebar cage of a beam running along axis from a0 to a1 (section 0.56 x 0.68, top at z)."""
    zc = z - 0.3
    P = (lambda a, o, h: (a, fixed + o, h)) if axis == "x" else (lambda a, o, h: (fixed + o, a, h))
    bars = []
    for o in (-0.19, 0.19):
        for h in (zc - 0.26, zc + 0.26):
            bars.append(lib.cylinder("bar", P(a0, o, h), P(a1, o, h), 0.045, M["rebar"]))
    n = int(abs(a1 - a0) / 0.55)
    for i in range(n + 1):
        a = a0 + (a1 - a0) * i / n
        outline = lib.rounded_rect(0.0, zc, 0.47, 0.61, 0.08, "y", 0.0)
        bars.append(lib.tube("tie", [P(a, p[0], p[2]) for p in outline], 0.022, M["stirrup"], cyclic=True))
    add(bars, tag)
    return bars


def rebar_rig():
    z = 2 * H
    ties = []
    # cantilevers towards the free corner and the back spans that counterbalance them
    ties += cage("x", -3.5, -0.9, 4.15, z)
    ties += cage("y", 3.9, -3.75, 0.9, z)
    diag = []
    for pts in ([(-0.7, -3.5, z - 0.56), (0.3, -3.5, z - 0.56), (1.2, -3.5, z - 0.04), (4.0, -3.5, z - 0.04)],
                [(3.9, 0.7, z - 0.56), (3.9, -0.3, z - 0.56), (3.9, -1.2, z - 0.04), (3.9, -3.6, z - 0.04)]):
        diag.append(lib.tube("anchor", pts, 0.095, M["anchor"]))
    add(diag, "rebar_rig")
    for size, at in (((5.1, 0.58, 0.7), (1.62, -3.5, z - 0.3)), ((0.58, 4.7, 0.7), (3.9, -1.42, z - 0.3))):
        add(lib.box("shell", size, at, M["ghost_concrete"], 0), "rebar_shell")
    return diag


def jacket(x, y, height):
    s = CS / 2 + 0.016
    out = []
    for sx, sy, rot in ((-1, -1, 0), (1, -1, math.pi / 2), (1, 1, math.pi), (-1, 1, -math.pi / 2)):
        out.append(lib.instance("angle", PARTS["l_angle"], (x + sx * s, y + sy * s, 0.03), rot, (1, 1, height - 0.06)))
    z = 0.28
    while z < height - 0.2:
        for dx, dy, rot in ((0, -1, 0), (1, 0, math.pi / 2), (0, 1, math.pi), (-1, 0, -math.pi / 2)):
            face = s + 0.008
            out.append(lib.instance("strap", PARTS["batten_strap"], (x + dx * face, y + dy * face, z), rot))
            tx, ty = -dy, dx
            for off in (-0.19, 0.19):
                b = lib.instance("bolt", PARTS["hex_bolt"],
                                 (x + dx * (face + 0.008) + tx * off, y + dy * (face + 0.008) + ty * off, z))
                b.rotation_mode = "QUATERNION"
                b.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(Vector((dx, dy, 0)))
                out.append(b)
        z += 0.42
    out.append(lib.instance("plate", PARTS["base_plate"], (x, y, 0.016)))
    return out


def jacket_rig():
    for x, y in ((3.9, 0.0), (0.0, -3.5)):
        add(jacket(x, y, 2 * H - 0.18), "jacket_rig")


def brace_rig():
    y = -HY - 0.14
    for x in (-3.9, -1.95):
        add(lib.box("post", (0.14, 0.1, N * H), (x, y, N * H / 2), M["steel"]), "brace_rig")
    for k in range(N):
        z0, z1 = k * H + 0.08, (k + 1) * H - 0.08
        for a, b in (((-3.9, z0), (-1.95, z1)), ((-1.95, z0), (-3.9, z1))):
            add(lib.cylinder("diag", (a[0], y, a[1]), (b[0], y, b[1]), 0.06, M["steel"]), "brace_rig")
        add(lib.box("tie", (1.95, 0.1, 0.1), (-2.925, y, (k + 1) * H - 0.08), M["steel"]), "brace_rig")
        for x, rot in ((-3.83, 0.0), (-2.02, math.pi)):
            g = lib.instance("gusset", PARTS["gusset"], (x, y - 0.07, k * H + 0.02), 0)
            g.rotation_euler = (math.pi / 2, 0, rot)
            add(g, "brace_rig")


def macro_rig():
    """Two glazing heads stacked vertically: rigidly bolted (top) and sliding deflection head (bottom)."""
    X = MACRO_X
    out = {"slab_top": [], "slab_low": [], "cracks": [], "arrows": []}
    for z0, rigid in ((2.75, True), (0.0, False)):
        moving = out["slab_top" if rigid else "slab_low"]
        moving.append(lib.box("slab", (3.0, 0.8, 0.4), (X, 0, z0 + 2.1), M["slab"], 0.025))
        for sx in (-1.19, 1.19):
            add(lib.box("jamb", (0.09, 0.11, 1.6), (X + sx, 0, z0 + 0.82), M["frame"]), "macro_rig")
        add(lib.box("sill", (2.47, 0.14, 0.11), (X, 0, z0 + 0.055), M["frame"]), "macro_rig")
        if rigid:
            moving.append(lib.box("head", (2.47, 0.14, 0.13), (X, 0, z0 + 1.835), M["frame"]))
            add(lib.box("pane", (2.29, 0.035, 1.68), (X, 0, z0 + 0.94), M["pane"], 0), "macro_rig")
            for bx in (-0.75, -0.25, 0.25, 0.75):
                b = lib.instance("bolt", PARTS["hex_bolt"], (X + bx, -0.078, z0 + 1.835))
                b.rotation_euler.x = math.pi / 2
                moving.append(b)
            out["cracks"] = lib.cracks("crack", (X, -0.028, z0 + 1.02), 2.2, 1.45, M["crack"])
            add(out["cracks"], "macro_rig")
        else:
            moving.append(lib.instance("track", PARTS["slip_track"], (X, 0, z0 + 1.90)))
            add(lib.box("strip", (2.28, 0.17, 0.085), (X, 0, z0 + 1.66), M["gasket"]), "macro_rig")
            add(lib.box("pane", (2.29, 0.035, 1.51), (X, 0, z0 + 0.86), M["pane"], 0), "macro_rig")
        arrows = lib.arrow("flow", [(X + 1.72, 0, z0 + 2.2), (X + 1.72, 0, z0 + 1.45)], 0.05, M["red"])
        out["arrows"] += arrows
        add(arrows, "macro_rig")
    add(out["slab_top"] + out["slab_low"], "macro_rig")
    add(lib.box("plinth", (3.4, 1.4, 0.44), (X, 0, -0.23), M["stone"], 0.04), "macro_rig")
    return out


# ---- choreography ---------------------------------------------------------------

def state(beat, tag, k):
    """None = hidden, otherwise the ghost (x-ray) amount."""
    if tag == "base":
        return None if beat in ("macro", "rebar", "jacket") else 0.0
    if tag in DETAIL_BASES:
        return 0.0 if tag == beat + "_base" else None
    if beat == "macro":
        return 0.0 if tag == "macro_rig" else None
    if beat == "intro":
        return None if tag.endswith("_rig") or tag in ("rebar_shell", "corner_glass") else 0.0
    if beat == "cantilever":
        if tag == "corner_beam":
            return 0.0
        return 0.86 if tag in ("col", "edge_col", "core", "slab", "beam") else None
    if beat == "load":
        return 0.0 if (tag == "load_rig" or k < 2 and tag in ("slab", "edge_col", "col", "corner_beam", "beam")) else None
    if beat == "torsion":
        return None if tag in ("corner_col", "corner_glass", "pano_outline") or (tag.endswith("_rig") and
                                                                          tag != "torsion_rig") else 0.0
    if beat == "rebar":
        if tag in ("rebar_rig", "rebar_shell"):
            return 0.0
        return 0.0 if tag == "edge_col" and k < 2 else None
    if beat == "jacket":
        if tag == "jacket_rig":
            return 0.0
        return 0.0 if tag in ("edge_col", "corner_beam") and k < 2 else None
    # brace and final: strengthened building
    if tag in ("corner_col", "pano_outline", "rebar_rig", "rebar_shell", "load_rig", "torsion_rig", "macro_rig",
               "facade_bay"):
        return None
    if k < 2 and tag in ("corner_glass", "facade", "interior") and beat == "brace":
        return None
    return 0.0


def visibility():
    for ob, tag, k in ITEMS:
        for beat, (t0, _) in BEATS.items():
            g = state(beat, tag, k)
            lib.show(ob, g is not None, t0)
            lib.key(ob, '["ghost"]', g or 0.0, t0)


def tagged(*tags):
    return [(o, k) for o, t, k in ITEMS if t in tags]


def pulse(objects, t0, t1, period=0.75, peak=1.0, rest=0.25):
    for ob, _ in objects:
        lib.key(ob, '["blink"]', 0.0, t0 - 1 / lib.FPS)     # nothing may leak before or after the pulse
        t = t0
        while t < t1:
            lib.key(ob, '["blink"]', peak, t)
            if t + period / 2 < t1:
                lib.key(ob, '["blink"]', rest, t + period / 2)
            t += period
        lib.key(ob, '["blink"]', 0.0, t1)


def animate(load, torsion, diag, macro):
    # beat 1: the corner column blinks, then retracts storey by storey; glazing wraps the corner
    pulse(tagged("corner_col"), 0.2, 5.6, rest=0.5)
    for ob, k in tagged("corner_col"):
        z, start = ob.location.z, 3.5 + k * 0.22
        for t, s in ((0, 1.0), (start, 1.0), (start + 1.1, 0.001)):
            lib.key(ob, "scale", s, t, 2)
        lib.show(ob, False, 5.7)
    for ob, k in tagged("corner_glass"):
        lib.show(ob, True, 5.6 + k * 0.12)
    for ob, k in tagged("pano_outline"):
        lib.show(ob, False, 0)
        lib.show(ob, True, 6.0 + k * 0.12)
        lib.show(ob, False, BEATS["cantilever"][0])
    pulse(tagged("corner_beam"), 12.35, 16.2, 1.0, 1.0, 0.65)
    # beat 2: free corner deflects, loads travel to the set-back columns
    for ob, _ in tagged("slab", "beam", "corner_beam"):
        kb = ob.data.shape_keys.key_blocks["sag"]
        for t, v in ((0, 0), (17.0, 0), (20.5, 1.0), (27.9, 1.0), (28.0, 0)):
            kb.value = v
            kb.keyframe_insert("value", frame=lib.frame(t))
    lib.grow(load["drop"], 17.0, 19.0)
    lib.grow(load["spread"], 21.0, 23.5)
    lib.grow(load["down"], 23.5, 25.5)
    lib.grow(load["moment"], 24.5, 26.0)
    pulse([(o, k) for o, k in tagged("edge_col") if k < 2], 23.0, 27.9, 1.1, 0.55, 0.15)
    # beat 3: elastic twist about the stiff rear-left core
    lib.grow(torsion["arc"], 30.0, 33.5)
    pivots = []
    for k in range(N):
        e = lib.empty(f"twist_pivot_{k}", (CORE[0], CORE[1], 0))
        pivots.append(e)
    bpy.context.view_layer.update()
    for ob, tag, k in ITEMS:
        if tag in ("base", "macro_rig", "load_rig", *DETAIL_BASES):
            continue
        ob.parent = pivots[k if tag not in ("torsion_rig", "rebar_rig", "rebar_shell", "jacket_rig", "brace_rig") else
                           (N - 1 if tag == "torsion_rig" else 0)]
        ob.matrix_parent_inverse = pivots[0].matrix_world.inverted()
    for k, e in enumerate(pivots):
        lib.key(e, "rotation_euler", 0.0, 0, 2)
        t = 29.0
        while t < 45.0:
            amp = math.radians(0.75) * (k + 1) * math.exp(-max(0, t - 40) / 3)
            lib.key(e, "rotation_euler", amp * math.sin((t - 29.0) * 2 * math.pi / 2.2), t, 2)
            t += 0.275
        lib.key(e, "rotation_euler", 0.0, 45.2, 2)
    # beat 4 / 5
    lib.grow(diag, 49.0, 51.5)
    pulse([(o, 0) for o in diag], 51.5, 56.8, 1.2, 0.0, 0.0)
    # beat 6: the slab creeps down; only the rigid head breaks the glass
    for name in ("slab_top", "slab_low"):
        for ob in macro[name]:
            z = ob.location.z
            for t, dz in ((66.6, 0.0), (68.5, 0.0), (73.0, -0.085)):
                lib.key(ob, "location", z + dz, t, 2)
    lib.grow(macro["arrows"], 68.3, 69.8)
    for i, ob in enumerate(macro["cracks"]):
        lib.show(ob, False, BEATS["macro"][0])
        lib.show(ob, True, 76.4 + (i % 9) * 0.35)


def corners(x0, x1, y0, y1, z0, z1):
    return [(x, y, z) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]


def cameras():
    cam = lib.camera()
    building = corners(-HX - 0.4, HX + 0.6, -HY - 0.4, HY + 0.2, -0.46, N * H + 0.5) + \
        corners(CORE[0] - 1.3, CORE[0] + 0.5, CORE[1] - 0.5, CORE[1] + 1.3, N * H, N * H + 1.15) + \
        corners(-5.3, 5.3, -4.9, 4.9, -0.46, 0.0)
    low = corners(-5.15, 5.15, -4.75, 4.75, -0.45, 0.0) + corners(-HX, HX + 0.9, -HY - 0.6, HY, 0, 2 * H + 0.9)
    shot = lambda b, pts, az, el, push=1.03: lib.shot(cam, pts, *BEATS[b], az, el, push)
    shot("intro", building, (36, 45), (22, 21))
    shot("cantilever", building, (43, 37), (24, 27))
    shot("load", low, (38, 46), (36, 33))
    shot("torsion", building + corners(-3.0, 4.5, -4.2, 2.0, N * H, N * H + 3.6), (32, 42), (27, 24), 1.02)
    plinth = lambda tag: corners(*DETAIL_BASES[tag], -0.46, 0.0)
    shot("rebar", corners(-1.0, 4.3, -3.9, 1.0, H - 0.2, 2 * H + 0.05) + plinth("rebar_base"),
         (50, 40), (20, 18))
    shot("jacket", corners(-0.5, 4.4, -4.0, 0.5, -0.1, 2 * H + 0.2) + plinth("jacket_base"), (42, 34), (20, 18))
    shot("brace", building, (30, 36), (19, 21))
    shot("macro", corners(MACRO_X - 1.65, MACRO_X + 1.95, -0.5, 0.5, -0.46, 5.07), (-10, -4), (15, 14), 1.0)
    shot("final", building, (28, 46), (22, 20))


def build(project):
    ITEMS.clear()
    PARTS.clear()
    M.clear()
    lib.reset()
    materials()
    parts(project)
    lib.studio()
    columns()
    slabs_and_beams()
    facade()
    panoramic_outline()
    roof()
    load = load_rig()
    torsion = torsion_rig()
    diag = rebar_rig()
    jacket_rig()
    brace_rig()
    macro = macro_rig()
    visibility()
    animate(load, torsion, diag, macro)
    cameras()
