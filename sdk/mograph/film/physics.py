"""Deterministic engineering physics solvers baked at compile time for Three.js + Blender parity.

Core solvers:
1. `solve_tmd_system`: Exact nonlinear Lagrangian 2-DOF building + hanging gravity pendulum TMD
   (RK4, zero artificial clamping, calibrated wind gain so apex reaches zero velocity naturally
   under gravity and accelerates through the bottom of the arc).
2. `solve_collapse`: 3D multi-body rigid storey collapse via MuJoCo (with pure-Python fallback).
3. `solve_fracture_collapse`: 3D multi-chunk (2x2 quadrants per storey) progressive buckling &
   structural fracture collapse in MuJoCo starting smoothly from rest under real gravity.
"""
import math

try:
    import mujoco as _mj
except Exception:
    _mj = None

NEEDS_MUJOCO = 'collapse_fracture needs MuJoCo: pip install mujoco'


def has_mujoco():
    return _mj is not None


def _quat_to_euler_xyz(qw, qx, qy, qz):
    """Convert unit quaternion (w, x, y, z) to intrinsic XYZ (= Three.js ZYX) Euler angles (rx, ry, rz)."""
    sinr_cosp = 2.0 * (qw * qx + qy * qz)
    cosr_cosp = 1.0 - 2.0 * (qx * qx + qy * qy)
    rx = math.atan2(sinr_cosp, cosr_cosp)
    sinp = 2.0 * (qw * qy - qz * qx)
    ry = math.copysign(math.pi / 2.0, sinp) if abs(sinp) >= 1.0 else math.asin(sinp)
    siny_cosp = 2.0 * (qw * qz + qx * qy)
    cosy_cosp = 1.0 - 2.0 * (qy * qy + qz * qz)
    rz = math.atan2(siny_cosp, cosy_cosp)
    return (rx, ry, rz)


def tmd_tuning(freq, pendulum_len, mass_ratio):
    """(structure frequency Hz, pendulum length m) of a tuned mass damper.  Whichever is not given follows
    from the other by Den Hartog's rule f_damper = f_structure / (1 + mu); a detuned damper does nothing."""
    ratio = 1.0 + max(0.01, min(0.25, float(mass_ratio)))
    if freq is None:
        length = float(pendulum_len or 4.8)
        return ratio * math.sqrt(9.81 / length) / (2.0 * math.pi), length
    length = pendulum_len if pendulum_len is not None else 9.81 / (2.0 * math.pi * float(freq) / ratio) ** 2
    return float(freq), float(length)


def solve_tmd_system(
    n_frames,
    fps=24,
    amp=1.25,
    freq=0.45,
    mass_ratio=0.07,
    damping=0.08,
    pendulum_len=3.0,
    gust_dur=1.4,
    max_angle_deg=20.0,
):
    """Solve exact nonlinear Lagrangian 2-DOF skyscraper + hanging gravity pendulum TMD.

    Equations of motion (exact cart-pendulum coupling, g = 9.81 m/s^2, NO angle clamping):
      (1 + mu) * xdd + mu * L * cos(th) * thdd = f_wind(t) - 2*zs*ws*xd - ws^2*x + mu*L*thd^2*sin(th)
      (cos(th) / L) * xdd + thdd               = -(g / L)*sin(th) - 2*zd*wd*thd

    Runs a 2-pass wind-gain calibration so the peak pendulum swing naturally reaches ~`max_angle_deg`
    with pure gravity deceleration to zero velocity at every apex and peak speed through theta = 0.
    """
    n_frames = max(2, int(n_frames))
    g = 9.81
    mu = max(0.01, min(0.25, float(mass_ratio)))
    L = max(1.2, float(pendulum_len))
    wd = math.sqrt(g / L)
    # Match structure frequency near pendulum natural frequency (Den Hartog tuning) unless overridden
    ws = 2.0 * math.pi * max(0.15, float(freq))
    zs = 0.020
    zd = max(0.03, min(0.35, float(damping)))
    target_rad = math.radians(max(6.0, min(32.0, float(max_angle_deg))))

    def integrate(wind_gain):
        def wind_f(t):
            if t <= 0.0 or t > gust_dur:
                return 0.0
            # Smooth raised-cosine wind gust impulse (C^2 smooth start & end -> no jerky kick)
            u = t / max(0.25, gust_dur)
            return wind_gain * 0.5 * (1.0 - math.cos(2.0 * math.pi * u))

        def deriv(t, s):
            x, vx, th, vth = s
            ct, st = math.cos(th), math.sin(th)
            rhs1 = wind_f(t) - 2.0 * zs * ws * vx - (ws * ws) * x + mu * L * (vth * vth) * st
            rhs2 = -(g / L) * st - 2.0 * zd * wd * vth
            # 2x2 determinant: (1 + mu) - mu * cos^2(th) = 1 + mu * sin^2(th) > 0
            det = 1.0 + mu * (st * st)
            xdd = (rhs1 - mu * L * ct * rhs2) / det
            thdd = ((1.0 + mu) * rhs2 - (ct / L) * rhs1) / det
            return (vx, xdd, vth, thdd)

        substeps = 10
        dt = 1.0 / (float(fps) * substeps)
        state = [0.0, 0.0, 0.0, 0.0]
        xs, ths, vths = [], [], []
        for f in range(n_frames):
            t0 = f / float(fps)
            xs.append(state[0])
            ths.append(state[2])
            vths.append(state[3])
            for k in range(substeps):
                tk = t0 + k * dt
                k1 = deriv(tk, state)
                s2 = [state[i] + 0.5 * dt * k1[i] for i in range(4)]
                k2 = deriv(tk + 0.5 * dt, s2)
                s3 = [state[i] + 0.5 * dt * k2[i] for i in range(4)]
                k3 = deriv(tk + 0.5 * dt, s3)
                s4 = [state[i] + dt * k3[i] for i in range(4)]
                k4 = deriv(tk + dt, s4)
                state = [state[i] + (dt / 6.0) * (k1[i] + 2 * k2[i] + 2 * k3[i] + k4[i]) for i in range(4)]
        return xs, ths, vths

    # Pass 1: unit gain to measure natural peak pendulum angle & building displacement
    xs0, ths0, _ = integrate(ws * ws * 1.5)
    peak_th = max((abs(a) for a in ths0), default=1e-3) or 1e-3
    # Pass 2: exact calibrated wind gain so pendulum naturally swings to target_rad (ZERO clamping!)
    cal_gain = (ws * ws * 1.5) * (target_rad / peak_th)
    xs, ths, vths = integrate(cal_gain)
    peak_x = max((abs(v) for v in xs), default=1e-3) or 1e-3
    b_scale = float(amp) / peak_x
    building_disp = [v * b_scale for v in xs]
    # Note sign convention: hanging pendulum along -Z; R_y(+th) moves bottom to -X, so +th matches
    # anti-phase lag when building moves +X!
    pendulum_angle = [-a for a in ths]

    return {
        'building_disp': building_disp,
        'pendulum_angle': pendulum_angle,
        'pendulum_vel': [-v for v in vths],
    }


