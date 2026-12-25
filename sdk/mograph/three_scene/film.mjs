/**
 * VE Three.js compiled-film adapter.
 *
 * Reads the exact same `film.compiled.json` produced by `python3 -m mograph.film compile`.
 * - World coordinates: one root group with `rotation.x = -Math.PI / 2` (Blender Z-up -> Three Y-up).
 * - Camera poses: read numerically from `render.camera_yup` (converted by `camera.pose_yup`).
 * - Projection: `fov = 2 * atan(18 / lens)` with vertical shift via `camera.setViewOffset`.
 * - Evaluates `cues.merged` + `chain` across all 8 channels (`visible`, `ghost`, `blink`, `loc`,
 *   `rot_z`, `scale`, `grow`, `sag`) identically to Python/Blender.
 */

const SENSOR_H = 36.0;
const CHANNELS = ['visible', 'ghost', 'blink', 'loc', 'rot_x', 'rot_y', 'rot_z', 'scale', 'grow', 'sag'];

export function projectPoint(poseYup, lens, shiftY, w, h, worldZUp) {
  const [lx, ly, lz, qw, qx, qy, qz] = poseYup;
  const px = worldZUp[0];
  const py = worldZUp[2];
  const pz = -worldZUp[1];

  const dx = px - lx;
  const dy = py - ly;
  const dz = pz - lz;

  const qn = Math.hypot(qw, qx, qy, qz) || 1;
  const ix = -qx / qn, iy = -qy / qn, iz = -qz / qn, iw = qw / qn;
  const tx = 2 * (iy * dz - iz * dy);
  const ty = 2 * (iz * dx - ix * dz);
  const tz = 2 * (ix * dy - iy * dx);
  const cx = dx + iw * tx + (iy * tz - iz * ty);
  const cy = dy + iw * ty + (iz * tx - ix * tz);
  const cz = dz + iw * tz + (ix * ty - iy * tx);

  const depth = -cz;
  const z = Math.abs(depth) > 1e-9 ? depth : 1e-9;
  const aspect = w / h;
  const tanHalfFov = (SENSOR_H / 2) / lens;

  const ndcX = cx / (z * tanHalfFov * aspect);
  const ndcY = cy / (z * tanHalfFov) - 2 * shiftY;

  return {
    x: (ndcX * 0.5 + 0.5) * w,
    y: (0.5 - ndcY * 0.5) * h,
    depth,
  };
}

export const BLOCK_MAP = Object.freeze({
  rc_building: 'building',
  rebar_cage: 'rebarCage',
  steel_jacket: 'steelJacket',
  glazing_head: 'glazingHeadDetail',
  map_pin: 'floatingPin',
  arc_ribbon: 'offsetArcRibbon',
  force_arrow: 'elevatedFlow',
  x_brace: 'bracing',
  wall_opening: 'wall',
  penthouse: 'building',
  anchor_bars: 'rebarBlock',
  moment_ring: 'offsetArcRibbon',
  plinth: 'box',
  ground: 'checkerFloor',
});

export function chain(node) {
  const parts = String(node).split('.');
  const out = [];
  for (let i = 1; i <= parts.length; i++) out.push(parts.slice(0, i).join('.'));
  return out;
}

/**
 * Sample a sparse keyframe array `[[frame, value], ...]` matching Python `cues.dense()`.
 */
export function sampleSparse(keys, f, fallback) {
  if (!keys || !keys.length) return fallback;
  if (f <= keys[0][0]) return keys[0][1];
  const last = keys[keys.length - 1];
  if (f >= last[0]) return last[1];
  for (let i = 0; i < keys.length - 1; i++) {
    const [f0, v0] = keys[i];
    const [f1, v1] = keys[i + 1];
    if (f >= f0 && f <= f1) {
      if (f === f1) return v1;
      if (f === f0) return v0;
      if (f1 - f0 === 1) return v0;
      // cues.dense holds va for f0 <= f < f1 and steps to vb at f1
      return v0;
    }
  }
  return last[1];
}

/**
 * Evaluate merged channel values at frame `f` for an object registered under `tags`,
 * matching Python `cues.merged(channels, tags, total)` numerically.
 */
export function evaluateMerged(channels, tags, f) {
  const sources = [];
  const seen = new Set();
  for (const tag of tags || []) {
    for (const name of chain(tag)) {
      for (const key of [name, `!${name}`]) {
        const src = channels && channels[key];
        if (src && !seen.has(src)) {
          seen.add(src);
          sources.push(src);
        }
      }
    }
  }
  const out = {};
  for (const ch of CHANNELS) {
    const vals = [];
    for (const s of sources) {
      if (s[ch]) vals.push(sampleSparse(s[ch], f, null));
    }
    if (!vals.length) continue;
    if (vals.length === 1) {
      out[ch] = vals[0];
      continue;
    }
    if (ch === 'visible' || ch === 'grow') out[ch] = Math.min(...vals);
    else if (ch === 'ghost' || ch === 'blink' || ch === 'sag') out[ch] = Math.max(...vals);
    else if (ch === 'scale') out[ch] = vals.reduce((a, b) => a * b, 1);
    else if (ch === 'rot_x' || ch === 'rot_y' || ch === 'rot_z') out[ch] = vals.reduce((a, b) => a + b, 0);
    else if (ch === 'loc') {
      out[ch] = [
        vals.reduce((a, v) => a + v[0], 0),
        vals.reduce((a, v) => a + v[1], 0),
        vals.reduce((a, v) => a + v[2], 0),
      ];
    }
  }
  return out;
}

