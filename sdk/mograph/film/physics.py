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
    """Two-stage heavy reinforced-concrete demolition in MuJoCo:
      Stage 1: Overdamped (zero plastic bounce, high friction) progressive pancake collapse of:
        - Central reinforced concrete core blocks (`s{s}_core`)
        - 5 thick irregular polygonal floor slab shards (`s{s}_sh{k}`)
        - 4 heavy reinforced concrete corner columns (`s{s}_col{c}`)
      Stage 2 (Secondary Impact Shattering):
        - When any falling floor slab hits the ground or lower rubble pile hard, it shatters at
          the exact impact frame (`visible: 1 -> 0`) into 3 chunky 3D concrete rubble blocks
          (`s{s}_sh{k}_r{0..2}`, `visible: 0 -> 1`) simulated in MuJoCo with heavy dead-thud friction,
          forming a dense, realistic concrete rubble mound right around the building footprint.
      Dust: 10 layered concrete dust plumes triggered progressively by floor impacts.
    """
    n_frames = max(2, int(n_frames))
    count = max(2, int(count))
    fail_storey = max(0, min(count - 2, int(fail_storey)))
    w, d = float(footprint[0]), float(footprint[1])
    hw, hd = w * 0.5, d * 0.5
    slab_t, col_w = 0.42, 0.52
    col_h = max(0.4, float(storey_h) - slab_t)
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
                u = (f - (impact_frame + delay)) / max(1.0, float(fps) * 1.9)
                if u <= 0.0:
                    locs.append((0.0, 0.0, 0.0))
                    scales.append(0.001)
                    ghosts.append(0.0)
                else:
                    eu = 1.0 - math.exp(-2.2 * u)
                    locs.append((dx * 3.8 * eu, dy * 3.8 * eu, dz * 3.4 * eu))
                    scales.append(0.25 + (3.4 + 0.4 * (idx_d % 3)) * eu)
                    g = min(0.42, u * 1.6) * (1.0 - 0.42 * min(1.0, max(0.0, (u - 0.45) / 1.6)))
                    ghosts.append(max(0.0, min(1.0, g)))
            dust_out[f'dust_{idx_d}'] = {'loc': locs, 'scale': scales, 'ghost': ghosts}
        return dust_out

    if _mj is None:          # never bake a motionless "collapse": fail loudly instead
        raise RuntimeError(NEEDS_MUJOCO)

    # ---------------- STAGE 1: Heavy Overdamped Pancake Collapse ----------------
    assets_xml = []
    bodies_xml = []
    init_pos = {}
    keys_order = []
    shard_meta = {}  # key -> (s, k, cx, cy, z_slab)

    # Heavy dead-thud concrete contact parameters (overdamped -> zero plastic bounce!)
    CONC_CONTACT = 'friction="0.98 0.08 0.02" solref="0.045 1.65" solimp="0.88 0.96 0.008"'

    for s in range(count):
        z_base = float(base_z) + s * float(storey_h)
        z_slab = z_base + float(storey_h) - slab_t * 0.5
        z_col = z_base + col_h * 0.5
        shards = slab_shards_2d(w, d, s + 1)

        # Central reinforced concrete core
        ckey = f's{s}_core'
        keys_order.append(ckey)
        init_pos[ckey] = (0.0, 0.0, z_col)
        if s < fail_storey:
            bodies_xml.append(
                f'    <body name="b_{ckey}" pos="0 0 {z_col:.4f}">'
                f'<geom type="box" size="{core_w * 0.5:.4f} {core_d * 0.5:.4f} {col_h * 0.49:.4f}" {CONC_CONTACT}/>'
                f'</body>'
            )
        else:
            # Weakened core on fail_storey crushes downward to trigger vertical pancake collapse
            cur_h = col_h * 0.30 if s == fail_storey else col_h * 0.96
            cur_z = z_base + cur_h * 0.5 if s == fail_storey else z_col
            bodies_xml.append(
                f'    <body name="b_{ckey}" pos="0 0 {cur_z:.4f}">'
                f'<freejoint name="j_{ckey}"/>'
                f'<geom type="box" size="{core_w * 0.5:.4f} {core_d * 0.5:.4f} {cur_h * 0.5:.4f}" density="2400" {CONC_CONTACT}/>'
                f'</body>'
            )

        # 5 jagged polygonal concrete slab shards
        for k, (cx, cy, local_pts) in enumerate(shards):
            key = f's{s}_sh{k}'
            keys_order.append(key)
            init_pos[key] = (cx, cy, z_slab)
            shard_meta[key] = (s, k, cx, cy, z_slab)
            verts = []
            for vx, vy in local_pts:
                verts.append(f'{vx:.4f} {vy:.4f} {-slab_t * 0.5:.4f}')
                verts.append(f'{vx:.4f} {vy:.4f} {slab_t * 0.5:.4f}')
            mname = f'm_{key}'
            assets_xml.append(f'    <mesh name="{mname}" vertex="{" ".join(verts)}"/>')
            if s < fail_storey:
                bodies_xml.append(
                    f'    <body name="b_{key}" pos="{cx:.4f} {cy:.4f} {z_slab:.4f}">'
                    f'<geom type="mesh" mesh="{mname}" {CONC_CONTACT}/>'
                    f'</body>'
                )
            else:
                bodies_xml.append(
                    f'    <body name="b_{key}" pos="{cx:.4f} {cy:.4f} {z_slab:.4f}">'
                    f'<freejoint name="j_{key}"/>'
                    f'<geom type="mesh" mesh="{mname}" density="2400" {CONC_CONTACT}/>'
                    f'</body>'
                )

        # 4 heavy corner columns
        for c, (ox, oy) in enumerate(col_offs):
            key = f's{s}_col{c}'
            keys_order.append(key)
            init_pos[key] = (ox, oy, z_col)
            if s < fail_storey:
                bodies_xml.append(
                    f'    <body name="b_{key}" pos="{ox:.4f} {oy:.4f} {z_col:.4f}">'
                    f'<geom type="box" size="{col_w * 0.5:.4f} {col_w * 0.5:.4f} {col_h * 0.49:.4f}" {CONC_CONTACT}/>'
                    f'</body>'
                )
            else:
                is_weak = (s == fail_storey and ox * lx + oy * ly > 0.0)
                cur_ch = col_h * 0.25 if is_weak else (col_h * 0.45 if s == fail_storey else col_h * 0.98)
                cur_z = z_base + cur_ch * 0.5 if s == fail_storey else z_col
                bodies_xml.append(
                    f'    <body name="b_{key}" pos="{ox:.4f} {oy:.4f} {cur_z:.4f}">'
                    f'<freejoint name="j_{key}"/>'
                    f'<geom type="box" size="{col_w * 0.5:.4f} {col_w * 0.5:.4f} {cur_ch * 0.5:.4f}" density="2400" {CONC_CONTACT}/>'
                    f'</body>'
                )

    xml = f"""<mujoco model="ve_heavy_concrete_demolition">
  <option gravity="0 0 -9.81" timestep="0.00416667" integrator="implicitfast" iterations="60"/>
  <asset>
{chr(10).join(assets_xml)}
  </asset>
  <worldbody>
    <geom name="ground" type="plane" pos="0 0 {float(base_z):.4f}" size="80 80 0.1" {CONC_CONTACT}/>
{chr(10).join(bodies_xml)}
  </worldbody>
</mujoco>"""

    model = _mj.MjModel.from_xml_string(xml)
    data = _mj.MjData(model)
    _mj.mj_forward(model, data)

    # Gentle asymmetric buckle at fail_storey (heavy vertical pancake, NOT sideways explosion!)
    for c, (ox, oy) in enumerate(col_offs):
        if ox * lx + oy * ly > 0.0:
            jid = _mj.mj_name2id(model, _mj.mjtObj.mjOBJ_JOINT, f'j_s{fail_storey}_col{c}')
            if jid >= 0:
                vadr = model.jnt_dofadr[jid]
                data.qvel[vadr + 0] = lx * 0.45
                data.qvel[vadr + 1] = ly * 0.45

    out = {k: {'loc': [], 'rot_x': [], 'rot_y': [], 'rot_z': []} for k in keys_order}
    substeps = max(1, int(round((1.0 / float(fps)) / model.opt.timestep)))
    impact_frame = None

    # Track shard vertical velocities & positions to detect high-energy concrete shattering impacts
    prev_vz = {k: 0.0 for k in shard_meta}
    shatter_events = {}  # shard_key -> (f_break, world_pos, world_vel)

    for f in range(n_frames):
        for key in keys_order:
            bid = _mj.mj_name2id(model, _mj.mjtObj.mjOBJ_BODY, f'b_{key}')
            px, py, pz = float(data.xpos[bid][0]), float(data.xpos[bid][1]), float(data.xpos[bid][2])
            ox, oy, oz = init_pos[key]
            qw_q, qx_q, qy_q, qz_q = data.xquat[bid]
            rx, ry, rz = _quat_to_euler_xyz(qw_q, qx_q, qy_q, qz_q)
            out[key]['loc'].append((px - ox, py - oy, pz - oz))
            out[key]['rot_x'].append(rx)
            out[key]['rot_y'].append(ry)
            out[key]['rot_z'].append(rz)

            if key in shard_meta:
                s_idx, k_idx, _, _, _ = shard_meta[key]
                if s_idx >= fail_storey:
                    jid = _mj.mj_name2id(model, _mj.mjtObj.mjOBJ_JOINT, f'j_{key}')
                    vz = float(data.qvel[model.jnt_dofadr[jid] + 2]) if jid >= 0 else 0.0
                    vx = float(data.qvel[model.jnt_dofadr[jid] + 0]) if jid >= 0 else 0.0
                    vy = float(data.qvel[model.jnt_dofadr[jid] + 1]) if jid >= 0 else 0.0
                    # Detect first floor impact for dust trigger
                    if impact_frame is None and (oz - pz) > 1.5 and (vz - prev_vz[key]) > 2.2:
                        impact_frame = f
                    # Secondary shattering trigger: slab dropped > 2.2m AND either slams hard (dvz > 2.8 m/s) or hits low rubble zone
                    if key not in shatter_events and f > 3:
                        dropped = oz - pz
                        hard_slam = (prev_vz[key] < -2.2 and (vz - prev_vz[key]) > 1.4 and dropped > 1.1)
                        low_crush = (dropped > 2.2 and pz < float(base_z) + 7.5)
                        if hard_slam or low_crush:
                            shatter_events[key] = (f, (px, py, max(float(base_z) + 0.65, pz)), (vx, vy, prev_vz[key]))
                    prev_vz[key] = vz
        if f < n_frames - 1:
            for _ in range(substeps):
                _mj.mj_step(model, data)

    if impact_frame is None:
        impact_frame = max(4, int(fps * 0.55))

    # ---------------- STAGE 2: Secondary Impact Shattering into Heavy 3D Concrete Rubble ----------------
    # Build a fast MuJoCo rubble-settle simulation for all shattered slab children
    rubble_bodies_xml = []
    rubble_keys = []
    rubble_spawn = {}  # rkey -> (f_break, init_parent_pos, spawn_pos, spawn_vel)

    for key, (s_idx, k_idx, cx, cy, z_slab) in shard_meta.items():
        if key in shatter_events:
            f_brk, (ix, iy, iz), (ivx, ivy, ivz) = shatter_events[key]
            # Hide parent slab from f_brk onward (seamless swap into 3 chunky rubble blocks!)
            out[key]['visible'] = [1 if f < f_brk else 0 for f in range(n_frames)]
            for r in range(3):
                rkey = f'{key}_r{r}'
                rubble_keys.append(rkey)
                ang = (r * 2.094395) + _fracture_hash(s_idx * 37 + k_idx * 13 + r) * 1.1
                rad_off = 0.65 + 0.35 * _fracture_hash(s_idx * 19 + k_idx * 7 + r * 5)
                sx = ix + math.cos(ang) * rad_off
                sy = iy + math.sin(ang) * rad_off
                sz = max(float(base_z) + 0.55, iz + (r - 1) * 0.25)
                # Heavy dead-thud crush velocity: keep rubble compact around footprint!
                svx = max(-1.6, min(1.6, ivx * 0.25 + math.cos(ang) * 0.85))
                svy = max(-1.6, min(1.6, ivy * 0.25 + math.sin(ang) * 0.85))
                svz = max(-3.5, min(0.8, ivz * 0.20 + 0.3))
                rubble_spawn[rkey] = (f_brk, (cx, cy, z_slab), (sx, sy, sz), (svx, svy, svz))
                rad = 0.55 + 0.28 * _fracture_hash((s_idx + 1) * 97 + k_idx * 17 + r * 7)
                rubble_bodies_xml.append(
                    f'    <body name="rb_{rkey}" pos="{sx:.4f} {sy:.4f} {sz:.4f}">'
                    f'<freejoint name="rj_{rkey}"/>'
                    f'<geom type="box" size="{rad * 0.95:.4f} {rad * 0.85:.4f} {rad * 0.55:.4f}" density="2400" '
                    f'friction="1.05 0.12 0.03" solref="0.05 1.75" solimp="0.88 0.96 0.01"/>'
                    f'</body>'
                )
        else:
            # Unshattered lower-storey slabs keep their 3 rubble children permanently hidden
            for r in range(3):
                rkey = f'{key}_r{r}'
                out[rkey] = {
                    'loc': [(0.0, 0.0, 0.0)] * n_frames,
                    'rot_x': [0.0] * n_frames,
                    'rot_y': [0.0] * n_frames,
                    'rot_z': [0.0] * n_frames,
                    'visible': [0] * n_frames,
                }

    if rubble_keys:
        r_xml = f"""<mujoco model="ve_rubble_shatter">
  <option gravity="0 0 -9.81" timestep="0.00833333" integrator="implicitfast" iterations="40"/>
  <worldbody>
    <geom name="ground" type="plane" pos="0 0 {float(base_z):.4f}" size="80 80 0.1" friction="1.05 0.12 0.03" solref="0.05 1.75"/>
{chr(10).join(rubble_bodies_xml)}
  </worldbody>
</mujoco>"""
        rmodel = _mj.MjModel.from_xml_string(r_xml)
        rdata = _mj.MjData(rmodel)
        _mj.mj_forward(rmodel, rdata)

        # Hold unspawned rubble high/frozen until its exact f_break, then drop with impact momentum!
        r_substeps = max(1, int(round((1.0 / float(fps)) / rmodel.opt.timestep)))
        for rkey in rubble_keys:
            out[rkey] = {'loc': [], 'rot_x': [], 'rot_y': [], 'rot_z': [], 'visible': []}

        # Park unspawned rubble below/far so they don't collide before their f_break
        for idx_r, rkey in enumerate(rubble_keys):
            jid = _mj.mj_name2id(rmodel, _mj.mjtObj.mjOBJ_JOINT, f'rj_{rkey}')
            qadr = rmodel.jnt_qposadr[jid]
            rdata.qpos[qadr + 0] = 200.0 + idx_r * 3.0
            rdata.qpos[qadr + 1] = 200.0
            rdata.qpos[qadr + 2] = float(base_z) + 2.0
        _mj.mj_forward(rmodel, rdata)

        active_rubble = set()
        for f in range(n_frames):
            # Activate rubble whose f_break == f
            for rkey in rubble_keys:
                f_brk, _, (sx, sy, sz), (svx, svy, svz) = rubble_spawn[rkey]
                if f == f_brk:
                    active_rubble.add(rkey)
                    jid = _mj.mj_name2id(rmodel, _mj.mjtObj.mjOBJ_JOINT, f'rj_{rkey}')
                    qadr = rmodel.jnt_qposadr[jid]
                    vadr = rmodel.jnt_dofadr[jid]
                    rdata.qpos[qadr + 0] = sx
                    rdata.qpos[qadr + 1] = sy
                    rdata.qpos[qadr + 2] = sz
                    rdata.qpos[qadr + 3:qadr + 7] = [1.0, 0.0, 0.0, 0.0]
                    rdata.qvel[vadr + 0] = svx
                    rdata.qvel[vadr + 1] = svy
                    rdata.qvel[vadr + 2] = svz
                    # Heavy tumbling spin on fracture
                    h1 = _fracture_hash(f * 31 + len(rkey)) * 2.0 - 1.0
                    rdata.qvel[vadr + 3] = h1 * 2.2
                    rdata.qvel[vadr + 4] = -h1 * 1.8
                    rdata.qvel[vadr + 5] = h1 * 1.5
            _mj.mj_forward(rmodel, rdata)

            for rkey in rubble_keys:
                f_brk, (ox, oy, oz), _, _ = rubble_spawn[rkey]
                if f < f_brk:
                    out[rkey]['loc'].append((0.0, 0.0, 0.0))
                    out[rkey]['rot_x'].append(0.0)
                    out[rkey]['rot_y'].append(0.0)
                    out[rkey]['rot_z'].append(0.0)
                    out[rkey]['visible'].append(0)
                else:
                    bid = _mj.mj_name2id(rmodel, _mj.mjtObj.mjOBJ_BODY, f'rb_{rkey}')
                    px, py, pz = float(rdata.xpos[bid][0]), float(rdata.xpos[bid][1]), float(rdata.xpos[bid][2])
                    qw_q, qx_q, qy_q, qz_q = rdata.xquat[bid]
                    rx, ry, rz = _quat_to_euler_xyz(qw_q, qx_q, qy_q, qz_q)
                    out[rkey]['loc'].append((px - ox, py - oy, pz - oz))
                    out[rkey]['rot_x'].append(rx)
                    out[rkey]['rot_y'].append(ry)
                    out[rkey]['rot_z'].append(rz)
                    out[rkey]['visible'].append(1)

            if f < n_frames - 1:
                for _ in range(r_substeps):
                    _mj.mj_step(rmodel, rdata)

    out.update(_build_dust(impact_frame))
    return out