def _solve_collapse_fallback(n_frames, fps, count, storey_h, lean_dir, fail_storey):
    lx, ly = float(lean_dir[0]), float(lean_dir[1])
    norm = math.hypot(lx, ly) or 1.0
    lx, ly = lx / norm, ly / norm
    out = {i: {'loc': [], 'rot_x': [], 'rot_y': [], 'rot_z': []} for i in range(count)}
    for f in range(n_frames):
        t = f / float(fps)
        for i in range(count):
            if i < fail_storey:
                out[i]['loc'].append((0.0, 0.0, 0.0))
                out[i]['rot_x'].append(0.0)
                out[i]['rot_y'].append(0.0)
                out[i]['rot_z'].append(0.0)
                continue
            delay = 0.04 * (i - fail_storey)
            te = max(0.0, t - delay)
            ang = min(1.35, 0.42 * te * te * (1.0 + 0.08 * (i - fail_storey)))
            h_above = (i - fail_storey + 0.5) * storey_h
            dx = lx * h_above * math.sin(ang) + lx * 0.45 * te * te
            dy = ly * h_above * math.sin(ang) + ly * 0.45 * te * te
            dz_fall = -min(i * storey_h, 0.5 * 9.81 * te * te * 0.65 + h_above * (1.0 - math.cos(ang)))
            out[i]['loc'].append((dx, dy, dz_fall))
            out[i]['rot_x'].append(-ly * ang)
            out[i]['rot_y'].append(lx * ang)
            out[i]['rot_z'].append(0.12 * ang * ((i % 2) * 2 - 1))
    return out


def collapse_slab(storey_h):
    """Height of the crushed remains of one storey (its slab plus what is left of the columns)."""
    return max(0.25, 0.3 * float(storey_h))


def collapse_pivot_z(i, fail_storey, storey_h, base_z=0.0):
    """Height about which storey body `i` turns: its slab once it can fail, else its middle."""
    h = float(storey_h)
    if i >= fail_storey:
        return float(base_z) + (i + 1) * h - collapse_slab(h) / 2
    return float(base_z) + (i + 0.5) * h