/**
 * Record the pose the channels animate from. Three's 'ZYX' order equals Blender's XYZ euler,
 * so rot_z spins about the parent's Z even on tilted objects (GLB parts, struts).
 */
export function rememberBasePose(obj) {
  obj.rotation.reorder('ZYX');
  obj.userData.veBasePos = obj.position.clone();
  obj.userData.veBaseRotX = obj.rotation.x;
  obj.userData.veBaseRotY = obj.rotation.y;
  obj.userData.veBaseRotZ = obj.rotation.z;
  obj.userData.veBaseScale = obj.scale.clone();
}

// kept outside userData, which three deep-copies through JSON
const PAINT_TARGETS = new WeakMap(); // registered object -> meshes its ghost / blink paints
const BASE_LOOK = new WeakMap(); // material -> its look before any cue touched it

/** The object itself plus the descendants that are not registered on their own (a Group paints its meshes). */
function paintTargets(obj) {
  let out = PAINT_TARGETS.get(obj);
  if (!out) {
    out = [];
    const walk = (node) => {
      if (node.material) out.push(node);
      for (const child of node.children || []) if (!child.userData?.veTags) walk(child);
    };
    walk(obj);
    PAINT_TARGETS.set(obj, out);
  }
  return out;
}

function baseLook(m, ud, own) {
  let base = BASE_LOOK.get(m);
  if (!base) {
    const transparent = own && ud.veBaseTransparent !== undefined ? Boolean(ud.veBaseTransparent) : m.transparent;
    const emissive = (own && ud.veBaseEmissive) || m.emissive;
    base = {
      transparent,
      opacity: (own ? ud.veBaseOpacity : undefined) ?? m.opacity,
      depthWrite: own ? !transparent : m.depthWrite,
      emissive: m.emissive && emissive ? emissive.clone() : null,
      emissiveIntensity: (own ? ud.veBaseEmissiveIntensity : undefined) ?? m.emissiveIntensity,
    };
    BASE_LOOK.set(m, base);
  }
  return base;
}

/**
 * Apply all 8 evaluated channels to a single Three.js Object3D / Mesh.
 */
export function applyChannelsToObject(T, obj, vals, pivots = {}, valuesOf = null) {
  const ud = obj.userData || {};
  const vis = vals.visible !== undefined ? vals.visible : 1;
  const ghost = vals.ghost !== undefined ? vals.ghost : 0;
  const blink = vals.blink !== undefined ? vals.blink : 0;
  const loc = vals.loc !== undefined ? vals.loc : [0, 0, 0];
  const rx = vals.rot_x !== undefined ? vals.rot_x : 0;
  const ry = vals.rot_y !== undefined ? vals.rot_y : 0;
  const rad = vals.rot_z !== undefined ? vals.rot_z : 0; // radians, as in Blender
  const sc = vals.scale !== undefined ? vals.scale : 1;
  const grow = vals.grow !== undefined ? vals.grow : 1;
  const sag = vals.sag !== undefined ? vals.sag : 0;

  // 1. visible (also hide if grow or scale collapsed to ~0)
  obj.visible = Boolean(vis) && grow > 0.001 && sc > 0.001;

  // 2 & 3. ghost + blink on material(s)
  for (const mesh of paintTargets(obj)) {
    for (const m of Array.isArray(mesh.material) ? mesh.material : [mesh.material]) {
      const base = baseLook(m, ud, mesh === obj);
      const ghosted = ghost > 0.01;
      // `transparent` is compiled into the shader program: without needsUpdate a fade that starts mid-film never shows
      if (m.transparent !== (ghosted || base.transparent)) {
        m.transparent = ghosted || base.transparent;
        m.needsUpdate = true;
      }
      m.opacity = ghosted ? base.opacity * (1 - ghost) + 0.18 * ghost : base.opacity;
      m.depthWrite = ghosted ? false : base.depthWrite;
      if (m.emissive) {
        if (blink > 0.001) {
          m.emissive.set('#ff6b35');
          m.emissiveIntensity = blink * 1.4;
        } else if (base.emissive) {
          m.emissive.copy(base.emissive);
          m.emissiveIntensity = base.emissiveIntensity ?? 0.0;
        }
      }
    }
  }

  // 4 & 5. loc + rotation. A pivot [x, y] yaws the position about a vertical axis (twist);
  // a pivot [x, y, z] turns position and orientation together about a point (rigid storey bodies);
  // [x, y, z, 1] also scales the position about that point (scale_to on a whole block).
  const bp = ud.veBasePos || obj.position;
  let px = bp.x;
  let py = bp.y;
  let pz = bp.z;
  let pivot = null;
  const names = [];
  let depth = 0;
  for (const tag of ud.veTags || []) {
    for (const name of chain(tag)) {
      if (!pivots?.[name]) continue;
      names.push(name);
      const parts = name.split('.').length; // a storey's own pivot before the whole block's
      if (parts > depth) { pivot = pivots[name]; depth = parts; }
    }
  }
  // only the block's and storey's cues move the body; a part's own cues (a swinging pendulum,
  // an extracted column) stay about its own origin
  const body = pivot && valuesOf ? valuesOf([names[0].split('.')[0], ...names]) : vals;
  const bodyX = body.rot_x ?? 0, bodyY = body.rot_y ?? 0, bodyZ = body.rot_z ?? 0;
  const size = pivot && pivot.length === 4 ? body.scale ?? 1 : 1;
  if (Math.abs(bodyX) + Math.abs(bodyY) + Math.abs(bodyZ) <= 1e-6 && Math.abs(size - 1) <= 1e-6) pivot = null;
  let rigid = null;
  if (pivot && pivot.length >= 3) {
    rigid = new T.Quaternion().setFromEuler(new T.Euler(rx, ry, rad, 'ZYX'));
    const swing = new T.Quaternion().setFromEuler(new T.Euler(bodyX, bodyY, bodyZ, 'ZYX'));
    const v = new T.Vector3(px - pivot[0], py - pivot[1], pz - pivot[2]).multiplyScalar(size).applyQuaternion(swing);
    px = pivot[0] + v.x;
    py = pivot[1] + v.y;
    pz = pivot[2] + v.z;
  } else if (pivot && Math.abs(bodyZ) > 1e-6) {
    const dx = px - pivot[0], dy = py - pivot[1];
    const ca = Math.cos(bodyZ), sa = Math.sin(bodyZ);
    px = pivot[0] + dx * ca - dy * sa;
    py = pivot[1] + dx * sa + dy * ca;
  }
  obj.position.set(px + loc[0], py + loc[1], pz + loc[2]);
  const bx = ud.veBaseRotX ?? 0, by = ud.veBaseRotY ?? 0, bz = ud.veBaseRotZ ?? 0;
  if (rigid) obj.quaternion.setFromEuler(new T.Euler(bx, by, bz, 'ZYX')).premultiply(rigid);
  else obj.rotation.set(bx + rx, by + ry, bz + rad);

  // 6 & 7. scale + grow
  const bs = ud.veBaseScale || { x: 1, y: 1, z: 1 };
  let sx = bs.x * sc, sy = bs.y * sc, sz = bs.z * sc;
  if (ud.veGrowTube && obj.geometry && ud.veTotalIndices) {
    const count = Math.max(0, Math.round(ud.veTotalIndices * Math.max(0, Math.min(1, grow))));
    obj.geometry.setDrawRange(0, count);
  } else if (ud.veGrowX || ud.veGrowTube) {
    sy = bs.y * sc * Math.max(0.001, Math.min(1, grow));
  }
  obj.scale.set(sx, sy, sz);

  // 8. sag (morph target)
  if (obj.morphTargetInfluences && obj.morphTargetInfluences.length > 0) {
    obj.morphTargetInfluences[0] = sag;
  }
}



