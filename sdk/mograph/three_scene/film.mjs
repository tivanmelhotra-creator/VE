/**
 * VE Three.js compiled-film adapter (P6).
 *
 * Reads the exact same `film.compiled.json` produced by `python3 -m mograph.film compile`.
 * - World coordinates: one root group with `rotation.x = -Math.PI / 2` (Blender Z-up -> Three Y-up).
 * - Camera poses: read numerically from `render.camera_yup` (converted by `camera.pose_yup`).
 * - Projection: `fov = 2 * atan(18 / lens)` with vertical shift via `camera.setViewOffset`.
 * - No text plates in WebGL: Persian titles, subtitles, and chips are composited by `encode.py`.
 */

const SENSOR_H = 36.0;

/**
 * Pure-JS camera projection matching Three.js PerspectiveCamera with:
 *   - world group rotation.x = -Math.PI / 2  ((x, y, z) -> (x, z, -y))
 *   - camera.position = [lx, ly, lz]
 *   - camera.quaternion = (qx, qy, qz, qw)
 *   - camera.fov = 2 * atan(18 / lens)
 *   - camera.setViewOffset(w, h, 0, -shiftY * h, w, h)
 *
 * Returns {x, y, depth} in pixels from top-left (for 1080x1920 parity verification).
 */
export function projectPoint(poseYup, lens, shiftY, w, h, worldZUp) {
  const [lx, ly, lz, qw, qx, qy, qz] = poseYup;
  // 1. Apply world group rotation.x = -pi/2 to Z-up point
  const px = worldZUp[0];
  const py = worldZUp[2];
  const pz = -worldZUp[1];

  // 2. Translate into camera origin
  const dx = px - lx;
  const dy = py - ly;
  const dz = pz - lz;

  // 3. Rotate by inverse camera quaternion (conjugate: (-qx, -qy, -qz, qw))
  const qn = Math.hypot(qw, qx, qy, qz) || 1;
  const ix = -qx / qn, iy = -qy / qn, iz = -qz / qn, iw = qw / qn;
  const tx = 2 * (iy * dz - iz * dy);
  const ty = 2 * (iz * dx - ix * dz);
  const tz = 2 * (ix * dy - iy * dx);
  const cx = dx + iw * tx + (iy * tz - iz * ty);
  const cy = dy + iw * ty + (iz * tx - ix * tz);
  const cz = dz + iw * tz + (ix * ty - iy * tx);

  // Camera looks along -Z in Three.js
  const depth = -cz;
  const z = Math.abs(depth) > 1e-9 ? depth : 1e-9;
  const aspect = w / h;
  const tanHalfFov = (SENSOR_H / 2) / lens; // tan(fov/2) = 18 / lens

  // setViewOffset(w, h, 0, -shiftY * h, w, h) shifts NDC Y by -2 * shiftY (i.e. +0.05 when shiftY=-0.025)
  const ndcX = cx / (z * tanHalfFov * aspect);
  const ndcY = cy / (z * tanHalfFov) - 2 * shiftY;

  return {
    x: (ndcX * 0.5 + 0.5) * w,
    y: (0.5 - ndcY * 0.5) * h,
    depth,
  };
}

/** Mapping from VE v1 block names to Three.js kit.mjs builders. */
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

function sampleSparse(keys, f, fallback) {
  if (!keys || !keys.length) return fallback;
  if (f <= keys[0][0]) return keys[0][1];
  const last = keys[keys.length - 1];
  if (f >= last[0]) return last[1];
  for (let i = 0; i < keys.length - 1; i++) {
    const [f0, v0] = keys[i];
    const [f1, v1] = keys[i + 1];
    if (f >= f0 && f <= f1) {
      if (f1 === f0) return v0;
      const u = (f - f0) / (f1 - f0);
      if (Array.isArray(v0)) return v0.map((a, idx) => a + (v1[idx] - a) * u);
      if (typeof v0 === 'number') return v0 + (v1 - v0) * u;
      return v0;
    }
  }
  return last[1];
}

let state = null;

/**
 * Initialize a Three.js scene from `film.compiled.json`.
 * Requires `three` and `./kit.mjs` in browser/Playwright runtime.
 */