def solve_collapse(
    n_frames,
    fps=24,
    count=8,
    storey_h=3.2,
    footprint=(10.0, 10.0),
    base_z=0.0,
    lean_dir=(1.0, 0.25),
    fail_storey=1,
    impulse=1.2,
):
    """Progressive (pancake) collapse of stacked storeys.

    Storeys below `fail_storey` stay intact.  From it upwards a storey keeps only its crushed remains as a
    collision body under its own slab, so everything above drops under gravity and lands storey by storey.
    `impulse` leans the stack towards `lean_dir`.  Returns the displacement from the intact pose.
    """
    n_frames = max(2, int(n_frames))
    count = max(1, int(count))
    fail_storey = max(0, min(count - 1, int(fail_storey)))
    if _mj is None:
        return _solve_collapse_fallback(n_frames, fps, count, storey_h, lean_dir, fail_storey)

    hx, hy, h = float(footprint[0]) * 0.5, float(footprint[1]) * 0.5, float(storey_h)
    lx, ly = float(lean_dir[0]), float(lean_dir[1])
    norm = math.hypot(lx, ly) or 1.0
    lx, ly = lx / norm, ly / norm
    contact = 'friction="0.9 0.05 0.02" solref="0.03 1.3"'
    start = {i: collapse_pivot_z(i, fail_storey, h, base_z) for i in range(fail_storey, count)}

    bodies_xml = []
    if fail_storey:                                            # the intact part is immovable
        half = fail_storey * h / 2
        bodies_xml.append(f'    <geom type="box" pos="0 0 {float(base_z) + half:.4f}" '
                          f'size="{hx:.4f} {hy:.4f} {half:.4f}" {contact}/>')
    for i, zc in start.items():
        bodies_xml.append(
            f'    <body name="s_{i}" pos="0 0 {zc:.4f}"><freejoint name="j_{i}"/>'
            f'<geom type="box" size="{hx:.4f} {hy:.4f} {collapse_slab(h) / 2:.4f}" density="1200" {contact}/></body>'
        )

    xml = f"""<mujoco model="ve_collapse">
  <option gravity="0 0 -9.81" timestep="0.00416667" integrator="implicitfast" iterations="40"/>
  <worldbody>
    <geom name="ground" type="plane" pos="0 0 {float(base_z):.4f}" size="120 120 1" {contact}/>
{chr(10).join(bodies_xml)}
  </worldbody>
</mujoco>"""

    model = _mj.MjModel.from_xml_string(xml)
    data = _mj.MjData(model)
    _mj.mj_forward(model, data)

    for i in start:
        dof = model.jnt_dofadr[_mj.mj_name2id(model, _mj.mjtObj.mjOBJ_JOINT, f'j_{i}')]
        frac = (i - fail_storey + 1) / float(count - fail_storey)
        data.qvel[dof + 0] = lx * float(impulse) * frac
        data.qvel[dof + 1] = ly * float(impulse) * frac
        data.qvel[dof + 3] = -ly * 0.15 * float(impulse) * frac
        data.qvel[dof + 4] = lx * 0.15 * float(impulse) * frac
        data.qvel[dof + 5] = 0.05 * ((i % 2) * 2 - 1) * frac

    substeps = max(1, int(round((1.0 / float(fps)) / model.opt.timestep)))
    out = {i: {'loc': [], 'rot_x': [], 'rot_y': [], 'rot_z': []} for i in range(count)}
    body_ids = {i: _mj.mj_name2id(model, _mj.mjtObj.mjOBJ_BODY, f's_{i}') for i in start}
    for f in range(n_frames):
        for i in range(count):
            if i < fail_storey:
                loc, rot = (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)
            else:
                pos = data.xpos[body_ids[i]]
                loc = (float(pos[0]), float(pos[1]), float(pos[2]) - start[i])
                rot = _quat_to_euler_xyz(*data.xquat[body_ids[i]])
            out[i]['loc'].append(loc)
            for key, value in zip(('rot_x', 'rot_y', 'rot_z'), rot):
                out[i][key].append(float(value))
        if f < n_frames - 1:
            for _ in range(substeps):
                _mj.mj_step(model, data)

    return out


def _fracture_hash(n):
    x = ((int(n) & 0xFFFFFFFF) * 1664525 + 1013904223) & 0xFFFFFFFF
    x = (((x >> 13) ^ x) * 1274126177) & 0xFFFFFFFF
    return (((x >> 16) ^ x) & 0xFFFFFFFF) / 4294967295.0


def slab_shards_2d(w, d, seed):
    """Deterministic 5-shard Voronoi-like polygonal partition of [-w/2, w/2] x [-d/2, d/2].
    Exact 1:1 parity with _slabShards2D in blocks_three.mjs and blocks_bpy.py.
    """
    hw, hd = float(w) * 0.5, float(d) * 0.5
    r = lambda k: _fracture_hash(seed * 31 + k) * 2.0 - 1.0
    c0 = (-hw * (0.26 + 0.10 * r(1)), -hd * (0.24 + 0.10 * r(2)))
    c1 = ( hw * (0.28 + 0.10 * r(3)), -hd * (0.22 + 0.10 * r(4)))
    c2 = ( hw * (0.24 + 0.10 * r(5)),  hd * (0.28 + 0.10 * r(6)))
    c3 = (-hw * (0.28 + 0.10 * r(7)),  hd * (0.24 + 0.10 * r(8)))
    eS = (hw * 0.22 * r(9), -hd)
    eE = (hw, hd * 0.22 * r(10))
    eN = (hw * 0.22 * r(11), hd)
    eW = (-hw, hd * 0.22 * r(12))
    pSW, pSE, pNE, pNW = (-hw, -hd), (hw, -hd), (hw, hd), (-hw, hd)
    polys = [
        [c0, c1, c2, c3],
        [pSW, eS, c1, c0, eW],
        [eS, pSE, eE, c2, c1],
        [c2, eE, pNE, eN, c3],
        [eW, c0, c3, eN, pNW],
    ]
    out = []
    for pts in polys:
        cx = sum(p[0] for p in pts) / len(pts)
        cy = sum(p[1] for p in pts) / len(pts)
        local_pts = [((x - cx) * 0.985, (y - cy) * 0.985) for x, y in pts]
        out.append((cx, cy, local_pts))
    return out