function _halton(i, base) {
  let r = 0, f = 1 / base, n = i;
  while (n > 0) { r += f * (n % base); n = Math.floor(n / base); f /= base; }
  return r;
}

export function haltonJitter(samples = 4) {
  const n = Math.max(1, Math.min(16, Math.round(samples)));
  if (n === 1) return [[0, 0]];
  const pts = [];
  for (let i = 1; i <= n; i++) pts.push([_halton(i, 2) - 0.5, _halton(i, 3) - 0.5]);
  return pts;
}


// Unit vector (Y-up) towards the light. azimuth/elevation use the camera convention: az 0 = from the front (-y),
// negative = from the left, positive = from the right.
export function lightDirection(azimuth, elevation) {
  const a = (azimuth * Math.PI) / 180, e = (elevation * Math.PI) / 180;
  return [Math.sin(a) * Math.cos(e), Math.sin(e), Math.cos(a) * Math.cos(e)];
}

// Photographic Filmic S-curve LUT (256-entry) with subtle shadow/highlight split-tone and optical vignette.
function makeFilmicLut(mood = 'studio') {
  const lutR = new Uint8Array(256);
  const lutG = new Uint8Array(256);
  const lutB = new Uint8Array(256);
  const warmHi = mood === 'golden_hour' ? 0.035 : (mood === 'twilight' ? 0.02 : 0.012);
  const coolSh = mood === 'twilight' || mood === 'night' ? 0.032 : 0.012;
  const contrast = mood === 'studio' ? 1.06 : 1.12;
  for (let i = 0; i < 256; i++) {
    const x = i / 255;
    const s = x * x * (3 - 2 * x);
    const base = Math.max(0, Math.min(1, x + (s - x) * (contrast - 1) * 1.4));
    const hi = Math.pow(base, 1.8);
    const sh = Math.pow(1 - base, 2.0);
    const r = Math.max(0, Math.min(1, base + warmHi * hi - coolSh * 0.45 * sh));
    const g = Math.max(0, Math.min(1, base + warmHi * 0.35 * hi - coolSh * 0.15 * sh));
    const b = Math.max(0, Math.min(1, base - warmHi * 0.55 * hi + coolSh * 0.85 * sh));
    lutR[i] = Math.round(r * 255);
    lutG[i] = Math.round(g * 255);
    lutB[i] = Math.round(b * 255);
  }
  return { lutR, lutG, lutB };
}

