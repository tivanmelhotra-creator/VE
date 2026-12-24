"""Deterministic engineering physics solvers baked at compile time for Three.js + Blender parity.

Two core solvers:
1. `solve_tmd_system`: Coupled 2-DOF building + Tuned Mass Damper (TMD) ODE solver (RK4, Den Hartog
   tuning) producing physically accurate building cantilever sway and anti-phase pendulum angles.
2. `solve_collapse`: 3D multi-body structural buckling & collapse powered by MuJoCo (when installed)
   with a deterministic pure-Python gravity/topple fallback so builds never fail without MuJoCo.
"""
import math

try:
    import mujoco as _mj
except Exception:
    _mj = None


def _quat_to_euler_xyz(qw, qx, qy, qz):
    """Convert unit quaternion (w, x, y, z) to intrinsic XYZ (= Three.js ZYX) Euler angles (rx, ry, rz)."""
    # Roll (X)
    sinr_cosp = 2.0 * (qw * qx + qy * qz)
    cosr_cosp = 1.0 - 2.0 * (qx * qx + qy * qy)
    rx = math.atan2(sinr_cosp, cosr_cosp)
    # Pitch (Y)
    sinp = 2.0 * (qw * qy - qz * qx)
    ry = math.copysign(math.pi / 2.0, sinp) if abs(sinp) >= 1.0 else math.asin(sinp)
    # Yaw (Z)
    siny_cosp = 2.0 * (qw * qz + qx * qy)
    cosy_cosp = 1.0 - 2.0 * (qy * qy + qz * qz)
    rz = math.atan2(siny_cosp, cosy_cosp)
    return (rx, ry, rz)


def solve_tmd_system(
    n_frames,
    fps=24,
    amp=1.25,
    freq=0.58,
    mass_ratio=0.06,
    damping=0.14,
    pendulum_len=4.8,
    gust_dur=1.4,
    max_angle_deg=22.0,
):
    """Solve coupled 2-DOF skyscraper + Tuned Mass Damper response under a lateral wind gust.

    Returns dict with per-frame lists of length `n_frames`:
      - `building_disp`: lateral top-of-building displacement in meters
      - `pendulum_angle`: relative pendulum swing angle theta(t) in radians (anti-phase to sway)
      - `wind_force`: normalized wind gust envelope [0..1]
    """
    n_frames = max(2, int(n_frames))
    mu = max(0.01, min(0.25, float(mass_ratio)))
    ws = 2.0 * math.pi * max(0.15, float(freq))
    zs = 0.022  # realistic ~2.2% structural damping for tall steel/RC tower
    # Optimal Den Hartog TMD tuning
    wd = ws / (1.0 + mu)
    zd = max(0.04, min(0.45, float(damping)))
    L = max(1.0, float(pendulum_len))
    max_rad = math.radians(max(5.0, min(35.0, float(max_angle_deg))))

    # State vector: [xs, vs, xr, vr] where xr = xd - xs (damper displacement relative to building)
    def wind_f(t):
        if t < 0.0:
            return 0.0
        # Smooth wind gust + slight harmonic vortex shedding so the viewer sees sway -> anti-phase damping
        env = math.sin(math.pi * min(1.0, t / max(0.2, gust_dur))) if t <= gust_dur else 0.0
        vortex = 0.35 * math.sin(ws * t) * math.exp(-0.55 * t)
        return env * env + max(0.0, vortex) * (1.0 if t <= gust_dur * 1.25 else 0.0)

    def deriv(t, s):
        xs, vs, xr, vr = s
        f_ext = wind_f(t) * (ws * ws)
        # TMD acceleration relative to ground: a_d = -2*zd*wd*vr - wd^2*xr
        a_d_abs = -2.0 * zd * wd * vr - (wd * wd) * xr
        # Building acceleration: a_s = f_ext - 2*zs*ws*vs - ws^2*xs - mu * a_d_abs
        a_s = f_ext - 2.0 * zs * ws * vs - (ws * ws) * xs - mu * a_d_abs
        a_r = a_d_abs - a_s
        return (vs, a_s, vr, a_r)

    substeps = 8
    dt = 1.0 / (float(fps) * substeps)
    state = [0.0, 0.0, 0.0, 0.0]
    raw_xs = []
    raw_xr = []
    wind_env = []
    for f in range(n_frames):
        t0 = f / float(fps)
        raw_xs.append(state[0])
        raw_xr.append(state[2])
        wind_env.append(wind_f(t0))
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

    peak_xs = max((abs(v) for v in raw_xs), default=1.0) or 1.0
    scale = float(amp) / peak_xs
    building_disp = [v * scale for v in raw_xs]
    # Pendulum angle relative to the vertical tower axis:
    # When xr > 0 (mass lags to +x relative to frame), rotating pendulum around +Y by -theta moves bottom (+z -> -z) to +x.
    # Specifically, for a pendulum hanging along -Z from pivot:
    # R_y(theta) * (0, 0, -L) = (-L*sin(theta), 0, -L*cos(theta)), so to displace bottom by +xr along +X, theta = -atan2(xr, L).
    pendulum_angle = []
    for xr in raw_xr:
        xr_m = xr * scale * 1.45  # slight visual amplification of relative swing while keeping exact phase
        ang = -math.atan2(xr_m, L)
        pendulum_angle.append(max(-max_rad, min(max_rad, ang)))

    return {
        'building_disp': building_disp,
        'pendulum_angle': pendulum_angle,
        'wind_force': wind_env,
    }


def _solve_collapse_fallback(n_frames, fps, count, storey_h, lean_dir, fail_storey):
    """Deterministic pure-Python gravity/topple fallback when MuJoCo is unavailable."""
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
            # Accelerating buckle & fall under gravity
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
    """Simulate 3D rigid-body structural buckling & collapse of stacked storeys.

    Uses Google DeepMind's MuJoCo when installed; falls back cleanly to deterministic kinematics.
    Returns dict `{storey_idx: {'loc': [...], 'rot_x': [...], 'rot_y': [...], 'rot_z': [...]}}`.
    """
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
        # Slight eccentric offset on/above fail_storey triggers natural progressive buckling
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

    # Apply initial lateral buckling velocity + tipping angular velocity at & above fail_storey
    for i in range(fail_storey, count):
        j_id = _mj.mj_name2id(model, _mj.mjtObj.mjOBJ_JOINT, f'j_{i}')
        dof = model.jnt_dofadr[j_id]
        frac = (i - fail_storey + 1) / float(max(1, count - fail_storey))
        # Lateral velocity & pitch-over angular rate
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