def _wedge_geoms(key, local_pts, thickness, attrs, assets_xml):
    """MuJoCo collides a mesh as its convex hull, so a concave shard is built from convex wedges
    fanned out of its centre (the shards are star-shaped); hulls of neighbours would overlap otherwise."""
    geoms = []
    for i, (ax, ay) in enumerate(local_pts):
        bx, by = local_pts[(i + 1) % len(local_pts)]
        if abs(ax * by - ay * bx) < 1e-3:
            continue
        verts = ' '.join(f'{x:.4f} {y:.4f} {z:.4f}' for z in (-thickness * 0.5, thickness * 0.5)
                         for x, y in ((0.0, 0.0), (ax, ay), (bx, by)))
        assets_xml.append(f'    <mesh name="m_{key}_{i}" vertex="{verts}"/>')
        geoms.append(f'<geom type="mesh" mesh="m_{key}_{i}" {attrs}/>')
    return ''.join(geoms)


_SIM_HZ = 24.0
_REST_SPEED = 0.25      # m/s, about 1 cm per frame: slower than this reads as at rest


def _settle(model, data, joints, start):
    """Rolling / sliding losses real rubble has: once the main fall is over, pieces that are no longer
    falling fast lose speed, so the pile comes to rest instead of creeping for seconds."""
    if data.time < start:
        return
    keep = 0.93 if data.time < start + 1.0 else 0.8
    for jid in joints:
        dof = model.jnt_dofadr[jid]
        if abs(data.qvel[dof + 2]) < 2.0:
            data.qvel[dof:dof + 6] *= keep


def _nearest_euler(rot, prev):
    """The euler triple of the same rotation that is closest to prev (no 2 pi jumps between frames)."""
    x, y, z = rot
    turn = 2.0 * math.pi
    options = [tuple(a + turn * round((p - a) / turn) for a, p in zip(c, prev))
               for c in ((x, y, z), (x + math.pi, math.pi - y, z + math.pi))]
    return min(options, key=lambda c: sum(abs(a - p) for a, p in zip(c, prev)))


def _resample(samples, times, origin):
    """samples [(position, quaternion)] at _SIM_HZ -> dense loc / rot_x / rot_y / rot_z at `times`."""
    track = {'loc': [], 'rot_x': [], 'rot_y': [], 'rot_z': []}
    prev = (0.0, 0.0, 0.0)
    for t in times:
        i = min(len(samples) - 1, int(t * _SIM_HZ))
        j = min(len(samples) - 1, i + 1)
        u = min(1.0, max(0.0, t * _SIM_HZ - i))
        (pa, qa), (pb, qb) = samples[i], samples[j]
        sign = -1.0 if sum(a * b for a, b in zip(qa, qb)) < 0 else 1.0
        q = [a + (sign * b - a) * u for a, b in zip(qa, qb)]
        norm = math.sqrt(sum(v * v for v in q)) or 1.0
        prev = _nearest_euler(_quat_to_euler_xyz(*(v / norm for v in q)), prev)
        track['loc'].append(tuple(a + (b - a) * u - o for a, b, o in zip(pa, pb, origin)))
        for name, value in zip(('rot_x', 'rot_y', 'rot_z'), prev):
            track[name].append(value)
    return track


def _column_aprons(w, d, col_h, offset):
    """The spandrel walls and glass each engine builds onto a corner column (same numbers as
    buildFractureTower / _build_fracture_tower), as MuJoCo boxes: a toppled column lands on them."""
    sx, sy = (-1.0 if offset[0] > 0 else 1.0), (-1.0 if offset[1] > 0 else 1.0)
    parts = (((sx * w * 0.21, sy * 0.08, -col_h * 0.36), (w * 0.40, 0.22, col_h * 0.26), 2400),
             ((sx * 0.08, sy * d * 0.21, -col_h * 0.36), (0.22, d * 0.40, col_h * 0.26), 2400),
             ((sx * w * 0.20, sy * 0.14, col_h * 0.12), (w * 0.38, 0.05, col_h * 0.68), 500),
             ((sx * 0.14, sy * d * 0.20, col_h * 0.12), (0.05, d * 0.38, col_h * 0.68), 500))
    return [(pos, (a * 0.5, b * 0.5, c * 0.5), density) for pos, (a, b, c), density in parts]


def _still(path):
    """True when the last step of a [(position, quaternion)] path is slow enough to freeze."""
    return len(path) > 1 and math.dist(path[-1][0], path[-2][0]) * _SIM_HZ < _REST_SPEED


def _rest_step(path, first=0):
    """Last sample index at which the piece was still moving."""
    return next((i for i in range(len(path) - 1, first, -1)
                 if math.dist(path[i][0], path[i - 1][0]) * _SIM_HZ >= _REST_SPEED), first)


