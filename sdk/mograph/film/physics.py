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


def solve_collapse(
    n_frames,
    fps=24,
    count=8,
    storey_h=3.2,
    footprint=(10.0, 10.0),
    base_z=0.0,
    lean_dir=(1.0, 0.25),
    fail_storey=1,
    impulse=6.5,
):
    """Simulate 3D rigid-body structural buckling & collapse of stacked storeys."""
    n_frames = max(2, int(n_frames))
    count = max(1, int(count))
    fail_storey = max(0, min(count - 1, int(fail_storey)))
    if _mj is None:
        return _solve_collapse_fallback(n_frames, fps, count, storey_h, lean_dir, fail_storey)

    w, d = float(footprint[0]), float(footprint[1])
    hx, hy, hz = w * 0.5, d * 0.5, float(storey_h) * 0.5
    lx, ly = float(lean_dir[0]), float(lean_dir[1])
    norm = math.hypot(lx, ly) or 1.0
    lx, ly = lx / norm, ly / norm

    bodies_xml = []
    init_z = []
    for i in range(count):
        zc = float(base_z) + (i + 0.5) * float(storey_h)
        init_z.append(zc)
        ex = lx * 0.14 * max(0, i - fail_storey) if i >= fail_storey else 0.0
        ey = ly * 0.14 * max(0, i - fail_storey) if i >= fail_storey else 0.0
        bodies_xml.append(
            f'    <body name="s_{i}" pos="{ex:.4f} {ey:.4f} {zc:.4f}">'
            f'<freejoint name="j_{i}"/>'
            f'<geom type="box" size="{hx:.4f} {hy:.4f} {hz * 0.985:.4f}" density="450" '
            f'friction="0.65 0.02 0.01" solref="0.02 0.85"/>'
            f'</body>'
        )

    xml = f"""<mujoco model="ve_collapse">
  <option gravity="0 0 -9.81" timestep="0.00416667" integrator="implicitfast" iterations="40"/>
  <worldbody>
    <geom name="ground" type="plane" pos="0 0 {float(base_z):.4f}" size="120 120 1" friction="0.85 0.02 0.01"/>
{chr(10).join(bodies_xml)}
  </worldbody>
</mujoco>"""

    model = _mj.MjModel.from_xml_string(xml)
    data = _mj.MjData(model)
    _mj.mj_forward(model, data)

    for i in range(fail_storey, count):
        j_id = _mj.mj_name2id(model, _mj.mjtObj.mjOBJ_JOINT, f'j_{i}')
        dof = model.jnt_dofadr[j_id]
        frac = (i - fail_storey + 1) / float(max(1, count - fail_storey))
        data.qvel[dof + 0] = lx * float(impulse) * (0.35 + 0.9 * frac)
        data.qvel[dof + 1] = ly * float(impulse) * (0.35 + 0.9 * frac)
        data.qvel[dof + 3] = -ly * 0.42 * frac
        data.qvel[dof + 4] = lx * 0.42 * frac
        data.qvel[dof + 5] = 0.18 * ((i % 2) * 2 - 1) * frac

    substeps = max(1, int(round((1.0 / float(fps)) / model.opt.timestep)))
    out = {i: {'loc': [], 'rot_x': [], 'rot_y': [], 'rot_z': []} for i in range(count)}
    body_ids = [_mj.mj_name2id(model, _mj.mjtObj.mjOBJ_BODY, f's_{i}') for i in range(count)]

    for f in range(n_frames):
        for i, bid in enumerate(body_ids):
            pos = data.xpos[bid]
            quat = data.xquat[bid]
            rx, ry, rz = _quat_to_euler_xyz(quat[0], quat[1], quat[2], quat[3])
            out[i]['loc'].append((float(pos[0]), float(pos[1]), float(pos[2] - init_z[i])))
            out[i]['rot_x'].append(rx)
            out[i]['rot_y'].append(ry)
            out[i]['rot_z'].append(rz)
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
    lean_dir=(1.0, 0.25),
):
    """Simulate authentic building demolition in MuJoCo:
      - 5 irregular jagged polygonal concrete slab shards per storey (exact convex mesh collision)
      - 4 independent slender structural corner columns per storey (buckle, snap & tumble)
      - 6 concrete dust cloud plumes triggered by floor-slab impacts (scale, loc, ghost)

    Returns dict keyed by sub-node suffix:
      - `f's{s}_sh{k}'`  -> {'loc': [...], 'rot_x': [...], 'rot_y': [...], 'rot_z': [...]}
      - `f's{s}_col{c}'` -> {'loc': [...], 'rot_x': [...], 'rot_y': [...], 'rot_z': [...]}
      - `f'dust_{d}'`    -> {'loc': [...], 'scale': [...], 'ghost': [...]}
    """
    n_frames = max(2, int(n_frames))
    count = max(2, int(count))
    fail_storey = max(0, min(count - 2, int(fail_storey)))
    w, d = float(footprint[0]), float(footprint[1])
    hw, hd = w * 0.5, d * 0.5
    slab_t, col_w = 0.36, 0.44
    col_h = max(0.4, float(storey_h) - slab_t)
    col_offs = [
        (-hw + col_w * 0.65, -hd + col_w * 0.65),
        ( hw - col_w * 0.65, -hd + col_w * 0.65),
        (-hw + col_w * 0.65,  hd - col_w * 0.65),
        ( hw - col_w * 0.65,  hd - col_w * 0.65),
    ]
    lx, ly = float(lean_dir[0]), float(lean_dir[1])
    norm = math.hypot(lx, ly) or 1.0
    lx, ly = lx / norm, ly / norm

    # Helper to build dust plume tracks given impact frame
    def _build_dust(impact_frame):
        dust_out = {}
        dirs = [
            ( 0.85, -0.50, 0.35),
            ( 1.00,  0.40, 0.45),
            (-0.35,  0.90, 0.40),
            (-0.80, -0.55, 0.30),
            ( 0.25,  0.15, 0.70),
            ( 1.15,  0.05, 0.35),
        ]
        for idx_d, (dx, dy, dz) in enumerate(dirs):
            delay = int(idx_d * 2)
            locs, scales, ghosts = [], [], []
            for f in range(n_frames):
                u = (f - (impact_frame + delay)) / max(1.0, float(fps) * 1.6)
                if u <= 0.0:
                    locs.append((0.0, 0.0, 0.0))
                    scales.append(0.001)
                    ghosts.append(0.0)
                else:
                    eu = 1.0 - math.exp(-2.6 * u)
                    locs.append((dx * 4.2 * eu, dy * 4.2 * eu, dz * 3.8 * eu))
                    scales.append(0.15 + (3.2 + 0.35 * (idx_d % 3)) * eu)
                    # Rapid billow up to 0.72 opacity, then gentle settle to 0.36
                    g = min(0.34, u * 1.4) * (1.0 - 0.48 * min(1.0, max(0.0, (u - 0.35) / 1.4)))
                    ghosts.append(max(0.0, min(1.0, g)))
            dust_out[f'dust_{idx_d}'] = {'loc': locs, 'scale': scales, 'ghost': ghosts}
        return dust_out

    if _mj is None:
        out = {}
        for s in range(count):
            shards = slab_shards_2d(w, d, s + 1)
            for k, (cx, cy, _) in enumerate(shards):
                key = f's{s}_sh{k}'
                out[key] = {'loc': [], 'rot_x': [], 'rot_y': [], 'rot_z': []}
                for f in range(n_frames):
                    t = f / float(fps)
                    if s < fail_storey:
                        out[key]['loc'].append((0.0, 0.0, 0.0))
                        out[key]['rot_x'].append(0.0); out[key]['rot_y'].append(0.0); out[key]['rot_z'].append(0.0)
                    else:
                        te = max(0.0, t - 0.05 * (s - fail_storey))
                        out[key]['loc'].append((cx * 0.35 * te * te + lx * 1.4 * te * te, cy * 0.35 * te * te, -min(s * storey_h, 0.5 * 9.81 * te * te)))
                        out[key]['rot_x'].append(cy * 0.25 * te * te); out[key]['rot_y'].append(cx * 0.25 * te * te); out[key]['rot_z'].append(0.2 * te * te)
            for c, (ox, oy) in enumerate(col_offs):
                key = f's{s}_col{c}'
                out[key] = {'loc': [], 'rot_x': [], 'rot_y': [], 'rot_z': []}
                for f in range(n_frames):
                    t = f / float(fps)
                    if s < fail_storey:
                        out[key]['loc'].append((0.0, 0.0, 0.0))
                        out[key]['rot_x'].append(0.0); out[key]['rot_y'].append(0.0); out[key]['rot_z'].append(0.0)
                    else:
                        te = max(0.0, t - 0.04 * (s - fail_storey))
                        out[key]['loc'].append((ox * 0.5 * te * te, oy * 0.5 * te * te, -min(s * storey_h, 0.5 * 9.81 * te * te)))
                        out[key]['rot_x'].append(oy * 0.4 * te * te); out[key]['rot_y'].append(-ox * 0.4 * te * te); out[key]['rot_z'].append(0.3 * te * te)
        out.update(_build_dust(int(fps * 0.7)))
        return out

    assets_xml = []
    bodies_xml = []
    init_pos = {}
    keys_order = []

    for s in range(count):
        z_base = float(base_z) + s * float(storey_h)
        z_slab = z_base + float(storey_h) - slab_t * 0.5
        z_col = z_base + col_h * 0.5
        shards = slab_shards_2d(w, d, s + 1)

        # 5 jagged convex polygonal slab shards
        for k, (cx, cy, local_pts) in enumerate(shards):
            key = f's{s}_sh{k}'
            keys_order.append(key)
            init_pos[key] = (cx, cy, z_slab)
            # Build 3D prism vertices for MuJoCo convex hull mesh
            verts = []
            for vx, vy in local_pts:
                verts.append(f'{vx:.4f} {vy:.4f} {-slab_t * 0.5:.4f}')
                verts.append(f'{vx:.4f} {vy:.4f} {slab_t * 0.5:.4f}')
            mname = f'm_{key}'
            assets_xml.append(f'    <mesh name="{mname}" vertex="{" ".join(verts)}"/>')
            if s < fail_storey:
                bodies_xml.append(
                    f'    <body name="b_{key}" pos="{cx:.4f} {cy:.4f} {z_slab:.4f}">'
                    f'<geom type="mesh" mesh="{mname}" friction="0.85 0.02 0.01"/>'
                    f'</body>'
                )
            else:
                bodies_xml.append(
                    f'    <body name="b_{key}" pos="{cx:.4f} {cy:.4f} {z_slab:.4f}">'
                    f'<freejoint name="j_{key}"/>'
                    f'<geom type="mesh" mesh="{mname}" density="2400" '
                    f'friction="0.62 0.02 0.01" solref="0.016 0.85"/>'
                    f'</body>'
                )

        # 4 slender structural corner columns
        for c, (ox, oy) in enumerate(col_offs):
            key = f's{s}_col{c}'
            keys_order.append(key)
            init_pos[key] = (ox, oy, z_col)
            if s < fail_storey:
                bodies_xml.append(
                    f'    <body name="b_{key}" pos="{ox:.4f} {oy:.4f} {z_col:.4f}">'
                    f'<geom type="box" size="{col_w * 0.5:.4f} {col_w * 0.5:.4f} {col_h * 0.5:.4f}" friction="0.85 0.02 0.01"/>'
                    f'</body>'
                )
            else:
                # Weak-side columns on fail_storey lose load capacity (shortened by 65% + slight outward tilt) -> natural eccentric buckling!
                is_weak = (s == fail_storey and ox * lx + oy * ly > 0.0)
                cur_ch = col_h * 0.35 if is_weak else col_h * 0.99
                cur_z = z_base + cur_ch * 0.5 if is_weak else z_col
                bodies_xml.append(
                    f'    <body name="b_{key}" pos="{ox:.4f} {oy:.4f} {cur_z:.4f}">'
                    f'<freejoint name="j_{key}"/>'
                    f'<geom type="box" size="{col_w * 0.5:.4f} {col_w * 0.5:.4f} {cur_ch * 0.5:.4f}" density="2400" '
                    f'friction="0.58 0.02 0.01" solref="0.016 0.85"/>'
                    f'</body>'
                )

    xml = f"""<mujoco model="ve_jagged_fracture_collapse">
  <option gravity="0 0 -9.81" timestep="0.00416667" integrator="implicitfast" iterations="50"/>
  <asset>
{chr(10).join(assets_xml)}
  </asset>
  <worldbody>
    <geom name="ground" type="plane" pos="0 0 {float(base_z):.4f}" size="80 80 0.1" friction="0.80 0.03 0.01" solref="0.018 0.85"/>
{chr(10).join(bodies_xml)}
  </worldbody>
</mujoco>"""

    model = _mj.MjModel.from_xml_string(xml)
    data = _mj.MjData(model)
    _mj.mj_forward(model, data)

    # Zero initial velocity (pure gravity collapse from rest!), tiny radial kick ONLY on weak-side buckling columns at fail_storey
    for c, (ox, oy) in enumerate(col_offs):
        if ox * lx + oy * ly > 0.0:
            jid = _mj.mj_name2id(model, _mj.mjtObj.mjOBJ_JOINT, f'j_s{fail_storey}_col{c}')
            if jid >= 0:
                vadr = model.jnt_dofadr[jid]
                data.qvel[vadr + 0] = lx * 1.4
                data.qvel[vadr + 1] = ly * 1.4

    out = {k: {'loc': [], 'rot_x': [], 'rot_y': [], 'rot_z': []} for k in keys_order}
    substeps = max(1, int(round((1.0 / float(fps)) / model.opt.timestep)))
    impact_frame = None

    for f in range(n_frames):
        for key in keys_order:
            bid = _mj.mj_name2id(model, _mj.mjtObj.mjOBJ_BODY, f'b_{key}')
            px, py, pz = data.xpos[bid]
            ox, oy, oz = init_pos[key]
            qw_q, qx_q, qy_q, qz_q = data.xquat[bid]
            rx, ry, rz = _quat_to_euler_xyz(qw_q, qx_q, qy_q, qz_q)
            out[key]['loc'].append((float(px - ox), float(py - oy), float(pz - oz)))
            out[key]['rot_x'].append(rx)
            out[key]['rot_y'].append(ry)
            out[key]['rot_z'].append(rz)
            # Detect first significant concrete slab impact near ground/base to trigger dust plumes
            if impact_frame is None and '_sh' in key and not key.startswith(f's0_'):
                if pz < float(base_z) + float(storey_h) * 1.15 and (oz - pz) > 1.2:
                    impact_frame = f
        if f < n_frames - 1:
            for _ in range(substeps):
                _mj.mj_step(model, data)

    if impact_frame is None:
        impact_frame = max(4, int(fps * 0.65))
    out.update(_build_dust(impact_frame))
    return out