function applyFilmicGrade(data, w, h, lut, mood = 'studio') {
  // Subtle quarter-resolution highlight bloom for warm interior windows & underwater pool glow
  const bloomAmt = mood === 'night' ? 0.28 : (mood === 'twilight' ? 0.24 : (mood === 'golden_hour' ? 0.14 : 0.0));
  if (bloomAmt > 0 && w >= 64 && h >= 64) {
    const bw = Math.max(16, w >> 2), bh = Math.max(16, h >> 2);
    const bufA = new Float32Array(bw * bh * 3);
    const bufB = new Float32Array(bw * bh * 3);
    const thresh = mood === 'golden_hour' ? 0.78 : 0.66;
    const invSpan = 1 / Math.max(0.05, 1.0 - thresh);
    for (let by = 0; by < bh; by++) {
      const sy = Math.min(h - 1, by * 4 + 1);
      for (let bx = 0; bx < bw; bx++) {
        const sx = Math.min(w - 1, bx * 4 + 1);
        const si = (sy * w + sx) * 4;
        const r = data[si] / 255, g = data[si + 1] / 255, b = data[si + 2] / 255;
        const lum = 0.2126 * r + 0.7152 * g + 0.0722 * b;
        const k = Math.max(0, (lum - thresh) * invSpan);
        const bi = (by * bw + bx) * 3;
        bufA[bi] = r * k;
        bufA[bi + 1] = g * k;
        bufA[bi + 2] = b * k;
      }
    }
    const weights = [0.06, 0.12, 0.20, 0.24, 0.20, 0.12, 0.06];
    for (let pass = 0; pass < 2; pass++) {
      for (let by = 0; by < bh; by++) {
        for (let bx = 0; bx < bw; bx++) {
          let r = 0, g = 0, b = 0;
          for (let k = -3; k <= 3; k++) {
            const x2 = Math.max(0, Math.min(bw - 1, bx + k));
            const oi = (by * bw + x2) * 3;
            const wt = weights[k + 3];
            r += bufA[oi] * wt; g += bufA[oi + 1] * wt; b += bufA[oi + 2] * wt;
          }
          const bi = (by * bw + bx) * 3;
          bufB[bi] = r; bufB[bi + 1] = g; bufB[bi + 2] = b;
        }
      }
      for (let by = 0; by < bh; by++) {
        for (let bx = 0; bx < bw; bx++) {
          let r = 0, g = 0, b = 0;
          for (let k = -3; k <= 3; k++) {
            const y2 = Math.max(0, Math.min(bh - 1, by + k));
            const oi = (y2 * bw + bx) * 3;
            const wt = weights[k + 3];
            r += bufB[oi] * wt; g += bufB[oi + 1] * wt; b += bufB[oi + 2] * wt;
          }
          const bi = (by * bw + bx) * 3;
          bufA[bi] = r; bufA[bi + 1] = g; bufA[bi + 2] = b;
        }
      }
    }
    for (let y = 0; y < h; y++) {
      const fy = (y / h) * (bh - 1);
      const y0 = Math.floor(fy), y1 = Math.min(bh - 1, y0 + 1), ty = fy - y0;
      let idx = y * w * 4;
      for (let x = 0; x < w; x++) {
        const fx = (x / w) * (bw - 1);
        const x0 = Math.floor(fx), x1 = Math.min(bw - 1, x0 + 1), tx = fx - x0;
        const i00 = (y0 * bw + x0) * 3, i10 = (y0 * bw + x1) * 3;
        const i01 = (y1 * bw + x0) * 3, i11 = (y1 * bw + x1) * 3;
        const w00 = (1 - tx) * (1 - ty), w10 = tx * (1 - ty), w01 = (1 - tx) * ty, w11 = tx * ty;
        for (let c = 0; c < 3; c++) {
          const glow = bufA[i00 + c] * w00 + bufA[i10 + c] * w10 + bufA[i01 + c] * w01 + bufA[i11 + c] * w11;
          data[idx + c] = Math.min(255, Math.round(data[idx + c] + glow * bloomAmt * 255));
        }
        idx += 4;
      }
    }
  }

  const { lutR, lutG, lutB } = lut;
  const vigStrength = mood === 'studio' ? 0.06 : 0.14;
  const cx = w * 0.5, cy = h * 0.5;
  const invRx = 1 / Math.max(1, cx), invRy = 1 / Math.max(1, cy);
  for (let y = 0; y < h; y++) {
    const dy = (y - cy) * invRy;
    const dy2 = dy * dy;
    let idx = y * w * 4;
    for (let x = 0; x < w; x++) {
      const dx = (x - cx) * invRx;
      const r2 = dx * dx + dy2;
      const vig = 1.0 - vigStrength * Math.min(1.0, r2 * 0.52);
      data[idx] = Math.round(lutR[data[idx]] * vig);
      data[idx + 1] = Math.round(lutG[data[idx + 1]] * vig);
      data[idx + 2] = Math.round(lutB[data[idx + 2]] * vig);
      idx += 4;
    }
  }
}

// Studio backdrop: darker far away (top of the frame), clean near the camera.
function gradientTexture(T, top, bottom, reach) {
  const n = 256, data = new Uint8Array(n * 4);
  const rgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
  const a = rgb(top), b = rgb(bottom);
  for (let y = 0; y < n; y++) {
    const fromTop = 1 - y / (n - 1);
    const u = Math.min(1, fromTop / reach), t = u * u * (3 - 2 * u);
    for (let c = 0; c < 3; c++) data[y * 4 + c] = Math.round(a[c] + (b[c] - a[c]) * t);
    data[y * 4 + 3] = 255;
  }
  const tex = new T.DataTexture(data, 1, n, T.RGBAFormat);
  tex.colorSpace = T.SRGBColorSpace;
  tex.magFilter = T.LinearFilter;
  tex.minFilter = T.LinearFilter;
  tex.needsUpdate = true;
  return tex;
}

// Thin drafting grid on the studio floor, computed per pixel so it stays crisp at any distance.
function studioGrid(T, color, cell, strength) {
  return new T.ShaderMaterial({
    transparent: true, depthWrite: false,
    uniforms: { line: { value: new T.Vector3(...[1, 3, 5].map((i) => parseInt(color.slice(i, i + 2), 16) / 255)) },
      cell: { value: cell }, strength: { value: strength } },
    vertexShader: 'varying vec2 p; void main() { p = position.xy; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
    fragmentShader: `uniform vec3 line; uniform float cell; uniform float strength; varying vec2 p;
      void main() {
        vec2 q = p / cell, w = fwidth(q);
        vec2 d = abs(fract(q - 0.5) - 0.5) / max(w, vec2(1e-5));
        float ink = 1.0 - min(min(d.x, d.y), 1.0);
        float fade = 1.0 - smoothstep(35.0, 120.0, length(p));
        gl_FragColor = vec4(line, ink * fade * strength);
      }`,
  });
}