def solve_fracture_collapse(
    n_frames,
    fps=24,
    count=8,
    storey_h=3.1,
    footprint=(10.0, 10.0),
    base_z=0.0,
    fail_storey=1,
    lean_dir=(1.0, 0.22),
):
    """Progressive pancake demolition of a reinforced-concrete frame, solved in MuJoCo.

    Storeys below `fail_storey` stay intact.  The members of `fail_storey` are cut (driven down), then each
    storey above gives way in turn: its columns (`s{s}_col{c}`) are thrown out and its core (`s{s}_core`)
    drops, so the five slab shards (`s{s}_sh{k}`) above pancake.  A slab that lands hard is swapped for
    three rubble blocks (`s{s}_sh{k}_r{r}`, `visible` 0 -> 1).  Ten dust plumes start at the first impact.

    The fall is simulated on its own clock until the pile rests, then sampled onto the `n_frames` of the
    cue: a cue shorter than the fall plays it faster, so nothing is ever left hanging in mid-air.
    Every track starts at the intact pose (loc and rotation zero).
    """
    n_frames = max(2, int(n_frames))
    count = max(2, int(count))
    fail_storey = max(0, min(count - 2, int(fail_storey)))
    w, d = float(footprint[0]), float(footprint[1])
    hw, hd = w * 0.5, d * 0.5
    base_z, storey_h = float(base_z), float(storey_h)
    slab_t, col_w = 0.42, 0.52
    col_h = max(0.4, storey_h - slab_t)
    core_w, core_d = w * 0.34, d * 0.34
    col_offs = [
        (-hw + col_w * 0.65, -hd + col_w * 0.65),
        ( hw - col_w * 0.65, -hd + col_w * 0.65),
        (-hw + col_w * 0.65,  hd - col_w * 0.65),
        ( hw - col_w * 0.65,  hd - col_w * 0.65),
    ]
    lx, ly = float(lean_dir[0]), float(lean_dir[1])
    norm = math.hypot(lx, ly) or 1.0
    lx, ly = lx / norm, ly / norm

    def _build_dust(impact_frame):
        dust_out = {}
        dirs = [
            ( 0.65, -0.55, 0.30), ( 0.80,  0.35, 0.38), (-0.40,  0.75, 0.35),
            (-0.70, -0.45, 0.28), ( 0.20,  0.12, 0.65), ( 0.90, -0.05, 0.32),
            (-0.10, -0.80, 0.30), ( 0.45,  0.70, 0.36), (-0.72,  0.35, 0.34),
            ( 0.05,  0.05, 0.85),
        ]
        for idx_d, (dx, dy, dz) in enumerate(dirs):
            delay = int(idx_d * 2)
            locs, scales, ghosts = [], [], []
            for f in range(n_frames):
                start = impact_frame + delay
                u = (f - start) / max(1.0, float(fps) * 1.9)
                if u <= 0.0:
                    locs.append((0.0, 0.0, 0.0))
                    scales.append(0.001)
                    ghosts.append(0.0)
                else:
                    eu = 1.0 - math.exp(-2.2 * u)
                    # the second half of what is left of the cue clears the air: thin, sink, vanish
                    k = min(1.0, max(0.0, ((f - start) / max(1, n_frames - 1 - start) - 0.45) / 0.55))
                    fade = k * k * (3.0 - 2.0 * k)
                    locs.append((dx * 3.8 * eu, dy * 3.8 * eu, dz * 3.4 * eu * (1.0 - 0.6 * fade)))
                    scales.append(max(0.001, (0.25 + (3.4 + 0.4 * (idx_d % 3)) * eu) * (1.0 - fade)))
                    ghosts.append(0.35 + 0.65 * fade)    # ghost is transparency; >= 0.3 = doctor sees through it
            dust_out[f'dust_{idx_d}'] = {'loc': locs, 'scale': scales, 'ghost': ghosts}
        return dust_out

    if _mj is None:          # never bake a motionless "collapse": fail loudly instead
        raise RuntimeError(NEEDS_MUJOCO)

    # ------------- collapse clock: when each storey above the cut gives way, and when the pile rests
    upper = count - fail_storey - 1
    gap = min(0.28, 1.7 / max(1, upper))
    release = {s: 0.6 + (s - fail_storey - 1) * gap for s in range(fail_storey + 1, count)}
    last_release = max(release.values(), default=0.6)
    settle_at = last_release + 0.8
    horizon = int(round((last_release + 7.0) * _SIM_HZ)) + 1     # upper bound; both sims stop at rest
    min_steps = int(round((settle_at + 0.5) * _SIM_HZ))

    # ------------- stage 1: structure
    assets_xml, bodies_xml = [], []
    init_pos, keys_order, shard_meta = {}, [], {}
    cut = {}         # key -> (x, y, z_intact, final drop): members of the failing storey
    members = {}     # storey -> [(key, column offset or None)]: released when that storey gives way

    # Heavy dead-thud concrete contact (overdamped -> no plastic bounce).  Static geoms also catch released
    # members (contype 2), which pass through the falling slabs.
    CONC_CONTACT = 'friction="0.98 0.08 0.02" solref="0.045 1.65" solimp="0.88 0.96 0.008"'
    STATIC = f'contype="1" conaffinity="3" {CONC_CONTACT}'

    for s in range(count):
        z_base = base_z + s * storey_h
        z_slab = z_base + storey_h - slab_t * 0.5
        z_col = z_base + col_h * 0.5

        # central core + 4 corner columns.  The failing storey's members start at their intact pose and are
        # driven down into the identical members below (never teleported).
        parts = [(f's{s}_core', (0.0, 0.0), (core_w * 0.5, core_d * 0.5, col_h * 0.48), None)]
        parts += [(f's{s}_col{c}', off, (col_w * 0.5, col_w * 0.5, col_h * 0.49), off) for c, off in enumerate(col_offs)]
        for key, (ox, oy), half, column in parts:
            keys_order.append(key)
            init_pos[key] = (ox, oy, z_col)
            box = f'type="box" size="{half[0]:.4f} {half[1]:.4f} {half[2]:.4f}"'
            pos = f'pos="{ox:.4f} {oy:.4f} {z_col:.4f}"'
            if s < fail_storey:
                bodies_xml.append(f'    <body name="b_{key}" {pos}><geom {box} {STATIC}/></body>')
            elif s == fail_storey:                  # the lean side gives way further
                drop = 0.70 if column is None else (0.75 if ox * lx + oy * ly > 0.0 else 0.55)
                cut[key] = (ox, oy, z_col, col_h * drop)
                bodies_xml.append(f'    <body name="b_{key}" mocap="true" {pos}><geom {box} {CONC_CONTACT}/></body>')
            else:
                members.setdefault(s, []).append((key, column))
                aprons = ''.join(
                    f'<geom type="box" pos="{a[0]:.4f} {a[1]:.4f} {a[2]:.4f}" size="{b[0]:.4f} {b[1]:.4f} {b[2]:.4f}" '
                    f'density="{density}" {CONC_CONTACT}/>'
                    for a, b, density in (_column_aprons(w, d, col_h, column) if column else []))
                bodies_xml.append(f'    <body name="b_{key}" {pos}><freejoint name="j_{key}"/>'
                                  f'<geom {box} density="2400" {CONC_CONTACT}/>{aprons}</body>')

        # 5 jagged polygonal concrete slab shards
        for k, (cx, cy, local_pts) in enumerate(slab_shards_2d(w, d, s + 1)):
            key = f's{s}_sh{k}'
            keys_order.append(key)
            init_pos[key] = (cx, cy, z_slab)
            shard_meta[key] = (s, k, cx, cy, z_slab)
            free = '' if s < fail_storey else f'<freejoint name="j_{key}"/>'
            attrs = STATIC if s < fail_storey else f'density="2400" {CONC_CONTACT}'
            bodies_xml.append(f'    <body name="b_{key}" pos="{cx:.4f} {cy:.4f} {z_slab:.4f}">{free}'
                              f'{_wedge_geoms(key, local_pts, slab_t, attrs, assets_xml)}</body>')

    xml = f"""<mujoco model="ve_heavy_concrete_demolition">
  <option gravity="0 0 -9.81" timestep="0.00416667" integrator="implicitfast" iterations="60"/>
  <asset>
{chr(10).join(assets_xml)}
  </asset>
  <worldbody>
    <geom name="ground" type="plane" pos="0 0 {base_z:.4f}" size="80 80 0.1" {STATIC}/>
{chr(10).join(bodies_xml)}
  </worldbody>
</mujoco>"""

    model = _mj.MjModel.from_xml_string(xml)
    data = _mj.MjData(model)
    _mj.mj_forward(model, data)

    bid = {k: _mj.mj_name2id(model, _mj.mjtObj.mjOBJ_BODY, f'b_{k}') for k in keys_order}
    jid = {k: _mj.mj_name2id(model, _mj.mjtObj.mjOBJ_JOINT, f'j_{k}') for k in keys_order}
    mocap = {key: model.body_mocapid[bid[key]] for key in cut}
    joints = [j for j in jid.values() if j >= 0]

    def _release(s):
        for key, column in members[s]:
            for g in range(model.ngeom):
                if model.geom_bodyid[g] == bid[key]:
                    model.geom_contype[g], model.geom_conaffinity[g] = 2, 0
            model.body_contype[bid[key]], model.body_conaffinity[bid[key]] = 2, 0
            if column is None:
                continue
            dof = model.jnt_dofadr[jid[key]]        # perimeter columns are thrown outwards and topple
            jitter = 0.6 * _fracture_hash(s * 11 + int(key[-1]))
            out_x = math.copysign(1.2 + jitter, column[0]) + lx * 0.8
            out_y = math.copysign(1.8 - jitter, column[1]) + ly * 0.8
            data.qvel[dof + 0] += out_x
            data.qvel[dof + 1] += out_y
            data.qvel[dof + 3] += -out_y * 0.6
            data.qvel[dof + 4] += out_x * 0.6

    samples = {k: [] for k in keys_order}
    substeps = max(1, int(round((1.0 / _SIM_HZ) / model.opt.timestep)))
    t_impact = None
    prev_vz = {k: 0.0 for k in shard_meta}
    shatter_events = {}  # shard_key -> (t_break, world_pos, world_vel)

    quiet = 0
    for i in range(horizon):
        for key in keys_order:
            samples[key].append((tuple(float(v) for v in data.xpos[bid[key]]),
                                 tuple(float(v) for v in data.xquat[bid[key]])))
        quiet = quiet + 1 if all(_still(samples[k]) for k in keys_order if k not in shatter_events) else 0
        if i >= min_steps and quiet >= 6:
            break
        for key, (s_idx, *_) in shard_meta.items():
            if s_idx < fail_storey:
                continue
            px, py, pz = samples[key][-1][0]
            dof = model.jnt_dofadr[jid[key]]
            vx, vy, vz = (float(v) for v in data.qvel[dof:dof + 3])
            dropped = init_pos[key][2] - pz
            if t_impact is None and dropped > 1.2 and (vz - prev_vz[key]) > 2.2:
                t_impact = i / _SIM_HZ
            # secondary shattering: the slab slams to a stop, or reaches the rubble zone after a long drop
            if key not in shatter_events and i > 3:
                hard_slam = prev_vz[key] < -2.2 and (vz - prev_vz[key]) > 1.4 and dropped > 1.1
                low_crush = dropped > 2.2 and pz < base_z + fail_storey * storey_h + 4.4
                if hard_slam or low_crush:
                    shatter_events[key] = (i / _SIM_HZ, (px, py, max(base_z + 0.65, pz)), (vx, vy, prev_vz[key]))
            prev_vz[key] = vz
        for s in [s for s, t in release.items() if data.time >= t - 1e-6]:
            _release(s)
            del release[s]
        if i < horizon - 1:
            for _ in range(substeps):
                for key, (x, y, z, drop) in cut.items():
                    data.mocap_pos[mocap[key]] = (x, y, z - min(drop, 0.5 * 8.8 * data.time ** 2))
                _mj.mj_step(model, data)
            _settle(model, data, joints, settle_at)

    out, recorded = {}, {}
    # ------------- stage 2: slabs that shattered become rubble, settled in a second simulation
    rubble_bodies_xml, rubble_keys, rubble_spawn, radius = [], [], {}, {}
    intact_h = fail_storey * storey_h
    intact_top = base_z + intact_h
    intact_xml = (f'    <geom type="box" pos="0 0 {base_z + intact_h * 0.5:.4f}" size="{hw:.4f} {hd:.4f} '
                  f'{intact_h * 0.5:.4f}" friction="1.05 0.12 0.03" solref="0.05 1.75"/>') if fail_storey else ''

    for key, (s_idx, k_idx, cx, cy, z_slab) in shard_meta.items():
        if key not in shatter_events:
            for r in range(3):          # unshattered slabs keep their rubble children permanently hidden
                out[f'{key}_r{r}'] = {
                    'loc': [(0.0, 0.0, 0.0)] * n_frames, 'rot_x': [0.0] * n_frames,
                    'rot_y': [0.0] * n_frames, 'rot_z': [0.0] * n_frames, 'visible': [0] * n_frames,
                }
            continue
        t_brk, (ix, iy, iz), (ivx, ivy, ivz) = shatter_events[key]
        for r in range(3):
            rkey = f'{key}_r{r}'
            rubble_keys.append(rkey)
            ang = (r * 2.094395) + _fracture_hash(s_idx * 37 + k_idx * 13 + r) * 1.1
            rad = 0.55 + 0.28 * _fracture_hash((s_idx + 1) * 97 + k_idx * 17 + r * 7)
            rad_off = max(0.65 + 0.35 * _fracture_hash(s_idx * 19 + k_idx * 7 + r * 5), rad * 1.15)
            sx = ix + math.cos(ang) * rad_off
            sy = iy + math.sin(ang) * rad_off
            sz = max(base_z + 0.55, iz + (r - 1) * 0.25)
            if fail_storey and abs(sx) < hw + rad and abs(sy) < hd + rad:    # the intact storeys are solid
                if abs(sx) < hw and abs(sy) < hd:
                    sz = max(sz, intact_top + rad * 0.55 + 0.05)
                elif sz < intact_top + rad * 0.55:
                    if abs(sx) >= hw:
                        sx = math.copysign(hw + rad, sx)
                    else:
                        sy = math.copysign(hd + rad, sy)
            # heavy dead-thud crush velocity: keep rubble compact around the footprint
            vel = (max(-1.6, min(1.6, ivx * 0.25 + math.cos(ang) * 0.85)),
                   max(-1.6, min(1.6, ivy * 0.25 + math.sin(ang) * 0.85)),
                   max(-3.5, min(0.8, ivz * 0.20 + 0.3)))
            rubble_spawn[rkey] = (t_brk, (cx, cy, z_slab), (sx, sy, sz), vel)
            radius[rkey] = rad
            rubble_bodies_xml.append(
                f'    <body name="rb_{rkey}" pos="{sx:.4f} {sy:.4f} {sz:.4f}"><freejoint name="rj_{rkey}"/>'
                f'<geom type="box" size="{rad * 0.95:.4f} {rad * 0.85:.4f} {rad * 0.55:.4f}" density="2400" '
                f'friction="1.05 0.12 0.03" solref="0.05 1.75" solimp="0.88 0.96 0.01"/></body>')

    if rubble_keys:
        r_xml = f"""<mujoco model="ve_rubble_shatter">
  <option gravity="0 0 -9.81" timestep="0.00833333" integrator="implicitfast" iterations="40"/>
  <worldbody>
    <geom name="ground" type="plane" pos="0 0 {base_z:.4f}" size="80 80 0.1" friction="1.05 0.12 0.03" solref="0.05 1.75"/>
{intact_xml}
{chr(10).join(rubble_bodies_xml)}
  </worldbody>
</mujoco>"""
        rmodel = _mj.MjModel.from_xml_string(r_xml)
        rdata = _mj.MjData(rmodel)
        body = {k: _mj.mj_name2id(rmodel, _mj.mjtObj.mjOBJ_BODY, f'rb_{k}') for k in rubble_keys}
        joint = {k: _mj.mj_name2id(rmodel, _mj.mjtObj.mjOBJ_JOINT, f'rj_{k}') for k in rubble_keys}
        # park unspawned rubble far away so it cannot collide before its break time
        for idx_r, rkey in enumerate(rubble_keys):
            qadr = rmodel.jnt_qposadr[joint[rkey]]
            rdata.qpos[qadr:qadr + 3] = (200.0 + idx_r * 3.0, 200.0, base_z + 2.0)
        _mj.mj_forward(rmodel, rdata)

        recorded = {k: [] for k in rubble_keys}
        active = set()
        r_substeps = max(1, int(round((1.0 / _SIM_HZ) / rmodel.opt.timestep)))
        last_spawn = max(int(round(v[0] * _SIM_HZ)) for v in rubble_spawn.values())
        quiet = 0
        for i in range(horizon):
            for rkey in rubble_keys:
                t_brk, _, (sx, sy, sz), (svx, svy, svz) = rubble_spawn[rkey]
                if i != int(round(t_brk * _SIM_HZ)):
                    continue
                for _ in range(6):                  # lift it clear of rubble already lying there
                    if not any(math.dist((sx, sy, sz), rdata.xpos[body[o]]) < 0.75 * (radius[rkey] + radius[o])
                               for o in active):
                        break
                    sz += 0.2
                qadr, vadr = rmodel.jnt_qposadr[joint[rkey]], rmodel.jnt_dofadr[joint[rkey]]
                rdata.qpos[qadr:qadr + 7] = (sx, sy, sz, 1.0, 0.0, 0.0, 0.0)
                h1 = _fracture_hash(i * 31 + len(rkey)) * 2.0 - 1.0     # tumbling spin on fracture
                rdata.qvel[vadr:vadr + 6] = (svx, svy, svz, h1 * 2.2, -h1 * 1.8, h1 * 1.5)
                _mj.mj_forward(rmodel, rdata)
                active.add(rkey)
            for rkey in rubble_keys:
                recorded[rkey].append((tuple(float(v) for v in rdata.xpos[body[rkey]]),
                                       tuple(float(v) for v in rdata.xquat[body[rkey]])))
            quiet = quiet + 1 if all(_still(recorded[k]) for k in active) else 0
            if i >= max(min_steps, last_spawn + 6) and quiet >= 6:
                break
            if i < horizon - 1:
                for _ in range(r_substeps):
                    _mj.mj_step(rmodel, rdata)
                _settle(rmodel, rdata, [joint[k] for k in active], settle_at)

    # ------------- cue clock: the whole fall, up to the moment the last piece comes to rest
    spawn_step = {k: int(round(v[0] * _SIM_HZ)) for k, v in rubble_spawn.items()}
    rest = max([_rest_step(samples[k]) for k in keys_order if k not in shatter_events]
               + [_rest_step(recorded[k], spawn_step[k]) for k in rubble_keys] + [int(round(settle_at * _SIM_HZ))])
    sim_end = (rest + 6) / _SIM_HZ                   # a few still samples, so the cue ends on a resting pile
    speed = max(1.0, sim_end / ((n_frames - 1) / float(fps)))
    times = [min(sim_end, f / float(fps) * speed) for f in range(n_frames)]

    def _frame_at(t):                           # first cue frame that shows sim time t
        return next((f for f, ft in enumerate(times) if ft >= t - 1e-9), n_frames)

    for key in keys_order:
        out[key] = _resample(samples[key], times, init_pos[key])
        if key in shatter_events:
            f_brk = _frame_at(shatter_events[key][0])
            out[key]['visible'] = [1 if f < f_brk else 0 for f in range(n_frames)]
    for rkey in rubble_keys:
        t_brk, origin, _, _ = rubble_spawn[rkey]
        first, f_brk = spawn_step[rkey], _frame_at(t_brk)
        path = [recorded[rkey][max(i, first)] for i in range(len(recorded[rkey]))]
        track = _resample(path, times, origin)
        for f in range(min(f_brk, n_frames)):
            track['loc'][f] = (0.0, 0.0, 0.0)
            track['rot_x'][f] = track['rot_y'][f] = track['rot_z'][f] = 0.0
        track['visible'] = [0 if f < f_brk else 1 for f in range(n_frames)]
        out[rkey] = track

    impact_frame = _frame_at(0.55 if t_impact is None else t_impact)
    out.update(_build_dust(impact_frame))
    return out