export async function initialize(compiled, w = 1080, h = 1920) {
  const T = await import('three');
  const kit = await import('./kit.mjs');

  const renderer = new T.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
  renderer.setSize(w, h, false);
  renderer.setPixelRatio(1);
  renderer.outputColorSpace = T.SRGBColorSpace;
  renderer.shadowMap.enabled = true;

  const scene = new T.Scene();
  scene.background = new T.Color('#f3f0e9');

  const key = new T.DirectionalLight(0xfffaf0, 2.2);
  key.position.set(14, 22, 16);
  key.castShadow = true;
  scene.add(key);
  scene.add(new T.HemisphereLight(0xf6f3ec, 0xc8c0b4, 0.95));

  // Single Z-up -> Y-up world group
  const world = new T.Group();
  world.name = 've_world_zup';
  world.rotation.x = -Math.PI / 2;
  scene.add(world);

  const nodes = new Map();
  const register = (obj, id) => {
    const arr = nodes.get(id) || [];
    arr.push(obj);
    nodes.set(id, arr);
  };

  for (const blk of compiled.render.blocks || []) {
    const g = new T.Group();
    g.name = blk.id;
    g.position.set(...(blk.at || [0, 0, 0]));
    const p = blk.params || {};
    if (blk.type === 'plinth') {
      const [pw, pd] = p.size || [10, 9];
      const ph = p.height ?? 0.46;
      kit.box(g, [0, 0, -ph / 2], [pw, pd, ph], kit.archConcreteMaterial('#c4bdb0'));
    } else if (blk.type === 'ground') {
      const fl = kit.checkerFloor(Math.min(40, (p.size || 260) / 4));
      fl.rotation.x = Math.PI / 2;
      fl.position.z = p.z ?? -0.46;
      g.add(fl);
    } else if (blk.type === 'rebar_cage' && kit.rebarCage) {
      kit.rebarCage(g, p);
    } else if (blk.type === 'steel_jacket' && kit.steelJacket) {
      kit.steelJacket(g, p);
    } else if (blk.type === 'glazing_head' && kit.glazingHeadDetail) {
      kit.glazingHeadDetail(g, p);
    } else if (blk.type === 'map_pin' && kit.floatingPin) {
      kit.floatingPin(g, p);
    } else if (blk.type === 'arc_ribbon' && kit.offsetArcRibbon) {
      kit.offsetArcRibbon(g, p);
    } else if (blk.type === 'force_arrow' && kit.elevatedFlow) {
      kit.elevatedFlow(g, p);
    } else {
      // Generic bounding-box fallback for composite blocks in WebGL preview
      const [lo, hi] = blk.bounds || [[0, 0, 0], [1, 1, 1]];
      const sz = [hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]];
      const ctr = [(hi[0] + lo[0]) / 2 - g.position.x, (hi[1] + lo[1]) / 2 - g.position.y,
                   (hi[2] + lo[2]) / 2 - g.position.z];
      kit.box(g, ctr, sz, kit.archConcreteMaterial('#d8d2c6'));
    }
    world.add(g);
    register(g, blk.id);
    for (const tag of blk.tags || []) register(g, `${blk.id}.${tag}`);
  }

  const camera = new T.PerspectiveCamera(25, w / h, 0.1, 2000);
  state = { T, renderer, scene, world, camera, compiled, w, h, nodes };
  const gl = renderer.getContext();
  const dbg = gl.getExtension('WEBGL_debug_renderer_info');
  return dbg ? gl.getParameter(dbg.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER);
}

/**
 * Render timeline frame index `f` (0-based) using `compiled.render.camera_yup[f]` and `channels`.
 */
export function renderFrame(f) {
  if (!state) throw new Error('film.mjs: call initialize() before renderFrame()');
  const { renderer, scene, camera, compiled, w, h, nodes } = state;
  const render = compiled.render;
  const idx = Math.max(0, Math.min(render.frames - 1, Math.round(f)));
  const row = render.camera_yup[idx];
  const [lx, ly, lz, qw, qx, qy, qz, lens, near, far] = row;

  camera.position.set(lx, ly, lz);
  camera.quaternion.set(qx, qy, qz, qw);
  camera.fov = (2 * Math.atan((SENSOR_H / 2) / lens) * 180) / Math.PI;
  camera.near = near;
  camera.far = far;
  camera.setViewOffset(w, h, 0, -render.shift_y * h, w, h);
  camera.updateProjectionMatrix();

  for (const [nodeName, chans] of Object.entries(render.channels || {})) {
    const objs = nodes.get(nodeName);
    if (!objs) continue;
    const vis = chans.visible ? sampleSparse(chans.visible, idx, 1) : 1;
    for (const obj of objs) {
      obj.visible = Boolean(vis);
    }
  }

  renderer.render(scene, camera);
  return renderer.domElement.toDataURL('image/png');
}