export function resolvePostStyle(compiled, options = {}) {
  const fast = Boolean(options.fastPreview);
  const style = (compiled && compiled.style) || (compiled && compiled.meta && compiled.meta.style) || {};
  const aoRaw = options.ao !== undefined ? options.ao : style.ao;
  const dofRaw = options.dof !== undefined ? options.dof : style.dof;
  return {
    ao: !fast && Boolean(aoRaw),
    dof: !fast && Boolean(dofRaw),
    dofAperture: typeof dofRaw === 'object' && dofRaw ? Number(dofRaw.aperture ?? 0.015) : 0.015,
    dofFocus: typeof dofRaw === 'object' && dofRaw ? Number(dofRaw.focus ?? 12.0) : 12.0,
  };
}

export function computeShadowRadius(bounds) {
  if (!bounds || bounds.length < 2) return 12.0;
  const [lo, hi] = bounds;
  const dx = (hi[0] - lo[0]) * 0.5;
  const dy = (hi[1] - lo[1]) * 0.5;
  const dz = (hi[2] - lo[2]) * 0.5;
  return Math.max(4.0, Math.hypot(dx, dy, dz) * 1.35);
}

function fitShadowCamera(key, radius, centerYup = [0, 0, 0]) {
  if (!key || !key.castShadow) return;
  const r = Math.max(4.0, radius);
  const sc = key.shadow.camera;
  sc.left = -r;
  sc.right = r;
  sc.top = r;
  sc.bottom = -r;
  sc.near = 0.5;
  sc.far = Math.max(80, r * 6);
  sc.updateProjectionMatrix();
  key.target.position.set(centerYup[0], centerYup[1], centerYup[2]);
  key.target.updateMatrixWorld();
}

let state = null;

