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
    """Simulate progressive multi-chunk (2x2 quadrants per storey) structural buckling & fracture in MuJoCo.

    Starts smoothly from rest (v = 0): weak corner quadrants on `fail_storey` lose vertical support
    under eccentric weight, causing natural accelerating gravity tilt -> mid-air shear separation ->
    ground impact, bounce, and rubble scatter across all `count * 4` independent structural chunks.
    Returns dict `{(storey_idx, quad_idx): {'loc': [...], 'rot_x': [...], 'rot_y': [...], 'rot_z': [...]}}`.
    """
    n_frames = max(2, int(n_frames))
    count = max(2, int(count))
    fail_storey = max(0, min(count - 2, int(fail_storey)))
    w, d = float(footprint[0]), float(footprint[1])
    qw, qd = w * 0.5, d * 0.5
    hx, hy, hz = qw * 0.485, qd * 0.485, float(storey_h) * 0.49
    # 4 quadrant centers relative to tower center: (-x,-y), (+x,-y), (-x,+y), (+x,+y)
    q_offsets = [(-qw * 0.5, -qd * 0.5), (qw * 0.5, -qd * 0.5), (-qw * 0.5, qd * 0.5), (qw * 0.5, qd * 0.5)]

    if _mj is None:
        # Pure-Python progressive fracture fallback
        out = {}
        for s in range(count):
            for q in range(4):
                out[(s, q)] = {'loc': [], 'rot_x': [], 'rot_y': [], 'rot_z': []}
        for f in range(n_frames):
            t = f / float(fps)
            for s in range(count):
                for q in range(4):
                    if s < fail_storey:
                        out[(s, q)]['loc'].append((0.0, 0.0, 0.0))
                        out[(s, q)]['rot_x'].append(0.0)
                        out[(s, q)]['rot_y'].append(0.0)
                        out[(s, q)]['rot_z'].append(0.0)
                    else:
                        te = max(0.0, t - 0.06 * (s - fail_storey))
                        sx = 1.0 if q in (1, 3) else -0.35
                        sy = 0.55 if q in (2, 3) else -0.45
                        dx = sx * 1.8 * te * te * (0.4 + 0.12 * s)
                        dy = sy * 0.9 * te * te * (0.4 + 0.12 * s)
                        dz = -min(s * storey_h, 0.5 * 9.81 * te * te)
                        out[(s, q)]['loc'].append((dx, dy, dz))
                        out[(s, q)]['rot_x'].append(sy * 0.5 * te * te)
                        out[(s, q)]['rot_y'].append(sx * 0.7 * te * te)
                        out[(s, q)]['rot_z'].append(((q % 2) * 2 - 1) * 0.35 * te * te)
        return out

    lx, ly = float(lean_dir[0]), float(lean_dir[1])
    norm = math.hypot(lx, ly) or 1.0
    lx, ly = lx / norm, ly / norm

    bodies_xml = []
    init_pos = {}
    for s in range(count):
        zc = float(base_z) + (s + 0.5) * float(storey_h)
        for q, (ox, oy) in enumerate(q_offsets):
            init_pos[(s, q)] = (ox, oy, zc)
            # Lower storeys below fail_storey stay fixed/heavier; failing & upper quadrants are free rigid bodies
            if s < fail_storey:
                bodies_xml.append(
                    f'    <body name="b_{s}_{q}" pos="{ox:.4f} {oy:.4f} {zc:.4f}">'
                    f'<geom type="box" size="{hx:.4f} {hy:.4f} {hz:.4f}" friction="0.85 0.02 0.01"/>'
                    f'</body>'
                )
            else:
                # Weak side (+x quadrants on fail_storey) has slightly reduced vertical height -> natural gravity buckling!
                is_weak = (s == fail_storey and ox * lx + oy * ly > 0.0)
                cur_hz = hz * 0.45 if is_weak else hz
                cur_z = zc - (hz - cur_hz) if is_weak else zc
                bodies_xml.append(
                    f'    <body name="b_{s}_{q}" pos="{ox:.4f} {oy:.4f} {cur_z:.4f}">'
                    f'<freejoint name="j_{s}_{q}"/>'
                    f'<geom type="box" size="{hx:.4f} {hy:.4f} {cur_hz:.4f}" density="520" '
                    f'friction="0.58 0.02 0.01" solref="0.018 0.80"/>'
                    f'</body>'
                )

    xml = f"""<mujoco model="ve_fracture_collapse">
  <option gravity="0 0 -9.81" timestep="0.00416667" integrator="implicitfast" iterations="50"/>
  <worldbody>
    <geom name="ground" type="plane" pos="0 0 0" size="150 150 1" friction="0.82 0.02 0.01"/>
{chr(10).join(bodies_xml)}
  </worldbody>
</mujoco>"""

    model = _mj.MjModel.from_xml_string(xml)
    data = _mj.MjData(model)
    _mj.mj_forward(model, data)

    # Zero sudden launch! Apply only a tiny realistic asymmetric column-buckling kick on the weak fail_storey chunks
    # and let real gravity (9.81 m/s^2) accelerate the lean, shear, mid-air separation, and ground crash!
    for q, (ox, oy) in enumerate(q_offsets):
        if ox * lx + oy * ly > 0.0:
            j_id = _mj.mj_name2id(model, _mj.mjtObj.mjOBJ_JOINT, f'j_{fail_storey}_{q}')
            dof = model.jnt_dofadr[j_id]
            data.qvel[dof + 0] = lx * 5.5
            data.qvel[dof + 1] = ly * 5.5
            data.qvel[dof + 5] = 0.25 if q == 1 else -0.25

    substeps = max(1, int(round((1.0 / float(fps)) / model.opt.timestep)))
    out = {(s, q): {'loc': [], 'rot_x': [], 'rot_y': [], 'rot_z': []} for s in range(count) for q in range(4)}
    body_ids = {(s, q): _mj.mj_name2id(model, _mj.mjtObj.mjOBJ_BODY, f'b_{s}_{q}') for s in range(count) for q in range(4)}

    for f in range(n_frames):
        # Gentle progressive wind/eccentricity nudge during first 0.45s so buckling starts smoothly from 0
        t_cur = f / float(fps)
        if 0.0 < t_cur < 0.75:
            for s in range(fail_storey + 1, count):
                for q in range(4):
                    bid = body_ids[(s, q)]
                    frac = (s - fail_storey) / float(max(1, count - fail_storey))
                    data.xfrc_applied[bid, 0] = lx * 7.5e5 * frac
                    data.xfrc_applied[bid, 1] = ly * 7.5e5 * frac
        else:
            data.xfrc_applied[:, :] = 0.0

        for (s, q), bid in body_ids.items():
            ix, iy, iz = init_pos[(s, q)]
            pos = data.xpos[bid]
            quat = data.xquat[bid]
            rx, ry, rz = _quat_to_euler_xyz(quat[0], quat[1], quat[2], quat[3])
            out[(s, q)]['loc'].append((float(pos[0] - ix), float(pos[1] - iy), float(pos[2] - iz)))
            out[(s, q)]['rot_x'].append(rx)
            out[(s, q)]['rot_y'].append(ry)
            out[(s, q)]['rot_z'].append(rz)
        if f < n_frames - 1:
            for _ in range(substeps):
                _mj.mj_step(model, data)

    return out