export async function initialize(compiled, w = 1080, h = 1920, options = {}) {
  const T = await import('three');
  const { buildBlocks, fitGlbGeometry } = await import('./blocks_three.mjs');

  const fastPreview = Boolean(options.fastPreview);
  const renderer = new T.WebGLRenderer({ antialias: !fastPreview, preserveDrawingBuffer: true });
  renderer.setSize(w, h, false);
  renderer.setPixelRatio(1);
  renderer.outputColorSpace = T.SRGBColorSpace;
  renderer.shadowMap.enabled = !fastPreview;
  renderer.shadowMap.type = T.PCFSoftShadowMap;
  const postStyle = resolvePostStyle(compiled, options);

  let lighting = {
    background: '#f3f0e9', tone_mapping: 'Standard', exposure: 1.0,
    key: { color: '#fffaf0', intensity: 2.2, position_yup: [14, 22, 16] },
    hemisphere: { sky: '#f6f3ec', ground: '#c8c0b4', intensity: 0.95 },
    fill: { color: '#eef3f8', intensity: 0.55, position_yup: [-14, 12, -10] },
  };
  try {
    const resp = await fetch('/studio_lighting.json');
    if (resp && resp.ok) lighting = await resp.json();
  } catch {}
  renderer.toneMapping = lighting.tone_mapping === 'ACES' ? T.ACESFilmicToneMapping : T.NoToneMapping;
  renderer.toneMappingExposure = lighting.exposure ?? 1.0;

  const scene = new T.Scene();
  const look = compiled.render.style || {};
  const moodName = look.mood || 'studio';
  const preset = (lighting.mood_presets && lighting.mood_presets[moodName]) || {};
  const gradeMode = options.paritySpheres ? 'none' : (look.grade || preset.grade || 'none');
  const backdrop = look.backdrop || {};
  const bottom = backdrop.bottom || preset.background || lighting.background || '#f3f0e9';
  const top = backdrop.top || preset.backdrop_top || lighting.backdrop_top || bottom;
  const resolvedLook = {
    mood: moodName,
    grade: gradeMode,
    skyTop: top,
    skyBottom: bottom,
    interiorGlow: preset.interior_glow ?? 0.14,
  };
  scene.background = top === bottom || options.paritySpheres ? new T.Color(bottom)
    : gradientTexture(T, top, bottom, lighting.backdrop_reach ?? 0.42);
  if (!options.paritySpheres) {
    try {
      const { RoomEnvironment } = await import('/RoomEnvironment.js');
      const pmrem = new T.PMREMGenerator(renderer);
      scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
      if ('environmentIntensity' in scene) scene.environmentIntensity = preset.environment_intensity ?? lighting.environment_intensity ?? 0.72;
      pmrem.dispose();
    } catch {}
  }

  const keyCfg = { ...(lighting.key || {}), ...(preset.key || {}) };
  const key = new T.DirectionalLight(keyCfg.color || 0xfffaf0, keyCfg.intensity ?? 2.2);
  const kp = look.light
    ? lightDirection(look.light.azimuth ?? 42, look.light.elevation ?? 45).map((v) => v * 34)
    : (preset.key && preset.key.azimuth !== undefined
      ? lightDirection(preset.key.azimuth, preset.key.elevation ?? 45).map((v) => v * 34)
      : (lighting.key?.position_yup || [14, 22, 16]));
  key.position.set(kp[0], kp[1], kp[2]);
  key.castShadow = !fastPreview;
  key.shadow.mapSize.set(2048, 2048);
  key.shadow.bias = -0.0003;
  key.shadow.normalBias = 0.02;
  scene.add(key);
  scene.add(key.target);
  const hemiCfg = { ...(lighting.hemisphere || {}), ...(preset.hemisphere || {}) };
  const hemi = new T.HemisphereLight(
    hemiCfg.sky || 0xf6f3ec,
    hemiCfg.ground || 0xc8c0b4,
    hemiCfg.intensity ?? 0.95,
  );
  scene.add(hemi);
  // Soft sky: with supersampling every sub-frame lights the model from another point of the sky, which
  // accumulates into real soft shadows and contact darkening in recesses.
  const soft = !fastPreview && lighting.soft_sky && Number(options.samples || 1) >= 8 ? lighting.soft_sky : null;
  let sky = null;
  if (soft) {
    sky = new T.DirectionalLight(soft.color || '#f4f6fa', soft.intensity ?? 0.6);
    sky.castShadow = true;
    sky.shadow.mapSize.set(1024, 1024);
    sky.shadow.bias = -0.0006;
    sky.shadow.normalBias = 0.05;
    sky.position.set(0, 34, 0);
    scene.add(sky);
    scene.add(sky.target);
    hemi.intensity *= soft.hemisphere_scale ?? 0.6;
  }
  if (lighting.fill || preset.fill) {
    const fillCfg = { ...(lighting.fill || {}), ...(preset.fill || {}) };
    const fill = new T.DirectionalLight(fillCfg.color || 0xeef3f8, Math.max(0.72, fillCfg.intensity ?? 0.72));
    const fp = lighting.fill.position_yup || [-14, 12, -10];
    fill.position.set(fp[0], fp[1], fp[2]);
    scene.add(fill);
  }

  const world = new T.Group();
  world.name = 've_world_zup';
  world.rotation.x = -Math.PI / 2;
  scene.add(world);

  const nodes = new Map();
  const objects = [];
  const ctx = {
    add(obj, ...tags) {
      if (!obj.parent) world.add(obj);
      const cleanTags = tags.filter(Boolean);
      obj.userData.veTags = cleanTags;
      rememberBasePose(obj);
      if (obj.material) {
        obj.userData.veBaseOpacity = obj.material.opacity ?? 1.0;
        obj.userData.veBaseTransparent = Boolean(obj.material.transparent);
        obj.userData.veBaseEmissive = obj.material.emissive ? obj.material.emissive.clone() : new T.Color(0x000000);
        obj.userData.veBaseEmissiveIntensity = obj.material.emissiveIntensity ?? 0.0;
      }
      objects.push(obj);
      for (const tag of cleanTags) {
        const arr = nodes.get(tag) || [];
        arr.push(obj);
        nodes.set(tag, arr);
      }
      return obj;
    },
  };
  if (options.paritySpheres && options.paritySpheres.length) {
    scene.background = new T.Color('#000000');
    for (const sp of options.paritySpheres) {
      const geo = new T.SphereGeometry(sp.radius ?? 0.14, 16, 12);
      const mat = new T.MeshBasicMaterial({ color: new T.Color(sp.color || '#ff0000') });
      const mesh = new T.Mesh(geo, mat);
      mesh.position.set(sp.pos[0], sp.pos[1], sp.pos[2]);
      world.add(mesh);
    }
  } else {
    buildBlocks(T, ctx, compiled.render.blocks || [], resolvedLook);
  }

  const loadedParts = [];
  const mixers = [];
  const parts = compiled.render.parts || [];
  const glbProxies = objects.filter((o) => o.userData.veGlbFile);
  if (parts.length || glbProxies.length) {
    const { GLTFLoader } = await import('/jsm/loaders/GLTFLoader.js');
    const loader = new GLTFLoader();
    // glb_model blocks: swap the placeholder box's geometry for the model, so every channel keeps working
    for (const proxy of glbProxies) {
      const file = proxy.userData.veGlbFile;
      let geo = null;
      try {
        const gltf = await loader.loadAsync(`/assets/parts/${file}`);
        geo = fitGlbGeometry(T, gltf.scene, proxy.userData.veGlbSize);
      } catch (e) {
        console.warn(`glb_model: cannot load assets/parts/${file}, keeping the placeholder box (${e.message})`);
      }
      if (!geo) continue;
      proxy.geometry.dispose();
      proxy.geometry = geo;
      loadedParts.push(file);
    }
    for (const part of parts) {
      const file = part.file || `${part.id}.glb`;
      const url = `/assets/parts/${file}`;
      const gltf = await loader.loadAsync(url);
      const grp = gltf.scene;
      grp.name = part.id || file;
      const at = part.at || [0, 0, 0];
      grp.position.set(at[0], at[1], at[2]);
      if (part.scale !== undefined) {
        const s = Array.isArray(part.scale) ? part.scale : [part.scale, part.scale, part.scale];
        grp.scale.set(s[0], s[1], s[2]);
      }
      // GLB is Y-up; convert to Z-up inside world group
      grp.rotation.x = Math.PI / 2;
      grp.traverse((child) => {
        if (child.isMesh) {
          child.castShadow = !fastPreview;
          child.receiveShadow = !fastPreview;
        }
      });
      const tags = [part.id, ...(part.tags || []).map((t) => `${part.id}.${t}`)].filter(Boolean);
      ctx.add(grp, ...tags);
      if (gltf.animations && gltf.animations.length) {
        const mixer = new T.AnimationMixer(grp);
        for (const clip of gltf.animations) mixer.clipAction(clip).play();
        mixers.push(mixer);
      }
      loadedParts.push(part.id || file);
    }
  }

  const camera = new T.PerspectiveCamera(25, w / h, 0.1, 2000);
  if (!options.paritySpheres) {
    // Architectural maquette studio cyclorama floor: subtle grid + soft contact shadows
    if (lighting.studio_grid === true || preset.studio_grid === true) {
      try {
        const gridMat = studioGrid(T, lighting.grid_color || '#c9c3b6', lighting.grid_cell ?? 8.5, lighting.grid_strength ?? 0.5);
        const gridPlane = new T.Mesh(new T.PlaneGeometry(260, 260), gridMat);
        gridPlane.position.set(0, 0, -0.462);
        gridPlane.renderOrder = -3;
        world.add(gridPlane);
      } catch {}
    }
    const shadowOpacity = postStyle.ao ? 0.24 : 0.16;
    const gMat = new T.ShadowMaterial({ opacity: soft ? (lighting.soft_sky.floor_shadow ?? 0.24) : shadowOpacity });
    const gPlane = new T.Mesh(new T.PlaneGeometry(240, 240), gMat);
    gPlane.position.set(0, 0, -0.46);
    gPlane.receiveShadow = true;
    world.add(gPlane);
  }
  const filmicLut = gradeMode === 'filmic' ? makeFilmicLut(moodName) : null;
  state = { T, renderer, scene, world, camera, key, sky, keyHome: key.position.clone(), soft, compiled, w, h, nodes, objects, options, loadedParts, mixers, postStyle, filmicLut, moodName };
  const gl = renderer.getContext();
  const dbg = gl.getExtension('WEBGL_debug_renderer_info');
  return dbg ? gl.getParameter(dbg.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER);
}

export function renderFrame(f, cameraRow = null) {
  if (!state) throw new Error('film.mjs: call initialize() before renderFrame()');
  const { T, renderer, scene, camera, key, compiled, w, h, objects } = state;
  const render = compiled.render;
  const idx = Math.max(0, Math.min(render.frames - 1, Math.round(f)));
  // cameraRow lets match-refs try viewpoints for one frame without recompiling the film.
  const isOrtho = Boolean(cameraRow && !Array.isArray(cameraRow) && cameraRow.ortho);
  let activeCam = camera;
  if (isOrtho) {
    if (!state.orthoCam) {
      state.orthoCam = new T.OrthographicCamera(-10, 10, 10, -10, 0.1, 2000);
    }
    activeCam = state.orthoCam;
    const hw = Number(cameraRow.halfW || 10);
    const hh = Number(cameraRow.halfH || hw * (h / w));
    activeCam.left = -hw;
    activeCam.right = hw;
    activeCam.top = hh;
    activeCam.bottom = -hh;
    activeCam.near = Number(cameraRow.near ?? 0.1);
    activeCam.far = Number(cameraRow.far ?? 2000);
    const toYup = (v) => [v[0], v[2], -v[1]];
    const pY = cameraRow.yup ? cameraRow.pos : toYup(cameraRow.pos);
    const tY = cameraRow.yup ? cameraRow.target : toYup(cameraRow.target);
    const uY = cameraRow.up ? (cameraRow.yup ? cameraRow.up : toYup(cameraRow.up)) : [0, 1, 0];
    activeCam.up.set(uY[0], uY[1], uY[2]);
    activeCam.position.set(pY[0], pY[1], pY[2]);
    activeCam.lookAt(tY[0], tY[1], tY[2]);
    activeCam.updateProjectionMatrix();
  } else {
    const row = cameraRow || render.camera_yup[idx];
    const [lx, ly, lz, qw, qx, qy, qz, lens, near, far] = row;
    camera.position.set(lx, ly, lz);
    camera.quaternion.set(qx, qy, qz, qw);
    camera.fov = (2 * Math.atan((SENSOR_H / 2) / lens) * 180) / Math.PI;
    camera.near = near;
    camera.far = far;
    camera.setViewOffset(w, h, 0, -render.shift_y * h, w, h);
    camera.updateProjectionMatrix();
  }

  const channels = render.channels || {};
  const pivots = render.pivots || {};
  const fps = render.fps || 24;
  for (const mixer of state.mixers || []) mixer.setTime(idx / fps);
  const tSec = idx / fps;
  for (const obj of objects) {
    const vals = evaluateMerged(channels, obj.userData.veTags, idx);
    applyChannelsToObject(T, obj, vals, pivots, (names) => evaluateMerged(channels, names, idx));
    if (obj.userData.veAnimateUv && obj.material) {
      const [vx, vy] = obj.userData.veAnimateUv;
      if (obj.material.map) obj.material.map.offset.set((tSec * vx) % 1, (tSec * vy) % 1);
      if (obj.material.bumpMap) obj.material.bumpMap.offset.set((tSec * vx * 1.15) % 1, (tSec * vy * 0.85) % 1);
    }
  }
  // Dynamic two-point mechanical links (hydraulic pistons, telescoping struts, tie rods)
  let hasLinks = false;
  for (const obj of objects) {
    if (obj.userData && obj.userData.veLink) { hasLinks = true; break; }
  }
  if (hasLinks) {
    const rootW = state.world;
    if (rootW) {
      rootW.updateMatrixWorld(true);
      const invWorld = new T.Matrix4().copy(rootW.matrixWorld).invert();
    const pA = new T.Vector3();
    const pB = new T.Vector3();
    const dir = new T.Vector3();
    const upY = new T.Vector3(0, 1, 0);
    for (const obj of objects) {
      const lk = obj.userData && obj.userData.veLink;
      if (!lk || !obj.visible) continue;
      pA.set(lk.aLocal[0], lk.aLocal[1], lk.aLocal[2]).applyMatrix4(lk.aObj.matrixWorld).applyMatrix4(invWorld);
      pB.set(lk.bLocal[0], lk.bLocal[1], lk.bLocal[2]).applyMatrix4(lk.bObj.matrixWorld).applyMatrix4(invWorld);
      dir.subVectors(pB, pA);
      const len = dir.length();
      if (len > 1e-5) {
        obj.position.copy(pA).addScaledVector(dir, 0.5);
        obj.quaternion.setFromUnitVectors(upY, dir.clone().divideScalar(len));
        obj.scale.set(1, len, 1);
      }
    }
    }
  }

  if (key && key.castShadow) {
    const shot = (render.shots || []).find(s => idx >= s.f0 && idx < s.f1);
    const radius = shot && shot.radius ? Math.max(4.0, shot.radius * 1.4)
      : computeShadowRadius(compiled.render.bounds || [[-8, -8, 0], [8, 8, 12]]);
    fitShadowCamera(key, radius, [0, 0, 0]);
    if (state.sky) fitShadowCamera(state.sky, radius, [0, 0, 0]);
    key.position.copy(state.keyHome);
  }
  const fastPreview = Boolean(state.options?.fastPreview);
  const samples = fastPreview ? 1 : Math.max(1, Math.min(16, Number(state.options?.samples || 1)));
  if (samples <= 1 || typeof document === 'undefined') {
    renderer.render(scene, activeCam);
    if (state.filmicLut && typeof document !== 'undefined') {
      if (!state.gradeCanvas) {
        const c = document.createElement('canvas');
        c.width = w; c.height = h;
        state.gradeCanvas = { c, ctx: c.getContext('2d') };
      }
      const { c, ctx: gctx } = state.gradeCanvas;
      gctx.drawImage(renderer.domElement, 0, 0, w, h);
      const img = gctx.getImageData(0, 0, w, h);
      applyFilmicGrade(img.data, w, h, state.filmicLut, state.moodName);
      gctx.putImageData(img, 0, 0);
      return c.toDataURL('image/png');
    }
    return renderer.domElement.toDataURL('image/png');
  }
  // Temporal supersampling: average N sub-pixel jittered sub-frames deterministically.
  // Sub-frames differ only by the camera jitter, so the shadow map is drawn once per frame.
  const jitter = haltonJitter(samples);
  if (!state.accum) {
    const canvas = document.createElement('canvas');
    canvas.width = w;
    canvas.height = h;
    const ctx = canvas.getContext('2d');
    // 16 samples * 255 fits in 16 bits
    state.accum = { canvas, ctx, sum: new Uint16Array(w * h * 4), px: new Uint8Array(w * h * 4), out: ctx.createImageData(w, h) };
  }
  const { canvas, ctx, sum, px, out } = state.accum;
  const gl = renderer.getContext();
  sum.fill(0);
  renderer.shadowMap.autoUpdate = false;
  renderer.shadowMap.needsUpdate = true;
  for (let s = 0; s < jitter.length; s++) {
    const [jx, jy] = jitter[s];
    if (state.sky) {
      // cosine-weighted sky direction, kept above the horizon; the sun gets a small disc (soft edge)
      const u = _halton(s + 1, 5), v = _halton(s + 1, 7) * 2 * Math.PI;
      const r = Math.sqrt(u) * 0.92;
      state.sky.position.set(r * Math.cos(v) * 34, Math.sqrt(1 - r * r) * 34, r * Math.sin(v) * 34);
      const spread = ((state.soft.sun_angle ?? 4) * Math.PI) / 180 * state.keyHome.length();
      const a = _halton(s + 1, 11) * 2 * Math.PI, d = Math.sqrt(_halton(s + 1, 13)) * spread;
      key.position.copy(state.keyHome);
      key.position.x += Math.cos(a) * d;
      key.position.z += Math.sin(a) * d;
      renderer.shadowMap.needsUpdate = true;
    }
    if (!isOrtho) {
      camera.setViewOffset(w, h, jx, -render.shift_y * h + jy, w, h);
      camera.updateProjectionMatrix();
    } else {
      activeCam.setViewOffset(w, h, jx, jy, w, h);
      activeCam.updateProjectionMatrix();
    }
    renderer.render(scene, activeCam);
    gl.readPixels(0, 0, w, h, gl.RGBA, gl.UNSIGNED_BYTE, px);
    for (let i = 0; i < px.length; i++) sum[i] += px[i];
  }
  renderer.shadowMap.autoUpdate = true;
  // readPixels returns rows bottom-up; ImageData is top-down
  const inv = 1 / jitter.length;
  const stride = w * 4;
  for (let y = 0; y < h; y++) {
    const src = (h - 1 - y) * stride;
    const dst = y * stride;
    for (let i = 0; i < stride; i++) out.data[dst + i] = Math.round(sum[src + i] * inv);
  }
  if (state.filmicLut) applyFilmicGrade(out.data, w, h, state.filmicLut, state.moodName);
  ctx.putImageData(out, 0, 0);
  if (!isOrtho) {
    camera.setViewOffset(w, h, 0, -render.shift_y * h, w, h);
    camera.updateProjectionMatrix();
  } else {
    activeCam.clearViewOffset();
    activeCam.updateProjectionMatrix();
  }
  return canvas.toDataURL('image/png');
}

export function getLoadedParts() { return state ? [...state.loadedParts] : []; }
