/**
 * Three.js Z-up geometry builders for all 14 version-1 VE blocks (mirroring blocks_bpy.py).
 *
 * Every mesh is built directly in Blender's Z-up coordinate system (inside `world` which has
 * rotation.x = -Math.PI/2) and registered individually with its block id, tags, and indexed
 * sub-tags (`${bid}.${tag}`, `${bid}.${tag}.${idx}`), so cues animate parts without hiding siblings.
 */

import {
  makeConcreteMaps,
  makeWoodDeckMaps,
  makeBrushedMetalMaps,
  makeWaterRippleMaps,
  makeCausticsTexture,
  makeInteriorGlassMaterial,
} from './pbr_textures.mjs';

export const ROLE_HEX = Object.freeze({
  tension: '#168ad5',
  compression: '#e6513b',
  uplift: '#ed613b',
  restraint: '#008974',
  load: '#f59e0b',
});

function vadd(a, b) {
  return [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
}

function cornerSigns(code = '') {
  return [code.includes('+x') ? 1 : -1, code.includes('+y') ? 1 : -1];
}

function makePalette(T, look = {}) {
  const mood = (look && look.mood) || 'studio';
  const mat = (hex, rough = 0.75, metal = 0.0, alpha = 1.0, extra = {}) => {
    const opts = {
      color: new T.Color(hex),
      roughness: rough,
      metalness: metal,
      ...extra,
    };
    if (alpha < 0.999) {
      opts.transparent = true;
      opts.opacity = alpha;
      opts.depthWrite = false;
    }
    return new T.MeshStandardMaterial(opts);
  };
  const phys = (hex, opts = {}) => new T.MeshPhysicalMaterial({
    color: new T.Color(hex),
    ...opts,
  });

  const concMaps = makeConcreteMaps(T, '#c1bbaf', { size: 256, repeat: [2, 2], seed: 11 });
  const slabMaps = makeConcreteMaps(T, '#b7b0a3', { size: 256, repeat: [3, 3], seed: 23 });
  const plinthMaps = makeConcreteMaps(T, '#b0aa9e', { size: 256, repeat: [4, 4], seed: 31 });
  const woodMaps = makeWoodDeckMaps(T, '#d9c5a9', { size: 256, repeat: [2, 2], planks: 3, seed: 37 });
  const louverWoodMaps = makeWoodDeckMaps(T, '#a57140', { size: 256, repeat: [4, 4], planks: 14, seed: 41 });
  const metalMaps = makeBrushedMetalMaps(T, { size: 128, repeat: [2, 2], seed: 53 });
  const waterMaps = makeWaterRippleMaps(T, { size: 256, repeat: [3, 1.5], seed: 71 });
  const causticsTex = makeCausticsTexture(T, { size: 256, repeat: [2, 1], cells: 7, seed: 97 });

  const roles = {};
  for (const [k, hx] of Object.entries(ROLE_HEX)) {
    roles[k] = mat(hx, 0.36, 0.08, 1.0, {
      emissive: new T.Color(hx),
      emissiveIntensity: 0.12,
    });
  }

  return {
    concrete: new T.MeshStandardMaterial({
      color: new T.Color('#ffffff'),
      map: concMaps.map,
      bumpMap: concMaps.bumpMap,
      bumpScale: 0.028,
      roughnessMap: concMaps.roughnessMap,
      roughness: 0.95,
      metalness: 0.0,
    }),
    slab: new T.MeshStandardMaterial({
      color: new T.Color('#ffffff'),
      map: slabMaps.map,
      bumpMap: slabMaps.bumpMap,
      bumpScale: 0.022,
      roughnessMap: slabMaps.roughnessMap,
      roughness: 0.96,
      metalness: 0.0,
    }),
    plinth: new T.MeshStandardMaterial({
      color: new T.Color('#ffffff'),
      map: plinthMaps.map,
      bumpMap: plinthMaps.bumpMap,
      bumpScale: 0.025,
      roughnessMap: plinthMaps.roughnessMap,
      roughness: 0.96,
      metalness: 0.0,
    }),
    steel: new T.MeshStandardMaterial({
      color: new T.Color('#cfd4d9'),
      roughnessMap: metalMaps.roughnessMap,
      bumpMap: metalMaps.bumpMap,
      bumpScale: 0.010,
      roughness: 0.24,
      metalness: 0.84,
    }),
    rebar: new T.MeshStandardMaterial({
      color: new T.Color('#4b5563'),
      roughnessMap: metalMaps.roughnessMap,
      roughness: 0.45,
      metalness: 0.85,
    }),
    frame: new T.MeshStandardMaterial({
      color: new T.Color('#252a30'),
      roughnessMap: metalMaps.roughnessMap,
      roughness: 0.42,
      metalness: 0.65,
    }),
    pool_tile: mat('#e4e6df', 0.6, 0.0),
    stone: mat('#d8d3c6', 0.8, 0.0),
    glass: phys('#2b3538', {
      roughness: 0.06,
      metalness: 0.12,
      transparent: true,
      opacity: 0.78,
      clearcoat: 0.9,
      clearcoatRoughness: 0.04,
      envMapIntensity: 1.0,
      depthWrite: false,
    }),
    interior_glass: makeInteriorGlassMaterial(T, {
      interiorGlow: look.interiorGlow ?? 0.14,
      skyTop: look.skyTop || '#d8d4ca',
      skyBottom: look.skyBottom || '#f2efe7',
    }),
    interior_glass_day: makeInteriorGlassMaterial(T, {
      interiorGlow: 0.14,
      skyTop: look.skyTop || '#d8d4ca',
      skyBottom: look.skyBottom || '#f2efe7',
    }),
    interior_glass_warm: makeInteriorGlassMaterial(T, {
      interiorGlow: 0.95,
      skyTop: look.skyTop || '#2c3a59',
      skyBottom: look.skyBottom || '#85707d',
    }),
    balcony_glass: phys('#93a4a8', {
      roughness: 0.06,
      metalness: 0.05,
      transparent: true,
      opacity: 0.24,
      clearcoat: 0.6,
      clearcoatRoughness: 0.03,
      envMapIntensity: 0.9,
      side: T.DoubleSide,
      depthWrite: false,
    }),
    interior_dark: mat('#2b2824', 0.94, 0.0),
    spandrel: mat('#343d4a', 0.55, 0.2),
    tie: mat('#6f6a60', 0.9, 0.0),
    wood: new T.MeshStandardMaterial({
      color: new T.Color('#ffffff'),
      map: woodMaps.map,
      bumpMap: woodMaps.bumpMap,
      bumpScale: 0.022,
      roughnessMap: woodMaps.roughnessMap,
      roughness: 0.82,
      metalness: 0.0,
    }),
    louver_wood: new T.MeshStandardMaterial({
      color: new T.Color('#ffffff'),
      map: louverWoodMaps.map,
      bumpMap: louverWoodMaps.bumpMap,
      bumpScale: 0.035,
      roughnessMap: louverWoodMaps.roughnessMap,
      roughness: 0.72,
      metalness: 0.0,
    }),
    acrylic: phys('#d4f1fa', {
      roughness: 0.03,
      metalness: 0.02,
      ior: 1.49,
      reflectivity: 0.92,
      clearcoat: 1.0,
      clearcoatRoughness: 0.02,
      transparent: true,
      opacity: 0.30,
      envMapIntensity: 1.75,
      side: T.DoubleSide,
      depthWrite: false,
    }),
    acrylic_rim: mat('#cfeaf0', 0.12, 0.05, 0.85),
    acrylic_edge: mat('#4dc3f0', 0.15, 0.05, 0.78, {
      emissive: new T.Color('#1da4e6'),
      emissiveIntensity: mood === 'night' ? 0.95 : (mood === 'twilight' ? 0.78 : (mood === 'golden_hour' ? 0.55 : 0.45)),
    }),
    water: phys('#52a4b5', {
      map: waterMaps.map,
      bumpMap: waterMaps.bumpMap,
      bumpScale: 0.14,
      roughness: 0.12,
      metalness: 0.02,
      ior: 1.333,
      clearcoat: 0.55,
      clearcoatRoughness: 0.10,
      transparent: true,
      opacity: 0.64,
      envMapIntensity: 0.68,
      emissive: new T.Color('#18b6d6'),
      emissiveIntensity: mood === 'night' ? 0.42 : (mood === 'twilight' ? 0.30 : (mood === 'golden_hour' ? 0.08 : 0.0)),
      side: T.DoubleSide,
      depthWrite: false,
    }),
    water_volume: phys('#2e7f91', {
      roughness: 0.10,
      metalness: 0.0,
      transparent: true,
      opacity: 0.50,
      envMapIntensity: 1.05,
      emissive: new T.Color('#15a8cc'),
      emissiveIntensity: mood === 'night' ? 0.62 : (mood === 'twilight' ? 0.46 : (mood === 'golden_hour' ? 0.14 : 0.0)),
      side: T.DoubleSide,
      depthWrite: false,
    }),
    caustics: new T.MeshBasicMaterial({
      map: causticsTex,
      transparent: true,
      opacity: mood === 'night' ? 0.65 : (mood === 'twilight' ? 0.60 : 0.50),
      blending: T.AdditiveBlending,
      depthWrite: false,
      side: T.DoubleSide,
    }),
    neoprene: mat('#1f2328', 0.88, 0.05),
    terracotta: mat('#a64d36', 0.78, 0.02),
    slate_roof: mat('#3b434d', 0.64, 0.08),
    brass: phys('#cfa24b', { roughness: 0.26, metalness: 0.78, clearcoat: 0.3, envMapIntensity: 1.5 }),
    soil_top: mat('#7d634a', 0.92, 0.0, 0.42),
    soil_deep: mat('#534336', 0.94, 0.0, 0.50),
    bedrock: mat('#3c4047', 0.90, 0.02, 0.62),
    mep_z0: mat('#0c4a8a', 0.35, 0.25),
    mep_z1: mat('#1578c7', 0.32, 0.25),
    mep_z2: mat('#25a8d9', 0.30, 0.25),
    mep_z3: mat('#4fd1e8', 0.28, 0.20),
    mep_z4: mat('#88e8f5', 0.26, 0.15),
    cab_glow: mat('#f5c97a', 0.25, 0.1, 1.0, { emissive: new T.Color('#f0b24a'), emissiveIntensity: 0.55 }),
    door_leaf: mat('#aba69d', 0.78, 0.04),
    door_jamb: mat('#8b867d', 0.85, 0.02),
    teal_steel: new T.MeshStandardMaterial({
      color: new T.Color('#0a8a77'),
      roughnessMap: metalMaps.roughnessMap,
      bumpMap: metalMaps.bumpMap,
      bumpScale: 0.008,
      roughness: 0.36,
      metalness: 0.52,
    }),
    accent: mat('#e6513b', 0.40, 0.05, 1.0, { emissive: new T.Color('#e6513b'), emissiveIntensity: 0.14 }),
    strip: mat('#008974', 0.45, 0.05, 1.0, { emissive: new T.Color('#008974'), emissiveIntensity: 0.10 }),
    crack: mat('#1a1d21', 0.70, 0.0),
    roles,
  };
}

function makeBox(T, name, pos, size, mat) {
  const geo = new T.BoxGeometry(size[0], size[1], size[2]);
  const posAttr = geo.attributes.position;
  const restPos = new Float32Array(posAttr.count * 3);
  for (let i = 0; i < posAttr.count; i++) {
    restPos[i * 3] = pos[0] + posAttr.getX(i);
    restPos[i * 3 + 1] = pos[1] + posAttr.getY(i);
    restPos[i * 3 + 2] = pos[2] + posAttr.getZ(i);
  }
  geo.setAttribute('aRestPos', new T.BufferAttribute(restPos, 3));
  const mesh = new T.Mesh(geo, mat.clone());
  mesh.name = name;
  mesh.position.set(pos[0], pos[1], pos[2]);
  mesh.castShadow = true;
  mesh.receiveShadow = true;
  return mesh;
}

function makeSagBox(T, name, pos, size, mat, sagFn, cuts = 8) {
  const geo = new T.BoxGeometry(size[0], size[1], size[2], cuts, cuts, 1);
  const posAttr = geo.attributes.position;
  const sagPositions = new Float32Array(posAttr.count * 3);
  for (let i = 0; i < posAttr.count; i++) {
    const lx = posAttr.getX(i);
    const ly = posAttr.getY(i);
    const lz = posAttr.getZ(i);
    const drop = sagFn(pos[0] + lx, pos[1] + ly, pos[2] + lz);
    sagPositions[i * 3] = lx;
    sagPositions[i * 3 + 1] = ly;
    sagPositions[i * 3 + 2] = lz - drop;
  }
  geo.morphAttributes.position = [new T.Float32BufferAttribute(sagPositions, 3)];
  const mesh = new T.Mesh(geo, mat.clone());
  mesh.name = name;
  mesh.position.set(pos[0], pos[1], pos[2]);
  mesh.castShadow = true;
  mesh.receiveShadow = true;
  mesh.updateMorphTargets();
  return mesh;
}

function makeCylinder(T, name, a, b, radius, mat, sides = 12) {
  const va = new T.Vector3(a[0], a[1], a[2]);
  const vb = new T.Vector3(b[0], b[1], b[2]);
  const dir = new T.Vector3().subVectors(vb, va);
  const len = Math.max(1e-4, dir.length());
  const geo = new T.CylinderGeometry(radius, radius, len, sides);
  const mesh = new T.Mesh(geo, mat.clone());
  mesh.name = name;
  mesh.position.copy(va).add(vb).multiplyScalar(0.5);
  mesh.quaternion.setFromUnitVectors(new T.Vector3(0, 1, 0), dir.clone().normalize());
  mesh.castShadow = true;
  mesh.receiveShadow = true;
  mesh.userData.veGrowTube = true;
  return mesh;
}

function makeTube(T, name, pts, radius, mat, closed = false) {
  const vecs = pts.map(p => new T.Vector3(p[0], p[1], p[2]));
  const curve = new T.CatmullRomCurve3(vecs, closed, 'centripetal', 0.1);
  const segs = Math.max(16, pts.length * 8);
  const geo = new T.TubeGeometry(curve, segs, radius, 10, closed);
  const mesh = new T.Mesh(geo, mat.clone());
  mesh.name = name;
  mesh.castShadow = true;
  mesh.receiveShadow = true;
  mesh.userData.veGrowTube = true;
  mesh.userData.veTotalIndices = geo.index ? geo.index.count : geo.attributes.position.count;
  return mesh;
}

function addIndexed(ctx, counts, obj, bid, tag, ...extra) {
  const key = `${bid}.${tag}`;
  const idx = counts[key] || 0;
  counts[key] = idx + 1;
  return ctx.add(obj, bid, key, `${key}.${idx}`, ...extra);
}

function buildPlinth(T, ctx, bid, at, p, mats) {
  const [w, d] = p.size;
  const h = p.height;
  const pMat = mats[p.material] || mats.plinth;
  const obj = makeBox(T, `${bid}_base`, vadd(at, [0, 0, -h / 2]), [w, d, h], pMat);
  ctx.add(obj, bid, `${bid}.base`);
}

function buildGround(T, ctx, bid, at, p, mats) {
  if (Math.abs((p.z ?? -0.46) - (-0.46)) > 0.05) {
    const s = p.size || 260;
    const obj = makeBox(T, `${bid}_ground`, vadd(at, [0, 0, p.z - 0.025]), [s, s, 0.05], mats.plinth);
    ctx.add(obj, bid, `${bid}.base`);
  }
}


function rcHeight(p) {
  const sh = Number(p.storey_h || 3.2);
  return (Number(p.ground_h) || sh) + (Number(p.storeys || 3) - 1) * sh;
}

// A roof-level pool cuts its own recess: every box of the building loses the part inside `cuts`.
function notched(T, ctx, cuts) {
  return {
    add(obj, ...tags) {
      const g = obj.geometry && obj.geometry.parameters;
      if (!g || g.width === undefined) return ctx.add(obj, ...tags);
      const c = obj.position;
      const half = [g.width / 2, g.height / 2, g.depth / 2];
      let parts = [[c.x - half[0], c.x + half[0], c.y - half[1], c.y + half[1], c.z - half[2], c.z + half[2]]];
      let cut = false;
      for (const k of cuts) {
        const next = [];
        for (const b of parts) {
          if (!(b[0] < k[1] && b[1] > k[0] && b[2] < k[3] && b[3] > k[2] && b[4] < k[5] && b[5] > k[4])) {
            next.push(b);
            continue;
          }
          cut = true;
          const rest = b.slice();
          for (let a = 0; a < 3; a++) {
            const lo = 2 * a, hi = lo + 1;
            if (rest[lo] < k[lo]) { const p = rest.slice(); p[hi] = k[lo]; next.push(p); rest[lo] = k[lo]; }
            if (rest[hi] > k[hi]) { const p = rest.slice(); p[lo] = k[hi]; next.push(p); rest[hi] = k[hi]; }
          }
        }
        parts = next;
      }
      if (!cut) return ctx.add(obj, ...tags);
      parts.filter((b) => b[1] - b[0] > 0.02 && b[3] - b[2] > 0.02 && b[5] - b[4] > 0.01).forEach((b, i) => {
        ctx.add(makeBox(T, `${obj.name}_n${i}`, [(b[0] + b[1]) / 2, (b[2] + b[3]) / 2, (b[4] + b[5]) / 2],
          [b[1] - b[0], b[3] - b[2], b[5] - b[4]], obj.material), ...tags);
      });
      return null;
    },
  };
}

function blockWorldAabb(blk) {
  const at = blk.at || [0, 0, 0];
  const p = blk.params || {};
  const t = blk.type;
  if (t === 'acrylic_pool' || t === 'bridge_bearing' || t === 'penthouse') {
    const [w, d, h] = p.size || [4, 3, 2.5];
    return [at[0] - w / 2, at[0] + w / 2, at[1] - d / 2, at[1] + d / 2, at[2], at[2] + h];
  }
  if (t === 'primitive') {
    const [w, d, h] = p.size || [1, 1, 1];
    return [at[0] - w / 2, at[0] + w / 2, at[1] - d / 2, at[1] + d / 2, at[2], at[2] + h];
  }
  if (t === 'slab') {
    const [w, d] = p.size || [6, 6];
    const h = p.thickness || 0.25;
    return [at[0] - w / 2, at[0] + w / 2, at[1] - d / 2, at[1] + d / 2, at[2], at[2] + h];
  }
  if (t === 'rc_building') {
    const gx = p.grid_x || [0, 5];
    const gy = p.grid_y || [0, 5];
    const h = rcHeight(p) + (p.roof ? 1.2 : 0.25);
    return [at[0] + Math.min(...gx) - 0.35, at[0] + Math.max(...gx) + 0.35, at[1] + Math.min(...gy) - 0.35, at[1] + Math.max(...gy) + 0.35, at[2], at[2] + h];
  }
  return null;
}

function subtractIntervals(start, end, cuts, minLen = 0.24) {
  let segs = [[start, end]];
  for (const [c0, c1] of cuts) {
    const next = [];
    for (const [a, b] of segs) {
      if (c1 <= a || c0 >= b) {
        next.push([a, b]);
      } else {
        if (c0 > a + 0.01) next.push([a, c0]);
        if (c1 < b - 0.01) next.push([c1, b]);
      }
    }
    segs = next;
  }
  return segs.filter(([a, b]) => (b - a) >= minLen);
}

function parseOpenSides(raw) {
  const s = new Set();
  for (const tok of String(raw || '').toLowerCase().split(/[\s,;]+/).filter(Boolean)) {
    if (tok === 'n' || tok === '+y' || tok === 'north') s.add('n');
    if (tok === 's' || tok === '-y' || tok === 'south') s.add('s');
    if (tok === 'e' || tok === '+x' || tok === 'east') s.add('e');
    if (tok === 'w' || tok === '-x' || tok === 'west') s.add('w');
  }
  return s;
}

function edgeCutsFromNeighbors(bid, at, axis, fixedCoord, zMin, zMax, allBlocks, pad = 0.16, typesOnly = null) {
  const cuts = [];
  for (const nb of allBlocks || []) {
    if (!nb || nb.id === bid) continue;
    if (typesOnly && !typesOnly.includes(nb.type)) continue;
    if (['arrow', 'force_arrow', 'moment_ring', 'arc_ribbon', 'map_pin', 'anchor_bars', 'text3d', 'svg_extrude', 'tube_path', 'particles', 'ground', 'ground_plane', 'plinth', 'brace_x', 'x_brace', 'seismic_waves', 'load_path'].includes(nb.type)) continue;
    const box = blockWorldAabb(nb);
    if (!box) continue;
    const [bx0, bx1, by0, by1, bz0, bz1] = box;
    if (bz1 < zMin || bz0 > zMax) continue;
    if (axis === 'x') {
      const wy = at[1] + fixedCoord;
      if (wy >= by0 - pad && wy <= by1 + pad) {
        cuts.push([bx0 - at[0] - pad, bx1 - at[0] + pad]);
      }
    } else {
      const wx = at[0] + fixedCoord;
      if (wx >= bx0 - pad && wx <= bx1 + pad) {
        cuts.push([by0 - at[1] - pad, by1 - at[1] + pad]);
      }
    }
  }
  return cuts;
}

const PIER_W = 0.3;    // pier width along the face
const PIER_OUT = 0.33;  // reach outward from the column line (slab edges stop at 0.25)

function parseFaceStyles(raw) {
  return Object.fromEntries(String(raw ?? '').split(',').filter((v) => v.includes(':')).map((v) => {
    const [face, seq] = v.split(':');
    return [face.trim(), seq.split('|').map((t) => t.trim())];
  }));
}

function buildRcBuilding(T, ctx, bid, at, p, mats, allBlocks = []) {
  const gx = p.grid_x;
  const gy = p.grid_y;
  const storeys = Math.round(p.storeys);
  const upperH = Number(p.storey_h);
  const groundH = Number(p.ground_h) || upperH;
  const height = rcHeight(p);
  const groups = String(p.bands || '').split(',').map(Number).filter((n) => n > 0);
  const groupEnds = new Set(groups.map((_, i) => groups.slice(0, i + 1).reduce((a, b) => a + b, 0) - 1));
  const pools = (allBlocks || []).filter((nb) => nb && nb.type === 'acrylic_pool').map(blockWorldAabb)
    .filter((b) => b[4] > at[2] + height * 0.5)
    .map(([ax0, ax1, ay0, ay1, az0, az1]) => [ax0 - 0.02, ax1 + 0.02, ay0 - 0.02, ay1 + 0.02, az0 - 0.02, az1 + 1.4]);
  if (pools.length) ctx = notched(T, ctx, pools);
  const [sx, sy] = cornerSigns(p.free_corner);
  const minX = Math.min(...gx), maxX = Math.max(...gx);
  const minY = Math.min(...gy), maxY = Math.max(...gy);
  const fcX = sx > 0 ? maxX : minX;
  const fcY = sy > 0 ? maxY : minY;
  const slabT = 0.22;
  const colW = 0.34;
  const beamW = 0.26, beamH = 0.30;
  const x0 = minX - 0.25, x1 = maxX + 0.25;
  const y0 = minY - 0.25, y1 = maxY + 0.25;
  const cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
  const sw = x1 - x0, sd = y1 - y0;

  const wxSpan = Math.max(0.5, Math.abs(fcX - cx));
  const wySpan = Math.max(0.5, Math.abs(fcY - cy));
  const cornerSag = (wx, wy) => {
    const ux = Math.max(0, 1 - Math.abs((wx - at[0]) - fcX) / wxSpan);
    const uy = Math.max(0, 1 - Math.abs((wy - at[1]) - fcY) / wySpan);
    return 0.16 * Math.pow(ux * uy, 1.5);
  };

  for (let s = 0; s < storeys; s++) {
    const sh = s === 0 ? groundH : upperH;
    const zBot = s === 0 ? 0 : groundH + (s - 1) * upperH;
    const zSlab = zBot + sh - slabT / 2;
    // inside a floor group the slab stops behind the facade and no beam shows
    const joint = groups.length > 0 && !groupEnds.has(s) && s < storeys - 1;
    const colH = joint ? sh - 0.006 : sh - slabT - 0.006;
    const sTags = [`${bid}.s${s}`, `${bid}.${s}`];

    // Columns
    for (let ix = 0; ix < gx.length; ix++) {
      const x = gx[ix];
      for (let iy = 0; iy < gy.length; iy++) {
        const y = gy[iy];
        const isFree = Math.abs(x - fcX) < 1e-4 && Math.abs(y - fcY) < 1e-4;
        const isEdge = !isFree && (Math.abs(x - fcX) < 1e-4 || Math.abs(y - fcY) < 1e-4) && (
          (Math.abs(x - fcX) < 1e-4 && Math.abs(y - fcY) <= Math.abs(gy[1] - gy[0]) + 1e-3) ||
          (Math.abs(y - fcY) < 1e-4 && Math.abs(x - fcX) <= Math.abs(gx[1] - gx[0]) + 1e-3)
        );
        const tag = isFree ? 'corner_col' : (isEdge ? 'edge_col' : 'inner_col');
        const cObj = makeBox(T, `${bid}_col_s${s}_${ix}_${iy}`,
          vadd(at, [x, y, zBot + colH / 2 + 0.003]), [colW, colW, colH], mats.concrete);
        ctx.add(cObj, bid, `${bid}.col`, `${bid}.${tag}`, ...sTags);
      }
    }

    // Slab with sag morph target
    const slabSize = joint ? [maxX - minX - colW - 0.02, maxY - minY - colW - 0.02, slabT] : [sw, sd, slabT];
    const sl = makeSagBox(T, `${bid}_slab_s${s}`, vadd(at, [cx, cy, zSlab]), slabSize, mats.slab, cornerSag, 8);
    ctx.add(sl, bid, `${bid}.slab`, `${bid}.corner_slab`, ...sTags);

    // Perimeter beams
    const bz = zSlab - slabT / 2 - beamH / 2 - 0.003;
    for (const y of [minY, maxY]) {
      for (let i = 0; i < gx.length - 1; i++) {
        const lx = (gx[i + 1] - gx[i]) - colW - 0.01;
        if (lx > 0.1 && !joint) {
          const mx = (gx[i] + gx[i + 1]) / 2;
          const isCb = Math.abs(y - fcY) < 1e-4 && (Math.abs(gx[i] - fcX) < 1e-4 || Math.abs(gx[i + 1] - fcX) < 1e-4);
          const bm = isCb
            ? makeSagBox(T, `${bid}_bx_s${s}_${i}_${y.toFixed(1)}`, vadd(at, [mx, y, bz]), [lx, beamW, beamH], mats.concrete, cornerSag, 8)
            : makeBox(T, `${bid}_bx_s${s}_${i}_${y.toFixed(1)}`, vadd(at, [mx, y, bz]), [lx, beamW, beamH], mats.concrete);
          ctx.add(bm, bid, `${bid}.beam`, ...(isCb ? [`${bid}.corner_beam`] : []), ...sTags);
        }
      }
    }
    for (const x of [minX, maxX]) {
      for (let j = 0; j < gy.length - 1; j++) {
        const ly = (gy[j + 1] - gy[j]) - colW - 0.01;
        if (ly > 0.1 && !joint) {
          const my = (gy[j] + gy[j + 1]) / 2;
          const isCb = Math.abs(x - fcX) < 1e-4 && (Math.abs(gy[j] - fcY) < 1e-4 || Math.abs(gy[j + 1] - fcY) < 1e-4);
          const bm = isCb
            ? makeSagBox(T, `${bid}_by_s${s}_${j}_${x.toFixed(1)}`, vadd(at, [x, my, bz]), [beamW, ly, beamH], mats.concrete, cornerSag, 8)
            : makeBox(T, `${bid}_by_s${s}_${j}_${x.toFixed(1)}`, vadd(at, [x, my, bz]), [beamW, ly, beamH], mats.concrete);
          ctx.add(bm, bid, `${bid}.beam`, ...(isCb ? [`${bid}.corner_beam`] : []), ...sTags);
        }
      }
    }

    const facadeStyle = p.facade_style || 'architectural';
    if (p.facade && facadeStyle !== 'skeleton') {
      const gz = zBot + (sh - slabT) * 0.5;
      const gh = sh - slabT - beamH - 0.06;
      if (facadeStyle === 'minimal') {
        if (gh > 0.3) {
          const gl = makeBox(T, `${bid}_gl_s${s}`, vadd(at, [fcX - sx * 0.9, fcY - sy * 0.08, gz]), [1.4, 0.03, gh], mats.glass);
          ctx.add(gl, bid, `${bid}.facade`, `${bid}.corner_glass`, ...sTags);
        }
      } else if (gh > 0.3) {
        // Architectural maquette facade: recessed dark-framed mullions, reflective glazing, and optional corner balconies
        const useBalc = p.balconies !== false && s > 0;
        const winMat = p.interior_rooms === 'off' ? mats.glass
          : (p.interior_rooms === 'warm' ? mats.interior_glass_warm
            : (p.interior_rooms === 'day' ? mats.interior_glass_day : mats.interior_glass));
        const frameMat = p.frame_material === 'wood' ? mats.louver_wood
          : (p.frame_material === 'bronze' ? mats.wood : mats.frame);
        const balcFaces = new Set(String(p.balcony_faces ?? 'n,s,e,w').split(',').map((v) => v.trim()));
        const styles = parseFaceStyles(p.face_styles);
        const styleAt = (face, k) => (styles[face] ? styles[face][k % styles[face].length]
          : (useBalc && balcFaces.has(face) ? 'balcony' : 'window'));
        const balconyOn = (face) => s > 0 && (styles[face] ? styles[face].includes('balcony')
          : useBalc && balcFaces.has(face));
        // "narrow" = one tall slot window between concrete panels; "wall" = closed panel
        const addPanelBay = (tagName, posX, posY, span, alongX, signOut, slot) => {
          const put = (name, offset, width, depth, height, z, mat, inward) => {
            const x = alongX ? posX + offset : posX - signOut * inward;
            const y = alongX ? posY - signOut * inward : posY + offset;
            const size = alongX ? [width, depth, height] : [depth, width, height];
            ctx.add(makeBox(T, `${bid}_${name}_${tagName}`, vadd(at, [x, y, z]), size, mat), bid, `${bid}.facade`, ...sTags);
          };
          const full = sh - slabT - 0.004, midZ = zBot + full / 2 + 0.002;
          // form-tie holes of exposed concrete, proud of the panel face by a hair
          const ties = (tag, offset, width) => {
            if (width < 0.22) return;
            for (const [u, v] of [[-1, -1], [1, -1], [-1, 1], [1, 1]]) {
              put(`tie_${tag}_${u}_${v}`, offset + u * width * 0.3, 0.045, 0.012, 0.045, midZ + v * full * 0.28, mats.tie, -0.163);
            }
          };
          if (!slot) {
            put('panel', 0, span - 0.015, 0.12, full, midZ, mats.concrete, -0.10);
            ties('c', 0, span);
            return;
          }
          const ww = Math.min(0.42, span * 0.3);
          const side = (span - ww) / 2;
          for (const sg of [-1, 1]) {
            put(`panel${sg}`, sg * (ww + side) / 2, side - 0.008, 0.12, full, midZ, mats.concrete, -0.10);
            ties(`${sg}`, sg * (ww + side) / 2, side);
          }
          put('slot', 0, ww, 0.025, full, midZ, winMat, -0.145);
          put('slotbar', 0, ww, 0.05, 0.05, zBot + full * 0.3, mats.frame, -0.15);
        };
        // "small" = a small window in a closed concrete panel
        const addSmallBay = (tagName, posX, posY, span, alongX, signOut) => {
          addPanelBay(tagName, posX, posY, span, alongX, signOut, false);
          const full = sh - slabT - 0.004;
          const ww = Math.min(0.55, span * 0.55), wh = full * 0.45;
          for (const [nm, w, h, depth, out, mat] of [['smallf', ww + 0.07, wh + 0.07, 0.012, 0.166, mats.frame],
            ['small', ww, wh, 0.01, 0.174, winMat]]) {
            const x = alongX ? posX : posX + signOut * out;
            const y = alongX ? posY + signOut * out : posY;
            ctx.add(makeBox(T, `${bid}_${nm}_${tagName}`, vadd(at, [x, y, zBot + full * 0.55]),
              alongX ? [w, depth, h] : [depth, w, h], mat), bid, `${bid}.facade`, ...sTags);
          }
        };
        // inside a floor group the slab zone becomes a spandrel flush with the glazing
        const addJoint = (tagName, posX, posY, span, alongX, signOut, style) => {
          if (!joint) return;
          const mat = style === 'window' || style === 'tall' ? mats.spandrel : mats.concrete;
          const x = alongX ? posX : posX + signOut * 0.11;
          const y = alongX ? posY + signOut * 0.11 : posY;
          const h = slabT + 0.02;
          ctx.add(makeBox(T, `${bid}_joint_${tagName}`, vadd(at, [x, y, zBot + sh - h / 2 - 0.004]),
            alongX ? [span - 0.01, 0.07, h] : [0.07, span - 0.01, h], mat), bid, `${bid}.facade`, ...sTags);
        };
        const winH = sh - slabT - 0.04;
        const winZ = zBot + winH / 2 + 0.01;
        const fT = 0.055; // frame bar thickness
        const addBayWindow = (tagName, posX, posY, span, alongX, isBalc, isCorner, signOut) => {
          const recess = isBalc ? 0.52 : 0.10;
          const ox = alongX ? 0 : -signOut * recess;
          const oy = alongX ? -signOut * recess : 0;
          const gxPos = posX + ox;
          const gyPos = posY + oy;
          const extra = isCorner ? [`${bid}.corner_glass`] : [];
          // Glazing pane
          const paneSz = alongX ? [span - 0.08, 0.025, winH - 0.06] : [0.025, span - 0.08, winH - 0.06];
          const pane = makeBox(T, `${bid}_win_${tagName}`, vadd(at, [gxPos, gyPos, winZ]), paneSz, winMat);
          pane.castShadow = false;
          ctx.add(pane, bid, `${bid}.facade`, ...extra, ...sTags);
          // Center vertical mullion + horizontal transom
          const mSz = alongX ? [fT, 0.07, winH - 0.02] : [0.07, fT, winH - 0.02];
          ctx.add(makeBox(T, `${bid}_mul_${tagName}`, vadd(at, [gxPos, gyPos, winZ]), mSz, frameMat), bid, `${bid}.facade`, ...sTags);
          const trZ = s === 0 ? (zBot + winH * 0.72) : (zBot + winH * 0.34);
          const tSz = alongX ? [span - 0.04, 0.065, fT * 0.85] : [0.065, span - 0.04, fT * 0.85];
          ctx.add(makeBox(T, `${bid}_trn_${tagName}`, vadd(at, [gxPos, gyPos, trZ]), tSz, frameMat), bid, `${bid}.facade`, ...sTags);
          // Side jambs
          for (const sideSign of [-1, 1]) {
            const jx = alongX ? gxPos + sideSign * (span * 0.5 - fT * 0.6) : gxPos;
            const jy = alongX ? gyPos : gyPos + sideSign * (span * 0.5 - fT * 0.6);
            ctx.add(makeBox(T, `${bid}_jmb_${tagName}_${sideSign > 0 ? 'p' : 'n'}`, vadd(at, [jx, jy, winZ]), mSz, frameMat), bid, `${bid}.facade`, ...sTags);
          }
          // Balcony glass railing along outer edge
          if (isBalc) {
            const railH = Math.min(0.95, winH * 0.44);
            const railZ = zBot + railH / 2 + 0.02;
            const rx = alongX ? posX : posX + signOut * 0.02;
            const ry = alongX ? posY + signOut * 0.02 : posY;
            const rPaneSz = alongX ? [span - 0.06, 0.022, railH - 0.05] : [0.022, span - 0.06, railH - 0.05];
            const rPane = makeBox(T, `${bid}_balg_${tagName}`, vadd(at, [rx, ry, railZ]), rPaneSz, mats.balcony_glass);
            rPane.castShadow = false;
            ctx.add(rPane, bid, `${bid}.facade`, `${bid}.balcony`, ...sTags);
            const topBarSz = alongX ? [span - 0.04, 0.05, 0.04] : [0.05, span - 0.04, 0.04];
            ctx.add(makeBox(T, `${bid}_balr_${tagName}`, vadd(at, [rx, ry, zBot + railH + 0.02]), topBarSz, mats.frame), bid, `${bid}.facade`, `${bid}.balcony`, ...sTags);
          }
        };

        // "louver" = window bay with vertical warm-wood architectural louver screen on one side
        const addLouverBay = (tagName, posX, posY, span, alongX, isCorner, signOut) => {
          addBayWindow(tagName, posX, posY, span, alongX, false, isCorner, signOut);
          const lSpan = Math.min(span * 0.42, 0.85);
          const nSlats = Math.max(3, Math.min(6, Math.round(lSpan / 0.13)));
          const baseOff = -span * 0.5 + lSpan * 0.5 + 0.05;
          for (let k = 0; k < nSlats; k++) {
            const u = baseOff - lSpan * 0.45 + (lSpan * 0.9 * k) / Math.max(1, nSlats - 1);
            const lx = alongX ? posX + u : posX + signOut * 0.02;
            const ly = alongX ? posY + signOut * 0.02 : posY + u;
            const lSz = alongX ? [0.045, 0.11, winH - 0.02] : [0.11, 0.045, winH - 0.02];
            ctx.add(makeBox(T, `${bid}_lvr_${tagName}_${k}`, vadd(at, [lx, ly, winZ]), lSz, mats.wood), bid, `${bid}.facade`, ...sTags);
          }
        };

        // "tall" = full-width glazing above a dark spandrel band, the slender window of a curtain bay
        const addTallBay = (tagName, posX, posY, span, alongX, isCorner, signOut) => {
          const put = (name, offset, width, depth, height, z, mat, inward, extra = []) => {
            const x = alongX ? posX + offset : posX - signOut * inward;
            const y = alongX ? posY - signOut * inward : posY + offset;
            const size = alongX ? [width, depth, height] : [depth, width, height];
            const obj = makeBox(T, `${bid}_${name}_${tagName}`, vadd(at, [x, y, z]), size, mat);
            if (mat === winMat) obj.castShadow = false;
            ctx.add(obj, bid, `${bid}.facade`, ...extra, ...sTags);
          };
          const full = sh - slabT - 0.004;
          const spH = full * 0.16;
          const glassH = full - spH - 0.02;
          const glassZ = zBot + spH + glassH / 2 + 0.01;
          put('tall', 0, span - 0.05, 0.025, glassH, glassZ, winMat, -0.145, isCorner ? [`${bid}.corner_glass`] : []);
          put('tallmul', 0, 0.045, 0.06, glassH, glassZ, mats.frame, -0.15);
          for (const sg of [-1, 1]) put(`talljmb${sg}`, sg * (span / 2 - 0.03), 0.05, 0.07, glassH, glassZ, mats.frame, -0.15);
          put('spandrel', 0, span - 0.015, 0.05, spH, zBot + spH / 2 + 0.01, mats.spandrel, -0.145);
          put('sill', 0, span - 0.02, 0.07, 0.035, zBot + spH + 0.01, mats.frame, -0.15);
        };

        // Front/Back facades along X (at minY and maxY)
        for (const [yVal, signY, sideTag] of [[minY, -1, 's'], [maxY, 1, 'n']]) {
          for (let i = 0; i < gx.length - 1; i++) {
            const span = (gx[i + 1] - gx[i]) - colW - 0.01;
            if (span > 0.25) {
              const mx = (gx[i] + gx[i + 1]) / 2;
              const isCornerBay = (i === 0 || i === gx.length - 2);
              const isFreeC = Math.abs(yVal - fcY) < 1e-4 && (Math.abs(gx[i] - fcX) < 1e-4 || Math.abs(gx[i + 1] - fcX) < 1e-4);
              // Recessed balcony bays stop short of the corner so perpendicular panes do not cross.
              const style = styleAt(sideTag, i);
              addJoint(`${sideTag}${s}_${i}`, mx, yVal, span, true, signY, style);
              if (style === 'small') {
                addSmallBay(`${sideTag}${s}_${i}`, mx, yVal, span, true, signY);
                continue;
              }
              if (style === 'narrow' || style === 'wall') {
                addPanelBay(`${sideTag}${s}_${i}`, mx, yVal, span, true, signY, style === 'narrow');
                continue;
              }
              if (style === 'louver') {
                addLouverBay(`${sideTag}${s}_${i}`, mx, yVal, span, true, isFreeC, signY);
                continue;
              }
              if (style === 'tall') {
                addTallBay(`${sideTag}${s}_${i}`, mx, yVal, span, true, isFreeC, signY);
                continue;
              }
              // one style for a whole face keeps balconies on the corner bays; a bay list is taken literally
              const fb = balconyOn(sideTag) && style === 'balcony';
              const deep = fb && (isCornerBay || styles[sideTag]?.length > 1);
              const lo = fb && i === 0 ? 0.35 : 0, hi = fb && i === gx.length - 2 ? 0.35 : 0;
              addBayWindow(`${sideTag}${s}_${i}`, mx + (lo - hi) / 2, yVal, span - lo - hi, true, deep, isFreeC, signY);
            }
          }
        }
        // Left/Right facades along Y (at minX and maxX)
        for (const [xVal, signX, sideTag] of [[minX, -1, 'w'], [maxX, 1, 'e']]) {
          for (let j = 0; j < gy.length - 1; j++) {
            const span = (gy[j + 1] - gy[j]) - colW - 0.01;
            if (span > 0.25) {
              const my = (gy[j] + gy[j + 1]) / 2;
              const isCornerBay = (j === 0 || j === gy.length - 2);
              const isFreeC = Math.abs(xVal - fcX) < 1e-4 && (Math.abs(gy[j] - fcY) < 1e-4 || Math.abs(gy[j + 1] - fcY) < 1e-4);
              const style = styleAt(sideTag, j);
              addJoint(`${sideTag}${s}_${j}`, xVal, my, span, false, signX, style);
              if (style === 'small') {
                addSmallBay(`${sideTag}${s}_${j}`, xVal, my, span, false, signX);
                continue;
              }
              if (style === 'narrow' || style === 'wall') {
                addPanelBay(`${sideTag}${s}_${j}`, xVal, my, span, false, signX, style === 'narrow');
                continue;
              }
              if (style === 'louver') {
                addLouverBay(`${sideTag}${s}_${j}`, xVal, my, span, false, isFreeC, signX);
                continue;
              }
              if (style === 'tall') {
                addTallBay(`${sideTag}${s}_${j}`, xVal, my, span, false, isFreeC, signX);
                continue;
              }
              const fb = balconyOn(sideTag) && style === 'balcony';
              const deep = fb && (isCornerBay || styles[sideTag]?.length > 1);
              const lo = fb && j === 0 ? 0.35 : 0, hi = fb && j === gy.length - 2 ? 0.35 : 0;
              addBayWindow(`${sideTag}${s}_${j}`, xVal, my + (lo - hi) / 2, span - lo - hi, false, deep, isFreeC, signX);
            }
          }
        }
        // Dark interior room backing box so glazing has realistic architectural depth
        // The backing must sit behind the deepest glazing plane, or it swallows the recessed windows.
        const inset = ['n', 's', 'e', 'w'].some(balconyOn) ? 1.8 : 1.15;
        const inW = Math.max(0.4, sw - inset);
        const inD = Math.max(0.4, sd - inset);
        const backing = makeBox(T, `${bid}_back_s${s}`, vadd(at, [cx, cy, zBot + colH / 2 + 0.004]), [inW, inD, colH - 0.04], mats.interior_dark);
        ctx.add(backing, bid, `${bid}.interior`, ...sTags);
      }
    }

    if (p.piers) {
      // Vertical piers standing proud of the slab edges; a pier that would pierce a pool or bearing is left out.
      const solids = (allBlocks || []).filter((nb) => nb && ['acrylic_pool', 'bridge_bearing'].includes(nb.type))
        .map(blockWorldAabb);
      const pier = (tag, x, y, w, d) => {
        const lo = vadd(at, [x - w / 2, y - d / 2, zBot]);
        const hi = vadd(at, [x + w / 2, y + d / 2, zBot + sh]);
        if (solids.some(([ax0, ax1, ay0, ay1, az0, az1]) => lo[0] < ax1 && hi[0] > ax0
          && lo[1] < ay1 && hi[1] > ay0 && lo[2] < az1 && hi[2] > az0)) return;
        ctx.add(makeBox(T, `${bid}_pier_s${s}_${tag}`, vadd(at, [x, y, zBot + sh / 2]), [w, d, sh - 0.006], mats.concrete),
          bid, `${bid}.pier`, `${bid}.facade`, ...sTags);
      };
      const lastX = gx.length - 1, lastY = gy.length - 1;
      for (let i = 1; i < lastX; i++) {
        pier(`s${i}`, gx[i], minY - PIER_OUT / 2, PIER_W, PIER_OUT);
        pier(`n${i}`, gx[i], maxY + PIER_OUT / 2, PIER_W, PIER_OUT);
      }
      for (let j = 1; j < lastY; j++) {
        pier(`w${j}`, minX - PIER_OUT / 2, gy[j], PIER_OUT, PIER_W);
        pier(`e${j}`, maxX + PIER_OUT / 2, gy[j], PIER_OUT, PIER_W);
      }
      const half = PIER_W / 2, side = PIER_OUT + half;
      for (const [x, ox] of [[minX, -1], [maxX, 1]]) {
        for (const [y, oy] of [[minY, -1], [maxY, 1]]) {
          pier(`c${ox}${oy}`, x + ox * (PIER_OUT - half) / 2, y + oy * (PIER_OUT - half) / 2, side, side);
        }
      }
    }

    const coreX = cx - sx * (sw * 0.22);
    const coreY = cy - sy * (sd * 0.22);
    const coreObj = makeBox(T, `${bid}_core_s${s}`, vadd(at, [coreX, coreY, zBot + colH / 2 + 0.003]), [1.1, 0.22, colH], mats.concrete);
    ctx.add(coreObj, bid, `${bid}.core`, ...sTags);

    const intObj = makeBox(T, `${bid}_int_s${s}`, vadd(at, [cx, cy, zBot + colH / 2 + 0.003]), [0.14, Math.max(0.8, sd * 0.35), colH - 0.04], mats.slab);
    ctx.add(intObj, bid, `${bid}.interior`, ...sTags);
  }

  const top = [`${bid}.s${storeys - 1}`, `${bid}.${storeys - 1}`]; // the roof rides on the top storey
  if (p.pitched_roof) {
    const roofTop = height;
    const pitch = Number(p.roof_pitch || 0.36);
    const over = 0.42;
    const spanX = sw + over * 2;
    const spanY = sd + over * 2;
    const rise = Math.max(0.8, sd * pitch);
    const roofMat = p.roof_color === 'slate' ? mats.slate_roof
      : (p.roof_color === 'concrete' ? mats.concrete : mats.terracotta);
    // Triangular gable prism extruded along X (ridge runs along X)
    const gShape = new T.Shape();
    gShape.moveTo(-sd / 2, 0);
    gShape.lineTo(sd / 2, 0);
    gShape.lineTo(0, rise);
    gShape.closePath();
    const gGeo = new T.ExtrudeGeometry(gShape, { depth: sw, bevelEnabled: false });
    gGeo.translate(0, 0, -sw / 2);
    gGeo.rotateY(Math.PI / 2);
    // rotateY(+pi/2): (x,y,z)->(z, y, -x), then rotateX(+pi/2) -> (z, x, y)
    gGeo.rotateX(Math.PI / 2);
    const gable = new T.Mesh(gGeo, mats.concrete);
    gable.name = `${bid}_gable_wall`;
    gable.position.set(at[0] + cx, at[1] + cy, at[2] + roofTop + 0.04);
    gable.castShadow = true; gable.receiveShadow = true;
    ctx.add(gable, bid, `${bid}.roof`, ...top);
    // Two sloped roof panels overhanging front & back
    const slopeLen = Math.hypot(spanY / 2, rise + 0.18);
    const tilt = Math.atan2(rise, sd / 2);
    for (const [tag, sy] of [['s', -1], ['n', 1]]) {
      const panel = makeBox(T, `${bid}_roof_slope_${tag}`, [0, 0, 0], [spanX, slopeLen, 0.16], roofMat);
      panel.rotation.x = sy * (-tilt);
      panel.position.set(at[0] + cx, at[1] + cy + sy * (spanY / 4), at[2] + roofTop + rise / 2 + 0.12);
      ctx.add(panel, bid, `${bid}.roof`, ...top);
    }
    ctx.add(makeBox(T, `${bid}_roof_ridge`, vadd(at, [cx, cy, roofTop + rise + 0.22]), [spanX + 0.06, 0.26, 0.18], roofMat), bid, `${bid}.roof`, ...top);
  } else if (p.roof) {
    const roofTop = height;
    const rz = roofTop + 0.20;
    const ph = 0.36, pt = 0.16;
    const zRoofMin = at[2] + roofTop - 0.5;
    const zRoofMax = at[2] + roofTop + ph + 1.25;
    const parapetEdges = [
      ['n', 'x', y1 - pt / 2 - 0.01, x0 + 0.02, x1 - 0.02],
      ['s', 'x', y0 + pt / 2 + 0.01, x0 + 0.02, x1 - 0.02],
      ['e', 'y', x1 - pt / 2 - 0.01, y0 + pt + 0.02, y1 - pt - 0.02],
      ['w', 'y', x0 + pt / 2 + 0.01, y0 + pt + 0.02, y1 - pt - 0.02],
    ];
    for (const [nm, axis, fixed, a0, a1] of parapetEdges) {
      const cuts = edgeCutsFromNeighbors(bid, at, axis, fixed, zRoofMin, zRoofMax, allBlocks, 0.08, ['acrylic_pool']);
      const segs = subtractIntervals(a0, a1, cuts, 0.15);
      segs.forEach(([s0, s1], idx) => {
        const mid = (s0 + s1) / 2;
        const len = s1 - s0;
        const pos = axis === 'x' ? [mid, fixed, rz] : [fixed, mid, rz];
        const sz = axis === 'x' ? [len, pt, ph] : [pt, len, ph];
        ctx.add(makeBox(T, `${bid}_parapet_${nm}_${idx}`, vadd(at, pos), sz, mats.concrete), bid, `${bid}.roof`, ...top);
      });
    }
    if (p.roof_deck && p.roof_deck !== 'none') {
      const deckMat = p.roof_deck === 'wood' ? mats.wood : mats.slab;
      const deckObj = makeBox(T, `${bid}_roof_deck`, vadd(at, [cx, cy, roofTop + 0.045]), [sw - pt * 2 - 0.06, sd - pt * 2 - 0.06, 0.07], deckMat);
      ctx.add(deckObj, bid, `${bid}.roof`, `${bid}.deck`, ...top);
    }
    if (p.roof_railing) {
      const rBase = roofTop + ph + 0.02;
      const rH = 0.92;
      const rT = 0.035;
      const inset = pt * 0.5 + 0.02;
      const rx0 = x0 + inset, rx1 = x1 - inset, ry0 = y0 + inset, ry1 = y1 - inset;
      const openSides = parseOpenSides(p.railing_open_sides);
      const railEdges = [
        ['n', 'x', ry1, rx0, rx1],
        ['s', 'x', ry0, rx0, rx1],
        ['e', 'y', rx1, ry0, ry1],
        ['w', 'y', rx0, ry0, ry1],
      ];
      for (const [nm, axis, fixed, a0, a1] of railEdges) {
        if (openSides.has(nm)) continue;
        const cuts = edgeCutsFromNeighbors(bid, at, axis, fixed, zRoofMin, zRoofMax, allBlocks, 0.18, null);
        const segs = subtractIntervals(a0, a1, cuts, 0.25);
        segs.forEach(([s0, s1], si) => {
          const mid = (s0 + s1) / 2;
          const len = s1 - s0;
          const topPos = axis === 'x' ? [mid, fixed, rBase + rH] : [fixed, mid, rBase + rH];
          const midPos = axis === 'x' ? [mid, fixed, rBase + rH * 0.52] : [fixed, mid, rBase + rH * 0.52];
          const glass = p.railing_style !== 'metal';
          const metal = glass ? mats.steel : mats.frame;
          const topSz = axis === 'x' ? [len, rT, rT] : [rT, len, rT];
          const midSz = axis === 'x' ? [len, rT * 0.7, rT * 0.7] : [rT * 0.7, len, rT * 0.7];
          ctx.add(makeBox(T, `${bid}_rrail_${nm}_${si}`, vadd(at, topPos), topSz, metal), bid, `${bid}.roof`, `${bid}.railing`, ...top);
          if (glass) {
            const gPos = axis === 'x' ? [mid, fixed, rBase + rH * 0.48] : [fixed, mid, rBase + rH * 0.48];
            const gSz = axis === 'x' ? [len, 0.016, rH * 0.86] : [0.016, len, rH * 0.86];
            const pane = makeBox(T, `${bid}_rglass_${nm}_${si}`, vadd(at, gPos), gSz, mats.balcony_glass);
            pane.castShadow = false;
            ctx.add(pane, bid, `${bid}.roof`, `${bid}.railing`, ...top);
          } else {
            ctx.add(makeBox(T, `${bid}_rrail_${nm}m_${si}`, vadd(at, midPos), midSz, metal), bid, `${bid}.roof`, `${bid}.railing`, ...top);
          }
          const nPosts = Math.max(2, Math.round(len / 1.35) + 1);
          for (let i = 0; i < nPosts; i++) {
            const c = s0 + len * (i / (nPosts - 1));
            const pPos = axis === 'x' ? [c, fixed, rBase + rH / 2] : [fixed, c, rBase + rH / 2];
            ctx.add(makeBox(T, `${bid}_rpost_${nm}_${si}_${i}`, vadd(at, pPos), [rT, rT, rH], metal), bid, `${bid}.roof`, `${bid}.railing`, ...top);
          }
        });
      }
    }
  }
}

function buildWallOpening(T, ctx, bid, at, p, mats, namePrefix = null, extraTags = []) {
  const pfx = namePrefix || bid;
  const [w, h] = p.size;
  const t = p.thickness;
  const [ox, oz, ow, oh] = p.opening;
  const leftW = Math.max(0.08, (ox - ow / 2) - (-w / 2));
  const rightW = Math.max(0.08, (w / 2) - (ox + ow / 2));
  const parts = [
    ['left', [-w / 2 + leftW / 2, 0, h / 2], [leftW - 0.004, t, h]],
    ['right', [w / 2 - rightW / 2, 0, h / 2], [rightW - 0.004, t, h]],
  ];
  if (oz > 0.05) parts.push(['sill', [ox, 0, oz / 2], [ow, t, oz - 0.004]]);
  const topH = h - (oz + oh);
  if (topH > 0.05) parts.push(['lintel', [ox, 0, oz + oh + topH / 2], [ow, t, topH - 0.004]]);

  const lintelSag = (wx) => {
    const u = Math.max(0, 1 - Math.abs((wx - at[0]) - ox) / Math.max(0.1, ow / 2));
    return 0.06 * u * u;
  };
  for (const [tag, pos, sz] of parts) {
    const obj = tag === 'lintel'
      ? makeSagBox(T, `${pfx}_wall_${tag}`, vadd(at, pos), sz, mats.concrete, lintelSag, 6)
      : makeBox(T, `${pfx}_wall_${tag}`, vadd(at, pos), sz, mats.concrete);
    ctx.add(obj, bid, `${bid}.wall`, ...extraTags);
  }
  if (p.fill !== 'void') {
    const fw = Number(p.frame || 0);
    if (fw > 0) {
      const fy = p.recess;
      const frames = [
        ['top', [ox, fy, oz + oh - fw / 2], [ow, fw * 1.4, fw]],
        ['bot', [ox, fy, oz + fw / 2], [ow, fw * 1.4, fw]],
        ['left', [ox - ow / 2 + fw / 2, fy, oz + oh / 2], [fw, fw * 1.4, Math.max(0.02, oh - 2 * fw)]],
        ['right', [ox + ow / 2 - fw / 2, fy, oz + oh / 2], [fw, fw * 1.4, Math.max(0.02, oh - 2 * fw)]],
      ];
      for (const [ftag, fpos, fsz] of frames) {
        ctx.add(makeBox(T, `${pfx}_frame_${ftag}`, vadd(at, fpos), fsz, mats.steel), bid, `${bid}.frame`, ...extraTags);
      }
    }
    const mat = p.fill === 'glass' ? mats.glass : mats.wood;
    const thick = p.fill === 'glass' ? 0.025 : 0.06;
    const pane = makeBox(T, `${pfx}_fill`, vadd(at, [ox, p.recess, oz + oh / 2]),
      [ow - 2 * fw - 0.01, thick, oh - 2 * fw - 0.01], mat);
    ctx.add(pane, bid, p.fill === 'glass' ? `${bid}.glass` : `${bid}.frame`, ...extraTags);
  }
}

function buildPenthouse(T, ctx, bid, at, p, mats) {
  const [w, d, h] = p.size;
  const t = 0.18;
  const parts = [
    ['back', [0, d / 2 - t / 2, h / 2], [w, t, h]],
    ['left', [-w / 2 + t / 2, 0, h / 2], [t, d - 2 * t - 0.01, h]],
    ['right', [w / 2 - t / 2, 0, h / 2], [t, d - 2 * t - 0.01, h]],
    ['roof', [0, 0, h + 0.08], [w + 0.16, d + 0.16, 0.14]],
  ];
  for (const [tag, pos, sz] of parts) {
    ctx.add(makeBox(T, `${bid}_${tag}`, vadd(at, pos), sz, mats.concrete), bid, tag === 'roof' ? `${bid}.roof` : `${bid}.wall`);
  }
  if (p.window) {
    const share = Number(p.window_w || 0);
    const ow = share ? Math.min(w - 2 * t - 0.14, w * share) : w * 0.55;
    const [oz, oh] = share ? [h * 0.06, h * 0.72] : [h * 0.25, h * 0.5];
    if (share) {
      const panes = Math.max(2, Math.round(ow / 0.65));
      for (let i = 1; i < panes; i++) {
        ctx.add(makeBox(T, `${bid}_pmul_${i}`, vadd(at, [-ow / 2 + (ow * i) / panes, -d / 2 + 0.11, oz + oh / 2]),
          [0.05, 0.1, oh], mats.frame), bid, `${bid}.window`, `${bid}.frame`);
      }
    }
    buildWallOpening(T, ctx, bid, vadd(at, [0, -d / 2 + t / 2, 0]), {
      size: [w - 2 * t - 0.02, h], thickness: t,
      opening: [0, oz, ow, oh], fill: 'glass', recess: 0.05, frame: 0.04,
    }, mats, `${bid}_front`, [`${bid}.window`]);
  } else {
    ctx.add(makeBox(T, `${bid}_front`, vadd(at, [0, -d / 2 + t / 2, h / 2]), [w, t, h], mats.concrete), bid, `${bid}.wall`);
  }
  // Recessed roof parapet rim on top of penthouse roof (architectural detail)
  const rRimH = 0.14, rRimT = 0.12;
  ctx.add(makeBox(T, `${bid}_rcurb_n`, vadd(at, [0, d / 2 - rRimT / 2, h + 0.15 + rRimH / 2]), [w, rRimT, rRimH], mats.concrete), bid, `${bid}.roof`);
  ctx.add(makeBox(T, `${bid}_rcurb_s`, vadd(at, [0, -d / 2 + rRimT / 2, h + 0.15 + rRimH / 2]), [w, rRimT, rRimH], mats.concrete), bid, `${bid}.roof`);
  ctx.add(makeBox(T, `${bid}_rcurb_e`, vadd(at, [w / 2 - rRimT / 2, 0, h + 0.15 + rRimH / 2]), [rRimT, d - 2 * rRimT, rRimH], mats.concrete), bid, `${bid}.roof`);
  ctx.add(makeBox(T, `${bid}_rcurb_w`, vadd(at, [-w / 2 + rRimT / 2, 0, h + 0.15 + rRimH / 2]), [rRimT, d - 2 * rRimT, rRimH], mats.concrete), bid, `${bid}.roof`);

  if (p.roof_hatch) {
    ctx.add(makeBox(T, `${bid}_hatch`, vadd(at, [0, d * 0.08, h + 0.21]), [w * 0.42, d * 0.2, 0.12], mats.concrete), bid, `${bid}.roof`);
  }

  if (p.door) {
    const side = p.door_side || 'e';
    const count = Math.max(1, Math.min(2, Math.round(p.doors || 1)));
    const dw = Math.min(0.88, ((side === 'e' || side === 'w') ? d : w) * 0.24);
    const dh = Math.min(2.05, h * 0.80);
    const baseOff = Number(p.door_offset || 0.0);
    const offsets = count === 2 ? [-0.26, 0.24] : [baseOff];
    offsets.forEach((frac, idx) => {
      if (side === 'e' || side === 'w') {
        const sg = side === 'e' ? 1 : -1;
        const sx = sg * (w / 2 + 0.005);
        const sy = d * frac;
        ctx.add(makeBox(T, `${bid}_door_frame_${idx}`, vadd(at, [sx, sy, dh / 2 + 0.01]), [0.10, dw + 0.14, dh + 0.08], mats.door_jamb), bid, `${bid}.door`);
        ctx.add(makeBox(T, `${bid}_door_leaf_${idx}`, vadd(at, [sx + sg * 0.03, sy, dh / 2 + 0.01]), [0.06, dw, dh], mats.door_leaf), bid, `${bid}.door`);
      } else {
        const sg = side === 'n' ? 1 : -1;
        const sy = sg * (d / 2 + 0.005);
        const sx = w * frac;
        ctx.add(makeBox(T, `${bid}_door_frame_${idx}`, vadd(at, [sx, sy, dh / 2 + 0.01]), [dw + 0.14, 0.10, dh + 0.08], mats.door_jamb), bid, `${bid}.door`);
        ctx.add(makeBox(T, `${bid}_door_leaf_${idx}`, vadd(at, [sx, sy + sg * 0.03, dh / 2 + 0.01]), [dw, 0.06, dh], mats.door_leaf), bid, `${bid}.door`);
      }
    });
  }
}

function buildRebarCage(T, ctx, bid, at, p, mats) {
  const counts = {};
  const a = vadd(at, p.a), b = vadd(at, p.b);
  const [sw, sh] = p.section;
  const dx = b[0] - a[0], dy = b[1] - a[1], dz = b[2] - a[2];
  const len = Math.max(0.2, Math.hypot(dx, dy, dz));
  const ux = dx / len, uy = dy / len;
  const px = -uy, py = ux;
  for (const [rowName, count, zOff] of [['top', Math.round(p.top), sh / 2], ['bot', Math.round(p.bottom), -sh / 2]]) {
    for (let i = 0; i < count; i++) {
      const frac = count > 1 ? (i / Math.max(1, count - 1) - 0.5) : 0;
      const off = [px * frac * sw, py * frac * sw, zOff];
      addIndexed(ctx, counts, makeCylinder(T, `${bid}_${rowName}_${i}`, vadd(a, off), vadd(b, off), 0.022, mats.rebar, 10), bid, 'bars');
    }
  }
  const steps = Math.max(2, Math.floor(len / p.stirrup_step));
  for (let k = 0; k <= steps; k++) {
    const u = k / steps;
    const cx = a[0] + dx * u, cy = a[1] + dy * u, cz = a[2] + dz * u;
    const pts = [
      [cx - px * sw / 2, cy - py * sw / 2, cz - sh / 2],
      [cx + px * sw / 2, cy + py * sw / 2, cz - sh / 2],
      [cx + px * sw / 2, cy + py * sw / 2, cz + sh / 2],
      [cx - px * sw / 2, cy - py * sw / 2, cz + sh / 2],
    ];
    addIndexed(ctx, counts, makeTube(T, `${bid}_st_${k}`, pts, 0.014, mats.steel, true), bid, 'stirrups');
  }
}

function buildAnchorBars(T, ctx, bid, at, p, mats) {
  const counts = {};
  const pts = p.path.map(pt => vadd(at, pt));
  const cnt = Math.round(p.count);
  for (let i = 0; i < cnt; i++) {
    const off = (i - (cnt - 1) / 2) * (p.radius * 3.0);
    const shifted = pts.map(q => [q[0], q[1] + off, q[2]]);
    addIndexed(ctx, counts, makeTube(T, `${bid}_bar_${i}`, shifted, p.radius, mats.roles.restraint, false), bid, 'bar');
  }
}

function buildSteelJacket(T, ctx, bid, at, p, mats) {
  const counts = {};
  const [cx, cy, cz] = vadd(at, p.column);
  const h = Number(p.height);
  const r = 0.22;
  ctx.add(makeBox(T, `${bid}_base`, [cx, cy, cz + 0.03], [0.62, 0.62, 0.06], mats.steel), bid, `${bid}.base`);
  const corners = [[-1, -1], [1, -1], [1, 1], [-1, 1]];
  for (let i = 0; i < corners.length; i++) {
    const [sx, sy] = corners[i];
    addIndexed(ctx, counts, makeBox(T, `${bid}_ang_${i}`, [cx + sx * r, cy + sy * r, cz + h / 2 + 0.04],
      [0.06, 0.06, h - 0.08], mats.steel), bid, 'angles');
  }
  const nb = Math.round(p.battens);
  for (let k = 0; k < nb; k++) {
    const z = cz + (k + 0.5) * h / nb;
    const sides = [
      ['n', [cx, cy + r + 0.035, z], [2 * r + 0.06, 0.025, 0.10]],
      ['s', [cx, cy - r - 0.035, z], [2 * r + 0.06, 0.025, 0.10]],
      ['e', [cx + r + 0.035, cy, z], [0.025, 2 * r + 0.06, 0.10]],
      ['w', [cx - r - 0.035, cy, z], [0.025, 2 * r + 0.06, 0.10]],
    ];
    for (const [side, pos, sz] of sides) {
      addIndexed(ctx, counts, makeBox(T, `${bid}_bat_${k}_${side}`, pos, sz, mats.steel), bid, 'battens');
      const bOff = (side === 'n' || side === 'e') ? 0.02 : -0.02;
      const bPos = (side === 'n' || side === 's') ? [pos[0], pos[1] + bOff, z] : [pos[0] + bOff, pos[1], z];
      addIndexed(ctx, counts, makeBox(T, `${bid}_bolt_${k}_${side}`, bPos, [0.035, 0.035, 0.035], mats.accent), bid, 'bolts');
    }
  }
}

function buildXBrace(T, ctx, bid, at, p, mats) {
  const counts = {};
  const [[x0, y0], [x1, y1]] = p.bay;
  const z0 = Number(p.z0), sh = Number(p.storey_h), storeys = Math.round(p.storeys);
  const mat = mats.roles.restraint;
  for (let s = 0; s < storeys; s++) {
    const za = z0 + s * sh + 0.08;
    const zb = z0 + (s + 1) * sh - 0.08;
    const p00 = vadd(at, [x0, y0, za]), p10 = vadd(at, [x1, y1, za]);
    const p01 = vadd(at, [x0, y0, zb]), p11 = vadd(at, [x1, y1, zb]);
    addIndexed(ctx, counts, makeCylinder(T, `${bid}_d1_s${s}`, p00, p11, 0.065, mat, 12), bid, 'bars');
    addIndexed(ctx, counts, makeCylinder(T, `${bid}_d2_s${s}`, p10, p01, 0.065, mat, 12), bid, 'bars');
    if (p.gusset) {
      const dxB = Math.abs(x1 - x0), dyB = Math.abs(y1 - y0);
      const gSize = dxB >= dyB ? [0.30, 0.035, 0.30] : [0.035, 0.30, 0.30];
      for (const [gn, gp] of [['g00', p00], ['g10', p10], ['g01', p01], ['g11', p11]]) {
        addIndexed(ctx, counts, makeBox(T, `${bid}_${gn}_s${s}`, gp, gSize, mats.steel), bid, 'gussets');
      }
    }
  }
  const posts = [[x0, y0], [x1, y1]];
  for (let i = 0; i < posts.length; i++) {
    const [px, py] = posts[i];
    addIndexed(ctx, counts, makeCylinder(T, `${bid}_post_${i}`, vadd(at, [px, py, z0]),
      vadd(at, [px, py, z0 + storeys * sh]), 0.07, mats.steel, 12), bid, 'posts');
  }
}

function buildGlazingHead(T, ctx, bid, at, p, mats) {
  const w = Number(p.width);
  ctx.add(makeBox(T, `${bid}_slab`, vadd(at, [0, 0, 1.48]), [w + 0.3, 0.45, 0.24], mats.slab), bid, `${bid}.slab`);
  ctx.add(makeBox(T, `${bid}_track`, vadd(at, [0, 0, 1.30]), [w + 0.08, 0.14, 0.10], mats.frame), bid, `${bid}.track`);
  const gap = p.mode === 'sliding' ? 0.06 : 0.005;
  const paneH = 1.20 - gap;
  ctx.add(makeBox(T, `${bid}_pane`, vadd(at, [0, 0, paneH / 2 + 0.02]), [w, 0.03, paneH], mats.glass), bid, `${bid}.pane`);
  if (p.mode === 'sliding') {
    ctx.add(makeBox(T, `${bid}_strip`, vadd(at, [0, 0, 1.22]), [w, 0.05, 0.04], mats.strip), bid, `${bid}.strip`);
  } else {
    const crPts = [
      vadd(at, [0, -0.02, 1.18]),
      vadd(at, [-0.25, -0.02, 0.85]),
      vadd(at, [0.15, -0.02, 0.52]),
      vadd(at, [-0.10, -0.02, 0.25]),
    ];
    ctx.add(makeTube(T, `${bid}_cracks`, crPts, 0.012, mats.crack, false), bid, `${bid}.cracks`);
  }
}

function buildForceArrow(T, ctx, bid, at, p, mats) {
  const a = vadd(at, p.a), b = vadd(at, p.b);
  const mat = mats.roles[p.role] || mats.roles.load;
  const va = new T.Vector3(...a), vb = new T.Vector3(...b);
  const dir = new T.Vector3().subVectors(vb, va);
  const len = Math.max(0.1, dir.length());
  const u = dir.length() > 1e-6 ? dir.clone().normalize() : new T.Vector3(1, 0, 0);
  const t = Number(p.thickness || 1);
  const form = p.form || 'flat';
  if (form !== 'round') {
    // Extruded flat 2D architectural block arrow oriented cleanly in 3D
    const width = 0.18 * t;
    const thick = Math.max(0.055, 0.085 * t);
    const w = width * 0.5, hw = width * 1.15;
    const shape = new T.Shape();
    if (p.double_headed) {
      const head = Math.min(len * 0.34, width * 1.8);
      const n0 = head, n1 = Math.max(head + 0.01, len - head);
      shape.moveTo(0, 0);
      shape.lineTo(hw, n0); shape.lineTo(w, n0);
      shape.lineTo(w, n1); shape.lineTo(hw, n1);
      shape.lineTo(0, len);
      shape.lineTo(-hw, n1); shape.lineTo(-w, n1);
      shape.lineTo(-w, n0); shape.lineTo(-hw, n0);
      shape.closePath();
    } else {
      const head = Math.min(len * 0.42, width * 2.0);
      const neck = Math.max(0.02, len - head);
      shape.moveTo(-w, 0);
      shape.lineTo(w, 0);
      shape.lineTo(w, neck);
      shape.lineTo(hw, neck);
      shape.lineTo(0, len);
      shape.lineTo(-hw, neck);
      shape.lineTo(-w, neck);
      shape.closePath();
    }
    const bevel = Math.min(thick * 0.14, width * 0.08);
    const geo = new T.ExtrudeGeometry(shape, {
      depth: thick, bevelEnabled: true,
      bevelThickness: bevel, bevelSize: bevel, bevelSegments: 2,
    });
    geo.translate(0, 0, -thick * 0.5);
    const face = p.face || 'auto';
    const ref = face === 'front' ? new T.Vector3(0, -1, 0)
      : (face === 'up' ? new T.Vector3(0, 0, 1)
        : (Math.abs(u.z) < 0.7 ? new T.Vector3(0, 0, 1) : new T.Vector3(0, -1, 0)));
    let xAxis = new T.Vector3().crossVectors(u, ref);
    if (xAxis.lengthSq() < 1e-6) xAxis = new T.Vector3().crossVectors(u, new T.Vector3(1, 0, 0));
    xAxis.normalize();
    const zAxis = new T.Vector3().crossVectors(xAxis, u).normalize();
    const arr = new T.Mesh(geo, mat.clone());
    arr.name = `${bid}_arr`;
    arr.position.copy(va);
    arr.quaternion.setFromRotationMatrix(new T.Matrix4().makeBasis(xAxis, u, zAxis));
    arr.castShadow = true;
    arr.receiveShadow = true;
    arr.userData.veGrowX = true;
    ctx.add(arr, bid, `${bid}.stem`, `${bid}.tip`);
    return;
  }
  const headLen = Math.min(0.45 * t, len * 0.32 * Math.min(t, 1.6));
  const shaftEnd = va.clone().addScaledVector(u, Math.max(0.05, len - headLen));
  const stem = makeCylinder(T, `${bid}_stem`, a, [shaftEnd.x, shaftEnd.y, shaftEnd.z], 0.065 * t, mat, 12);
  const tipGeo = new T.ConeGeometry(0.15 * t, headLen, 14);
  const tip = new T.Mesh(tipGeo, mat.clone());
  tip.name = `${bid}_tip`;
  tip.position.copy(shaftEnd).add(vb).multiplyScalar(0.5);
  tip.quaternion.setFromUnitVectors(new T.Vector3(0, 1, 0), u);
  tip.castShadow = true;
  ctx.add(stem, bid, `${bid}.stem`);
  ctx.add(tip, bid, `${bid}.tip`);
}

function buildMomentRing(T, ctx, bid, at, p, mats) {
  const c = vadd(at, p.centre);
  const r = Number(p.radius);
  const pts = [];
  for (let k = 0; k <= 24; k++) {
    const ang = ((-140 + 280 * k / 24) * Math.PI) / 180;
    if (p.axis === 'z') pts.push([c[0] + r * Math.cos(ang), c[1] + r * Math.sin(ang), c[2]]);
    else if (p.axis === 'y') pts.push([c[0] + r * Math.cos(ang), c[1], c[2] + r * Math.sin(ang)]);
    else pts.push([c[0], c[1] + r * Math.cos(ang), c[2] + r * Math.sin(ang)]);
  }
  ctx.add(makeTube(T, `${bid}_ring`, pts, 0.04, mats.roles.compression, false), bid, `${bid}.ring`);
}

function buildArcRibbon(T, ctx, bid, at, p, mats) {
  const c = vadd(at, p.centre);
  const r = Number(p.radius);
  const a0 = Number(p.a0), a1 = Number(p.a1);
  const pts = [];
  const segs = 24;
  for (let k = 0; k <= segs; k++) {
    const deg = a0 + (a1 - a0) * (k / segs);
    const rad = (deg * Math.PI) / 180;
    pts.push([c[0] + r * Math.cos(rad), c[1] + r * Math.sin(rad), c[2]]);
  }
  const body = makeTube(T, `${bid}_arc_body`, pts, 0.06, mats.roles.compression, false);
  const last = new T.Vector3(...pts[pts.length - 1]);
  const prev = new T.Vector3(...pts[pts.length - 2]);
  const dir = new T.Vector3().subVectors(last, prev).normalize();
  const head = new T.Mesh(new T.ConeGeometry(0.14, 0.30, 12), mats.roles.compression.clone());
  head.name = `${bid}_arc_head`;
  head.position.copy(last);
  head.quaternion.setFromUnitVectors(new T.Vector3(0, 1, 0), dir);
  ctx.add(body, bid, `${bid}.body`);
  ctx.add(head, bid, `${bid}.head`);
}

function buildMapPin(T, ctx, bid, at, p, mats) {
  const headPos = vadd(at, p.at);
  const footPos = [headPos[0], headPos[1], at[2] + p.foot_z];
  const mat = mats.roles[p.role] || mats.roles.load;
  const stem = makeCylinder(T, `${bid}_stem`, footPos, headPos, 0.04, mat, 12);
  const ball = new T.Mesh(new T.SphereGeometry(0.14, 16, 12), mat.clone());
  ball.name = `${bid}_ball`;
  ball.position.set(headPos[0], headPos[1], headPos[2]);
  ball.castShadow = true;
  ctx.add(stem, bid, `${bid}.stem`);
  ctx.add(ball, bid, `${bid}.ball`);
}


function seededRand(seed) {
  let s = (Number(seed) || 42) >>> 0;
  return () => {
    s = (1664525 * s + 1013904223) >>> 0;
    return s / 4294967296;
  };
}

function buildGlbModel(T, ctx, bid, at, p, mats) {
  const [w, d, h] = p.size || [1, 1, 1];
  const m = makeBox(T, `${bid}_glb_proxy`, vadd(at, [0, 0, h / 2]), [w, d, h], mats.steel);
  m.userData.veGlbFile = p.file || 'model.glb';
  m.userData.veGlbSize = [w, d, h];
  ctx.add(m, bid, `${bid}.mesh`);
}

function buildText3D(T, ctx, bid, at, p, mats) {
  const [w, d, h] = p.size || [2, 0.2, 0.6];
  const mat = mats.roles[p.role] || mats.roles.load;
  const txt = String(p.text || 'VE');
  const count = Math.max(1, Math.min(16, txt.length));
  const cw = w / count;
  const counts = {};
  for (let i = 0; i < count; i++) {
    const x = -w / 2 + cw * (i + 0.5);
    addIndexed(ctx, counts, makeBox(T, `${bid}_ch_${i}`, vadd(at, [x, 0, h / 2]), [cw * 0.78, d, h], mat), bid, 'glyphs');
  }
}

function buildSvgExtrude(T, ctx, bid, at, p, mats) {
  const [w, d, h] = p.size || [1.6, 0.15, 1.6];
  const mat = mats.roles[p.role] || mats.roles.restraint;
  ctx.add(makeBox(T, `${bid}_svg`, vadd(at, [0, 0, h / 2]), [w, d, h], mat), bid, `${bid}.shape`);
}

function buildPrimitive(T, ctx, bid, at, p, mats) {
  const [w, d, h] = p.size || [1, 1, 1];
  const matChoice = p.material && p.material !== 'role' && mats[p.material] ? mats[p.material] : (mats.roles[p.role] || mats.roles.load);
  const mat = matChoice.clone();
  let geo;
  if (p.shape === 'sphere') geo = new T.SphereGeometry(Math.max(w, d, h) * 0.5, 24, 16);
  else if (p.shape === 'cylinder') { geo = new T.CylinderGeometry(w * 0.5, w * 0.5, h, 24); geo.rotateX(Math.PI / 2); }
  else if (p.shape === 'cone') { geo = new T.ConeGeometry(w * 0.5, h, 24); geo.rotateX(Math.PI / 2); }
  else if (p.shape === 'torus') geo = new T.TorusGeometry(w * 0.4, Math.min(w, h) * 0.14, 16, 32);
  else geo = new T.BoxGeometry(w, d, h);
  const mesh = new T.Mesh(geo, mat);
  mesh.name = `${bid}_prim`;
  mesh.position.set(at[0], at[1], at[2] + h / 2);
  mesh.castShadow = true;
  mesh.receiveShadow = true;
  ctx.add(mesh, bid, `${bid}.body`);
}

function buildLathe(T, ctx, bid, at, p, mats) {
  const pts = (p.profile || [[0.2, 0], [0.5, 0.5], [0.3, 1.2]]).map(([r, z]) => new T.Vector2(r, z));
  const geo = new T.LatheGeometry(pts, Math.max(8, Math.round(p.segments || 24)));
  geo.rotateX(Math.PI / 2);
  const mesh = new T.Mesh(geo, (mats.roles[p.role] || mats.roles.tension).clone());
  mesh.name = `${bid}_lathe`;
  mesh.position.set(at[0], at[1], at[2]);
  mesh.castShadow = true;
  mesh.receiveShadow = true;
  ctx.add(mesh, bid, `${bid}.body`);
}

function buildTubePath(T, ctx, bid, at, p, mats) {
  const pts = (p.points || [[0, 0, 0.2], [1, 0, 1]]).map(q => vadd(at, q));
  const r = Number(p.radius || 0.06), mat = mats.roles[p.role] || mats.roles.tension;
  if (!p.head) {
    ctx.add(makeTube(T, `${bid}_tube`, pts, r, mat, false), bid, `${bid}.tube`);
    return;
  }
  const end = new T.Vector3(...pts[pts.length - 1]);
  const dir = new T.Vector3().subVectors(end, new T.Vector3(...pts[pts.length - 2]));
  const headLen = Math.min(r * 5.4, dir.length() * 0.8);
  dir.normalize();
  const neck = end.clone().addScaledVector(dir, -headLen * 0.9);
  ctx.add(makeTube(T, `${bid}_tube`, [...pts.slice(0, -1), [neck.x, neck.y, neck.z]], r, mat, false), bid, `${bid}.tube`);
  const tip = new T.Mesh(new T.ConeGeometry(r * 3.0, headLen, 14), mat.clone());
  tip.name = `${bid}_head`;
  tip.position.copy(end).addScaledVector(dir, -headLen / 2);
  tip.quaternion.setFromUnitVectors(new T.Vector3(0, 1, 0), dir);
  tip.castShadow = true;
  ctx.add(tip, bid, `${bid}.tube`);
}

function buildInstances(T, ctx, bid, at, p, mats) {
  const counts = {};
  const n = Math.max(1, Math.round(p.count || 6));
  const sp = Number(p.spacing || 0.8);
  const [w, d, h] = p.size || [0.25, 0.25, 0.5];
  const cols = Math.max(1, Math.ceil(Math.sqrt(n)));
  for (let i = 0; i < n; i++) {
    let x = 0, y = 0;
    if (p.layout === 'circle') {
      const a = (2 * Math.PI * i) / n;
      x = Math.cos(a) * sp;
      y = Math.sin(a) * sp;
    } else if (p.layout === 'line') {
      x = (i - (n - 1) / 2) * sp;
    } else {
      const r = Math.floor(i / cols), c = i % cols;
      x = (c - (cols - 1) / 2) * sp;
      y = (r - (Math.ceil(n / cols) - 1) / 2) * sp;
    }
    addIndexed(ctx, counts, makeBox(T, `${bid}_inst_${i}`, vadd(at, [x, y, h / 2]), [w, d, h], mats.steel), bid, 'items');
  }
}

function buildParticles(T, ctx, bid, at, p, mats) {
  const counts = {};
  const rng = seededRand(p.seed ?? 42);
  const [sw, sd, sh] = p.spread || [2, 2, 2];
  const r = Number(p.radius || 0.05);
  const n = Math.max(1, Math.round(p.count || 24));
  const mat = mats.roles[p.role] || mats.roles.load;
  for (let i = 0; i < n; i++) {
    const pos = vadd(at, [(rng() - 0.5) * sw, (rng() - 0.5) * sd, rng() * sh]);
    const mesh = new T.Mesh(new T.SphereGeometry(r, 10, 8), mat.clone());
    mesh.name = `${bid}_pt_${i}`;
    mesh.position.set(pos[0], pos[1], pos[2]);
    addIndexed(ctx, counts, mesh, bid, 'dots');
  }
}

function buildDeviceMockup(T, ctx, bid, at, p, mats) {
  const [w, d, h] = p.size || [0.75, 0.08, 1.55];
  ctx.add(makeBox(T, `${bid}_body`, vadd(at, [0, 0, h / 2]), [w, d, h], mats.frame), bid, `${bid}.body`);
  ctx.add(makeBox(T, `${bid}_screen`, vadd(at, [0, -d / 2 - 0.005, h / 2]), [w * 0.9, 0.01, h * 0.9], mats.glass), bid, `${bid}.screen`);
  if (p.kind === 'laptop') {
    ctx.add(makeBox(T, `${bid}_kb`, vadd(at, [0, -h * 0.35, 0.03]), [w, h * 0.7, 0.05], mats.steel), bid, `${bid}.body`);
  }
}

function buildChart3D(T, ctx, bid, at, p, mats) {
  const counts = {};
  const vals = (p.values || [1, 2, 1.5]).map(Number);
  const w = Number(p.width || 3.2);
  const mat = mats.roles[p.role] || mats.roles.tension;
  ctx.add(makeBox(T, `${bid}_base`, vadd(at, [0, 0, 0.04]), [w + 0.3, 0.5, 0.08], mats.plinth), bid, `${bid}.base`);
  const bw = (w / Math.max(1, vals.length)) * 0.65;
  const step = w / Math.max(1, vals.length);
  const linePts = [];
  for (let i = 0; i < vals.length; i++) {
    const x = -w / 2 + step * (i + 0.5);
    const vh = Math.max(0.05, vals[i]);
    if (p.kind === 'line') {
      linePts.push(vadd(at, [x, 0, 0.08 + vh]));
    } else {
      addIndexed(ctx, counts, makeBox(T, `${bid}_bar_${i}`, vadd(at, [x, 0, 0.08 + vh / 2]), [bw, 0.28, vh], mat), bid, 'bars');
    }
  }
  if (p.kind === 'line' && linePts.length >= 2) {
    ctx.add(makeTube(T, `${bid}_line`, linePts, 0.05, mat, false), bid, `${bid}.bars`);
  }
}

function buildAcrylicPool(T, ctx, bid, at, p, mats, allBlocks = []) {
  const [L, W, H] = p.size || [10.0, 3.2, 2.8];
  const wt = Number(p.wall_thick ?? 0.20);
  const bt = Number(p.bottom_thick ?? 0.30);
  const wLvl = Math.max(0.1, Math.min(0.96, Number(p.water_level ?? 0.82)));
  const cutaway = Boolean(p.cutaway);
  const hiEdge = Boolean(p.highlight_edges);
  const inW = Math.max(0.2, W - 2 * wt);
  const inH = Math.max(0.2, H - bt);
  const waterH = inH * wLvl;

  // Transparent cast-acrylic bottom slab
  const bot = makeBox(T, `${bid}_bottom`, vadd(at, [0, 0, bt / 2]), [L, W, bt], mats.acrylic);
  bot.castShadow = false;
  ctx.add(bot, bid, `${bid}.bottom`);

  // Side transparent acrylic walls (North +Y, South -Y)
  for (const [side, sy] of [['n', W / 2 - wt / 2], ['s', -W / 2 + wt / 2]]) {
    const wall = makeBox(T, `${bid}_wall_${side}`, vadd(at, [0, sy, bt + inH / 2]), [L, wt, inH], mats.acrylic);
    wall.castShadow = false;
    ctx.add(wall, bid, `${bid}.walls`);
    // Crisp specular top acrylic rim strip
    const rim = makeBox(T, `${bid}_rim_${side}`, vadd(at, [0, sy, H + 0.012]), [L, wt + 0.01, 0.028], hiEdge ? mats.acrylic_edge : mats.acrylic);
    rim.castShadow = false;
    ctx.add(rim, bid, `${bid}.rim`);
  }

  // End walls (unless cutaway opens front/left section)
  if (!cutaway) {
    for (const [endTag, ex] of [['w', -L / 2 + wt / 2], ['e', L / 2 - wt / 2]]) {
      const ew = makeBox(T, `${bid}_end_${endTag}`, vadd(at, [ex, 0, bt + inH / 2]), [wt, inW, inH], mats.acrylic);
      ew.castShadow = false;
      ctx.add(ew, bid, `${bid}.walls`);
    }
  } else {
    // Glowing or crisp U-channel section cross-section highlight frame at cutaway plane
    const edgeMat = hiEdge ? mats.acrylic_edge : mats.roles.tension;
    const cx = -L / 2 + 0.02;
    const eT = 0.06;
    ctx.add(makeBox(T, `${bid}_u_bot`, vadd(at, [cx, 0, bt / 2]), [eT, W + 0.02, bt + 0.02], edgeMat), bid, `${bid}.rim`);
    ctx.add(makeBox(T, `${bid}_u_n`, vadd(at, [cx, W / 2 - wt / 2, bt + inH / 2]), [eT, wt + 0.02, inH], edgeMat), bid, `${bid}.rim`);
    ctx.add(makeBox(T, `${bid}_u_s`, vadd(at, [cx, -W / 2 + wt / 2, bt + inH / 2]), [eT, wt + 0.02, inH], edgeMat), bid, `${bid}.rim`);
  }

  // Polished cast-acrylic edges: without them the clear walls vanish against a light backdrop
  if (!hiEdge) {
    const e = 0.045;
    for (const sy of [-1, 1]) {
      for (const [tag, y, z] of [['top_o', W / 2, H], ['top_i', W / 2 - wt, H], ['bot', W / 2, 0]]) {
        const bar = makeBox(T, `${bid}_edge_${tag}_${sy}`, vadd(at, [0, sy * y, z]), [L, e, e], mats.acrylic_rim);
        bar.castShadow = false;
        ctx.add(bar, bid, `${bid}.rim`);
      }
      for (const sx of [-1, 1]) {
        const post = makeBox(T, `${bid}_edge_post_${sx}_${sy}`, vadd(at, [sx * (L / 2), sy * (W / 2), H / 2]), [e, e, H], mats.acrylic_rim);
        post.castShadow = false;
        ctx.add(post, bid, `${bid}.rim`);
      }
    }
  }

  // Translucent aqua water volume + rippled animated water surface
  const waterLen = cutaway ? L - 0.08 : L - 2 * wt - 0.04;
  const vol = makeBox(T, `${bid}_water_vol`, vadd(at, [0, 0, bt + waterH / 2]), [waterLen, inW - 0.02, waterH - 0.02], mats.water_volume);
  vol.castShadow = false;
  ctx.add(vol, bid, `${bid}.water`);

  const surfGeo = new T.PlaneGeometry(waterLen, inW - 0.02, 24, 10);
  // Gentle 3D surface wave displacement
  const posAttr = surfGeo.attributes.position;
  for (let i = 0; i < posAttr.count; i++) {
    const px = posAttr.getX(i);
    const py = posAttr.getY(i);
    const wz = Math.sin(px * 1.4 + py * 0.9) * 0.035 + Math.cos(px * 0.8 - py * 1.7) * 0.025;
    posAttr.setZ(i, wz);
  }
  surfGeo.computeVertexNormals();
  const surfMat = mats.water.clone();
  if (surfMat.map) { surfMat.map = surfMat.map.clone(); surfMat.map.needsUpdate = true; }
  if (surfMat.bumpMap) { surfMat.bumpMap = surfMat.bumpMap.clone(); surfMat.bumpMap.needsUpdate = true; }
  const surf = new T.Mesh(surfGeo, surfMat);
  surf.name = `${bid}_water_surface`;
  surf.position.set(at[0], at[1], at[2] + bt + waterH);
  surf.castShadow = false;
  surf.receiveShadow = false;
  surf.userData.veAnimateUv = [0.035, 0.022];
  ctx.add(surf, bid, `${bid}.water`);

  // Light network on the surface itself, the strongest water cue from above
  const topMat = mats.caustics.clone();
  topMat.map = topMat.map.clone();
  topMat.map.repeat.set(Math.max(1, Math.round(waterLen / 3)), 1);
  topMat.map.needsUpdate = true;
  topMat.opacity = 0.28;
  const top = new T.Mesh(new T.PlaneGeometry(waterLen, inW - 0.02), topMat);
  top.name = `${bid}_caustics_surface`;
  top.position.set(at[0], at[1], at[2] + bt + waterH + 0.07);
  top.userData.veAnimateUv = [0.02, -0.015];
  ctx.add(top, bid, `${bid}.caustics`);

  // Subtle Voronoi water caustics shimmering on the acrylic floor inside the pool
  const floorCaustMat = mats.caustics.clone();
  if (floorCaustMat.map) { floorCaustMat.map = floorCaustMat.map.clone(); floorCaustMat.map.needsUpdate = true; }
  const floorCaust = new T.Mesh(new T.PlaneGeometry(waterLen * 0.96, inW * 0.92), floorCaustMat);
  floorCaust.name = `${bid}_caustics_floor`;
  floorCaust.position.set(at[0], at[1], at[2] + bt + 0.02);
  floorCaust.userData.veAnimateUv = [-0.025, 0.018];
  ctx.add(floorCaust, bid, `${bid}.caustics`);

  // Optional submerged entry steps at pool ends (off by default so acrylic pool stays crystal-clear)
  if (p.steps === true && L > 4.0) {
    const nSteps = 5;
    const stepD = 0.34;
    const stepH = (waterH * 0.96) / nSteps;
    const ends = (cutaway ? [1] : [-1, 1]).filter((d) => ({ w: -1, e: 1 }[p.steps_end] ?? d) === d);
    for (const dir of ends) {
      for (let k = 0; k < nSteps; k++) {
        const sH = stepH * (nSteps - k);
        const sx = dir * (L / 2 - wt - stepD * (k + 0.5) - 0.02);
        const st = makeBox(T, `${bid}_step_${dir > 0 ? 'e' : 'w'}_${k}`, vadd(at, [sx, 0, bt + sH / 2]), [stepD - 0.04, inW - 0.06, sH], mats.pool_tile);
        ctx.add(st, bid, `${bid}.steps`);
      }
    }
  }

  // Optional 3-sided concrete U-cradle saddles at both ends (bottom + end cap + front/back lateral restraint cheeks)
  if (p.end_cradles) {
    const cLen = Math.max(1.8, Math.min(2.6, L * 0.18));
    const cWall = Math.max(0.95, cLen * 0.46);
    const cBot = 0.62;
    const cSide = 0.42;
    const cH = H + 0.22;
    const spanY = W + 2 * cSide;
    for (const [endTag, sx] of [['w', -1], ['e', 1]]) {
      // Sculptural L-shaped concrete saddle with 45-degree chamfered lower haunch (extruded along Y)
      const xOut = sx * (L / 2 + 0.25);
      const xIn = sx * (L / 2 + 0.25 - cLen);
      const xNeck = sx * (L / 2 + 0.25 - cWall);
      const zBot = -cBot;
      const zHaunchTop = Math.min(H * 0.56, cLen - cWall + 0.35);
      const zHaunchBot = 0.18;
      const pts = sx < 0
        ? [[xOut, zBot], [xIn, zBot], [xIn, zHaunchBot], [xNeck, zHaunchTop], [xNeck, cH], [xOut, cH]]
        : [[xOut, zBot], [xOut, cH], [xNeck, cH], [xNeck, zHaunchTop], [xIn, zHaunchBot], [xIn, zBot]];
      const shape = new T.Shape();
      shape.moveTo(pts[0][0], pts[0][1]);
      for (let i = 1; i < pts.length; i++) shape.lineTo(pts[i][0], pts[i][1]);
      shape.closePath();
      const geo = new T.ExtrudeGeometry(shape, { depth: spanY, bevelEnabled: true, bevelThickness: 0.04, bevelSize: 0.04, bevelSegments: 2 });
      // Rotate from XY-extrude(+Z) into XZ-profile extruded along Y
      geo.translate(0, 0, -spanY / 2);
      geo.rotateX(Math.PI / 2);
      // After rotateX(+pi/2): (x, y, z) -> (x, -z, y), so shape's y (which is Z) maps to +Z and extrude z maps to -Y
      const mesh = new T.Mesh(geo, mats.concrete);
      mesh.name = `${bid}_cradle_saddle_${endTag}`;
      mesh.position.set(at[0], at[1], at[2]);
      mesh.castShadow = true;
      mesh.receiveShadow = true;
      ctx.add(mesh, bid, `${bid}.rim`);
    }
  }

  // Stone coping where the pool is sunk into a roof deck
  if (p.coping !== false) {
    const cw = 0.28, ch = 0.08, z = at[2] + H + 0.012 - ch / 2 + 0.02;
    for (const blk of allBlocks) {
      if (blk.type !== 'rc_building') continue;
      const [bx0, bx1, by0, by1, , bz1] = blockWorldAabb(blk);
      const x0 = Math.max(bx0 + 0.3, at[0] - L / 2), x1 = Math.min(bx1 - 0.3, at[0] + L / 2);
      const y0 = Math.max(by0 + 0.3, at[1] - W / 2), y1 = Math.min(by1 - 0.3, at[1] + W / 2);
      if (x1 - x0 < 0.3 || y1 - y0 < 0.3 || bz1 < at[2]) continue;
      for (const [k, y] of [['s', at[1] - W / 2 - cw / 2], ['n', at[1] + W / 2 + cw / 2]]) {
        ctx.add(makeBox(T, `${bid}_coping_${blk.id}_${k}`, [(x0 + x1) / 2, y, z], [x1 - x0, cw, ch], mats.stone), bid, `${bid}.rim`);
      }
      for (const [k, x, sg] of [['w', at[0] - L / 2, -1], ['e', at[0] + L / 2, 1]]) {
        if (x > bx0 + 0.3 && x < bx1 - 0.3) {
          ctx.add(makeBox(T, `${bid}_coping_${blk.id}_${k}`, [x + sg * cw / 2, at[1], z], [cw, W + 2 * cw, ch], mats.stone), bid, `${bid}.rim`);
        }
      }
    }
  }

  // Projected water caustics on the plinth below (caustics_drop: -1 = find it, 0 = off, else metres)
  let drop = Number(p.caustics_drop ?? -1);
  if (drop < 0) {
    const tops = allBlocks.filter((b) => b.type === 'plinth' && b.at[2] < at[2]).map((b) => b.at[2]);
    drop = tops.length ? at[2] - Math.max(...tops) : 0;
  }
  if (drop > 0.1) {
    const dropMat = mats.caustics.clone();
    dropMat.opacity = 0.42;
    if (dropMat.map) { dropMat.map = dropMat.map.clone(); dropMat.map.needsUpdate = true; }
    const dropMesh = new T.Mesh(new T.PlaneGeometry(L * 0.92, W * 1.45), dropMat);
    dropMesh.name = `${bid}_caustics_plinth`;
    dropMesh.position.set(at[0], at[1], at[2] - drop + 0.02);
    dropMesh.userData.veAnimateUv = [0.028, -0.020];
    ctx.add(dropMesh, bid, `${bid}.caustics`);
  }
}

function buildBridgeBearing(T, ctx, bid, at, p, mats) {
  const [W, D, H] = p.size || [1.2, 1.2, 0.7];
  const accentMat = p.role === 'restraint' ? mats.teal_steel : (mats.roles[p.role] || mats.teal_steel);
  const plateH = H * 0.16;
  const padH = H * 0.22;
  const rockerH = H - plateH * 2 - padH;
  if (p.style === 'pot') {
    const rOuter = Math.min(W, D) * 0.40;
    const rInner = rOuter * 0.80;
    ctx.add(makeBox(T, `${bid}_base_plate`, vadd(at, [0, 0, plateH / 2]), [W, D, plateH], mats.steel), bid, `${bid}.base_plate`);
    const bOffX = W * 0.38, bOffY = D * 0.38, boltR = Math.min(W, D) * 0.05;
    let bi = 0;
    for (const sx of [-1, 1]) {
      for (const sy of [-1, 1]) {
        ctx.add(makeCylinder(T, `${bid}_bbolt_${bi}`, vadd(at, [sx * bOffX, sy * bOffY, plateH]), vadd(at, [sx * bOffX, sy * bOffY, plateH + boltR * 1.5]), boltR, mats.steel, 6), bid, `${bid}.bolts`);
        ctx.add(makeCylinder(T, `${bid}_tbolt_${bi}`, vadd(at, [sx * bOffX, sy * bOffY, H - plateH - boltR * 1.2]), vadd(at, [sx * bOffX, sy * bOffY, H - plateH]), boltR, mats.steel, 6), bid, `${bid}.bolts`);
        bi++;
      }
    }
    const potH = (H - 2 * plateH) * 0.56;
    const ringH = (H - 2 * plateH) * 0.16;
    const pistonH = (H - 2 * plateH) - potH - ringH;
    ctx.add(makeCylinder(T, `${bid}_pot`, vadd(at, [0, 0, plateH]), vadd(at, [0, 0, plateH + potH]), rOuter, mats.steel, 24), bid, `${bid}.slider`);
    ctx.add(makeCylinder(T, `${bid}_pad`, vadd(at, [0, 0, plateH + potH]), vadd(at, [0, 0, plateH + potH + ringH]), rInner * 1.03, mats.neoprene, 24), bid, `${bid}.pad`);
    ctx.add(makeCylinder(T, `${bid}_piston`, vadd(at, [0, 0, plateH + potH + ringH]), vadd(at, [0, 0, H - plateH]), rInner, mats.steel, 24), bid, `${bid}.slider`);
    ctx.add(makeBox(T, `${bid}_top_plate`, vadd(at, [0, 0, H - plateH / 2]), [W * 0.96, D * 0.96, plateH], mats.steel), bid, `${bid}.top_plate`);
    if (p.recess) {
      const wt = Math.max(0.10, Math.min(W, D) * 0.14);
      ctx.add(makeBox(T, `${bid}_seat`, vadd(at, [0, 0, -wt * 0.5]), [W + wt * 2.2, D + wt * 1.4, wt], mats.concrete), bid, `${bid}.base_plate`);
    }
    return;
  }

  // Base anchor plate
  ctx.add(makeBox(T, `${bid}_base_plate`, vadd(at, [0, 0, plateH / 2]), [W, D, plateH], accentMat), bid, `${bid}.base_plate`);

  // 4 corner anchor hex bolts (bottom & top)
  const bOffX = W * 0.38, bOffY = D * 0.38;
  const boltR = Math.min(W, D) * 0.055;
  let bi = 0;
  for (const sx of [-1, 1]) {
    for (const sy of [-1, 1]) {
      const b1 = makeCylinder(T, `${bid}_bbolt_${bi}`, vadd(at, [sx * bOffX, sy * bOffY, plateH]), vadd(at, [sx * bOffX, sy * bOffY, plateH + boltR * 1.6]), boltR, mats.steel, 6);
      ctx.add(b1, bid, `${bid}.bolts`);
      const b2 = makeCylinder(T, `${bid}_tbolt_${bi}`, vadd(at, [sx * bOffX, sy * bOffY, H]), vadd(at, [sx * bOffX, sy * bOffY, H + boltR * 1.4]), boltR, mats.steel, 6);
      ctx.add(b2, bid, `${bid}.bolts`);
      bi++;
    }
  }

  // Dark elastomeric / PTFE sliding pad
  ctx.add(makeBox(T, `${bid}_pad`, vadd(at, [0, 0, plateH + padH / 2]), [W * 0.78, D * 0.78, padH], mats.neoprene), bid, `${bid}.pad`);

  // Machined steel rocker clevis + hinge pin
  const zMid = plateH + padH + rockerH / 2;
  const alongX = (p.slide_axis || 'x') === 'x';
  const pinA = alongX ? [0, -D * 0.34, zMid] : [-W * 0.34, 0, zMid];
  const pinB = alongX ? [0, D * 0.34, zMid] : [W * 0.34, 0, zMid];
  const pin = makeCylinder(T, `${bid}_pin`, vadd(at, pinA), vadd(at, pinB), Math.min(rockerH * 0.38, Math.min(W, D) * 0.18), mats.steel, 16);
  ctx.add(pin, bid, `${bid}.slider`);

  for (const sgn of [-1, 1]) {
    const cPos = alongX ? [0, sgn * D * 0.24, zMid] : [sgn * W * 0.24, 0, zMid];
    const cSz = alongX ? [W * 0.48, D * 0.14, rockerH] : [W * 0.14, D * 0.48, rockerH];
    ctx.add(makeBox(T, `${bid}_cheek_${sgn > 0 ? 'p' : 'n'}`, vadd(at, cPos), cSz, mats.steel), bid, `${bid}.slider`);
  }

  // Upper teal-coated bearing saddle plate
  ctx.add(makeBox(T, `${bid}_top_plate`, vadd(at, [0, 0, H - plateH / 2]), [W * 0.94, D * 0.94, plateH], accentMat), bid, `${bid}.top_plate`);

  // Optional recessed concrete bearing pocket / corbel seat
  if (p.recess) {
    const wt = Math.max(0.10, Math.min(W, D) * 0.14);
    const padX = W + wt * 2.2, padY = D + wt * 1.4;
    const pocketH = H * 1.15;
    ctx.add(makeBox(T, `${bid}_seat`, vadd(at, [0, 0, -wt * 0.5]), [padX, padY, wt], mats.concrete), bid, `${bid}.base_plate`);
    ctx.add(makeBox(T, `${bid}_pocket_back`, vadd(at, [0, D * 0.5 + wt * 0.45, pocketH * 0.5 - wt * 0.5]), [padX, wt * 0.9, pocketH + wt], mats.concrete), bid, `${bid}.base_plate`);
    for (const sx of [-1, 1]) {
      ctx.add(makeBox(T, `${bid}_pocket_side_${sx > 0 ? 'p' : 'n'}`, vadd(at, [sx * (W * 0.5 + wt * 0.6), 0, pocketH * 0.5 - wt * 0.5]), [wt, padY, pocketH + wt], mats.concrete), bid, `${bid}.base_plate`);
    }
  }
}


function buildFoundationPiles(T, ctx, bid, at, p, mats) {
  const [W, D] = p.size || [18.0, 14.0];
  const mt = Number(p.mat_thick ?? 1.6);
  const pd = Number(p.pile_depth ?? 14.0);
  const pr = Number(p.pile_radius ?? 0.48);
  const [nx, ny] = (p.pile_grid || [4, 3]).map((v) => Math.max(1, Math.round(v)));
  // Concrete mat raft slab with top flush at Z=0
  ctx.add(makeBox(T, `${bid}_mat`, vadd(at, [0, 0, -mt / 2]), [W, D, mt], mats.concrete), bid, `${bid}.mat`);
  // Deep cylindrical piles grid
  const padX = Math.max(pr * 2.2, W * 0.10);
  const padY = Math.max(pr * 2.2, D * 0.10);
  let pi = 0;
  for (let ix = 0; ix < nx; ix++) {
    const px = nx === 1 ? 0 : -W / 2 + padX + ((W - 2 * padX) * ix) / (nx - 1);
    for (let iy = 0; iy < ny; iy++) {
      const py = ny === 1 ? 0 : -D / 2 + padY + ((D - 2 * padY) * iy) / (ny - 1);
      const pile = makeCylinder(T, `${bid}_pile_${pi++}`, vadd(at, [px, py, -mt]), vadd(at, [px, py, -(mt + pd)]), pr, mats.slab, 16);
      ctx.add(pile, bid, `${bid}.piles`);
    }
  }
  if (p.soil_cutaway !== false) {
    const sw = W + 3.2, sd = D + 3.2;
    const h1 = pd * 0.42, h2 = pd * 0.48, h3 = Math.max(1.4, pd * 0.18);
    ctx.add(makeBox(T, `${bid}_soil_top`, vadd(at, [0, 0, -(mt + h1 / 2)]), [sw, sd, h1], mats.soil_top), bid, `${bid}.soil`);
    ctx.add(makeBox(T, `${bid}_soil_deep`, vadd(at, [0, 0, -(mt + h1 + h2 / 2)]), [sw, sd, h2], mats.soil_deep), bid, `${bid}.soil`);
    ctx.add(makeBox(T, `${bid}_bedrock`, vadd(at, [0, 0, -(mt + h1 + h2 + h3 / 2)]), [sw, sd, h3], mats.bedrock), bid, `${bid}.bedrock`);
  }
}

function buildTunedMassDamper(T, ctx, bid, at, p, mats) {
  const [W, D, H] = p.size || [8.0, 8.0, 9.0];
  const r = Math.min(Number(p.mass_radius ?? 2.4), Math.min(W, D) * 0.42);
  const colT = Math.max(0.24, Math.min(W, D) * 0.045);
  const pivotZ = H - colT;
  const massZ = H * 0.42;
  const relMassZ = massZ - pivotZ; // negative Z below top pivot
  const finishMat = p.finish === 'steel' ? mats.steel : (p.finish === 'orange' ? mats.accent : mats.brass);
  // 4 corner structural steel columns + top & bottom frame beams
  const cornerCols = {};
  for (const sx of [-1, 1]) {
    for (const sy of [-1, 1]) {
      const col = makeBox(T, `${bid}_col_${sx}_${sy}`, vadd(at, [sx * (W / 2 - colT / 2), sy * (D / 2 - colT / 2), H / 2]), [colT, colT, H], mats.frame);
      ctx.add(col, bid, `${bid}.frame`);
      cornerCols[`${sx}_${sy}`] = col;
    }
    ctx.add(makeBox(T, `${bid}_tbeam_y_${sx}`, vadd(at, [sx * (W / 2 - colT / 2), 0, H - colT / 2]), [colT, D, colT], mats.frame), bid, `${bid}.frame`);
  }
  for (const sy of [-1, 1]) {
    ctx.add(makeBox(T, `${bid}_tbeam_x_${sy}`, vadd(at, [0, sy * (D / 2 - colT / 2), H - colT / 2]), [W, colT, colT], mats.frame), bid, `${bid}.frame`);
  }
  // Top pivot crossbeams + central gimbal hub
  ctx.add(makeBox(T, `${bid}_pivot_x`, vadd(at, [0, 0, pivotZ]), [W - colT, colT * 0.9, colT * 0.9], mats.steel), bid, `${bid}.frame`);
  ctx.add(makeBox(T, `${bid}_pivot_y`, vadd(at, [0, 0, pivotZ]), [colT * 0.9, D - colT, colT * 0.9], mats.steel), bid, `${bid}.frame`);
  ctx.add(makeBox(T, `${bid}_gimbal`, vadd(at, [0, 0, pivotZ]), [colT * 2.2, colT * 2.2, colT * 1.4], mats.steel), bid, `${bid}.frame`);

  // Mechanically rigged pendulum group pivoted at top crossbeam (cables + sphere + collar swing together!)
  const pendulum = new T.Group();
  pendulum.name = `${bid}_pendulum`;
  pendulum.position.set(at[0], at[1], at[2] + pivotZ);

  const sphere = new T.Mesh(new T.SphereGeometry(r, 32, 24), finishMat);
  sphere.name = `${bid}_mass_sphere`;
  sphere.position.set(0, 0, relMassZ);
  sphere.castShadow = true; sphere.receiveShadow = true;
  pendulum.add(sphere);

  const collar = new T.Mesh(new T.TorusGeometry(r * 1.02, Math.max(0.08, r * 0.05), 12, 32), mats.steel);
  collar.name = `${bid}_mass_collar`;
  collar.position.set(0, 0, relMassZ);
  pendulum.add(collar);

  const topOff = Math.min(W, D) * 0.14;
  const cabR = Math.max(0.045, r * 0.026);
  let ci = 0;
  for (const sx of [-1, 1]) {
    for (const sy of [-1, 1]) {
      // Suspension cable inside pendulum group -> swings rigidly with sphere on true circular arc!
      const cab = makeCylinder(T, `${bid}_cable_${ci}`, [sx * topOff, sy * topOff, 0], [sx * r * 0.52, sy * r * 0.52, relMassZ + r * 0.74], cabR, mats.steel, 10);
      pendulum.add(cab);
      ci++;
    }
  }
  ctx.add(pendulum, bid, `${bid}.pendulum`, `${bid}.mass`, `${bid}.cables`);

  // 4 dynamically tracked hydraulic damper pistons (aim & stretch/compress between floor corner and moving sphere underside)
  const pistGeo = new T.CylinderGeometry(cabR * 1.85, cabR * 1.85, 1.0, 12);
  ci = 0;
  for (const sx of [-1, 1]) {
    for (const sy of [-1, 1]) {
      const aCol = cornerCols[`${sx}_${sy}`];
      const aLocal = [0, 0, -H / 2 + 0.25];
      const bLocal = [sx * r * 0.58, sy * r * 0.58, relMassZ - r * 0.62];
      const pist = new T.Mesh(pistGeo, mats.accent);
      pist.name = `${bid}_piston_${ci}`;
      pist.castShadow = true;
      pist.userData.veLink = { aObj: aCol, aLocal, bObj: pendulum, bLocal };
      ctx.add(pist, bid, `${bid}.pistons`);
      ci++;
    }
  }
}

function _fractureHash(n) {
  let x = (n | 0) * 1664525 + 1013904223;
  x = ((x >>> 13) ^ x) * 1274126177;
  return (((x >>> 16) ^ x) >>> 0) / 4294967295.0;
}

function _slabShards2D(W, D, seed) {
  // Deterministic 5-shard Voronoi-like polygonal partition of [-W/2, W/2] x [-D/2, D/2]
  // Exact match with physics.py _slab_shards_2d(W, D, seed).
  const hw = W * 0.5, hd = D * 0.5;
  const r = (k) => _fractureHash(seed * 31 + k) * 2.0 - 1.0; // [-1, 1]
  // Inner jagged 4-vertex core polygon (asymmetric diamond/quad)
  const c0 = [-hw * (0.26 + 0.10 * r(1)), -hd * (0.24 + 0.10 * r(2))];
  const c1 = [ hw * (0.28 + 0.10 * r(3)), -hd * (0.22 + 0.10 * r(4))];
  const c2 = [ hw * (0.24 + 0.10 * r(5)),  hd * (0.28 + 0.10 * r(6))];
  const c3 = [-hw * (0.28 + 0.10 * r(7)),  hd * (0.24 + 0.10 * r(8))];
  // Staggered perimeter break points along the 4 edges
  const eS = [hw * 0.22 * r(9), -hd];
  const eE = [hw, hd * 0.22 * r(10)];
  const eN = [hw * 0.22 * r(11), hd];
  const eW = [-hw, hd * 0.22 * r(12)];
  const pSW = [-hw, -hd], pSE = [hw, -hd], pNE = [hw, hd], pNW = [-hw, hd];
  // 5 non-overlapping jagged polygons tiling the full slab
  const polys = [
    [c0, c1, c2, c3],                    // 0: inner core shard
    [pSW, eS, c1, c0, eW],               // 1: SW jagged pentagon
    [eS, pSE, eE, c2, c1],               // 2: SE jagged pentagon
    [c2, eE, pNE, eN, c3],               // 3: NE jagged pentagon
    [eW, c0, c3, eN, pNW],               // 4: NW jagged pentagon
  ];
  return polys.map((pts) => {
    let cx = 0, cy = 0;
    for (const [x, y] of pts) { cx += x; cy += y; }
    cx /= pts.length; cy /= pts.length;
    // Slight inward shrink (2cm) for crisp hairline fracture seam
    const localPts = pts.map(([x, y]) => [(x - cx) * 0.985, (y - cy) * 0.985]);
    return { cx, cy, pts: localPts };
  });
}

function _makeShardMesh(T, name, localPts, thickness, topMat, edgeMat) {
  const shape = new T.Shape();
  localPts.forEach(([x, y], idx) => {
    if (idx === 0) shape.moveTo(x, y);
    else shape.lineTo(x, y);
  });
  shape.closePath();
  const geo = new T.ExtrudeGeometry(shape, {
    depth: thickness,
    bevelEnabled: true,
    bevelThickness: 0.03,
    bevelSize: 0.025,
    bevelSegments: 1,
  });
  geo.translate(0, 0, -thickness * 0.5);
  // Material 0 = top/bottom slab face, Material 1 = raw crushed concrete fracture edge
  const mesh = new T.Mesh(geo, [topMat.clone(), edgeMat.clone()]);
  mesh.name = name;
  mesh.castShadow = true;
  mesh.receiveShadow = true;
  return mesh;
}

function _makeRubbleChunkMesh(T, name, radius, seed, mat) {
  // Irregular angular crushed concrete block (deformed low-poly icosahedron — chunky 3D mass, never a flat wafer)
  const geo = new T.IcosahedronGeometry(radius, 0);
  const pos = geo.attributes.position;
  for (let i = 0; i < pos.count; i++) {
    const vx = pos.getX(i), vy = pos.getY(i), vz = pos.getZ(i);
    // Deterministic displacement per vertex direction so shared vertices stay watertight
    const key = Math.round(vx * 100) * 73856093 ^ Math.round(vy * 100) * 19349663 ^ Math.round(vz * 100) * 83492791 ^ (seed * 97);
    const h = _fractureHash(key);
    const sc = 0.72 + 0.52 * h;
    pos.setXYZ(i, vx * sc * 1.15, vy * sc * 1.05, vz * sc * 0.68);
  }
  geo.computeVertexNormals();
  const mesh = new T.Mesh(geo, mat.clone());
  mesh.name = name;
  mesh.castShadow = true;
  mesh.receiveShadow = true;
  return mesh;
}

function buildFractureTower(T, ctx, bid, at, p, mats) {
  const [W, D] = p.footprint || [10.0, 10.0];
  const storeys = Math.max(2, Math.round(p.storeys ?? 8));
  const sh = Number(p.storey_h ?? 3.1);
  const slabT = 0.42, colW = 0.52;
  const colH = Math.max(0.4, sh - slabT);
  const hw = W * 0.5, hd = D * 0.5;
  const colOffs = [
    [-hw + colW * 0.65, -hd + colW * 0.65],
    [ hw - colW * 0.65, -hd + colW * 0.65],
    [-hw + colW * 0.65,  hd - colW * 0.65],
    [ hw - colW * 0.65,  hd - colW * 0.65],
  ];

  // Raw crushed concrete material (high roughness, zero plastic sheen) for broken edges & rubble
  const crushedMat = new T.MeshStandardMaterial({
    color: 0x8d8880,
    roughness: 0.96,
    metalness: 0.0,
  });
  const heavyConcMat = new T.MeshStandardMaterial({
    color: 0xb4afa5,
    roughness: 0.94,
    metalness: 0.0,
  });

  for (let s = 0; s < storeys; s++) {
    const zBase = s * sh;
    const zSlab = zBase + sh - slabT * 0.5;
    const zCol = zBase + colH * 0.5;
    const shards = _slabShards2D(W, D, s + 1);

    // 1. Solid central reinforced concrete core (no hollow shell!)
    const coreGrp = new T.Group();
    coreGrp.name = `${bid}_s${s}_core`;
    coreGrp.position.set(at[0], at[1], at[2] + zCol);
    const coreW = W * 0.34, coreD = D * 0.34;
    coreGrp.add(makeBox(T, `${bid}_core_b_${s}`, [0, 0, 0], [coreW, coreD, colH * 0.98], crushedMat));
    ctx.add(coreGrp, bid, `${bid}.${s}`, `${bid}.s${s}_core`, `${bid}.core`);

    // 2. 5 thick polygonal concrete floor slab shards + 3 chunky Stage-2 rubble children per shard
    for (let k = 0; k < shards.length; k++) {
      const shd = shards[k];
      const grp = new T.Group();
      grp.name = `${bid}_s${s}_sh${k}`;
      grp.position.set(at[0] + shd.cx, at[1] + shd.cy, at[2] + zSlab);
      const topMat = k === 0 ? mats.slab : heavyConcMat;
      grp.add(_makeShardMesh(T, `${bid}_slab_${s}_${k}`, shd.pts, slabT, topMat, crushedMat));
      // Thick spandrel edge rib + broken rebar stubs on outer shards
      if (k > 0) {
        const [px, py] = shd.pts[0];
        const stub = makeBox(T, `${bid}_reb_${s}_${k}`, [px * 0.42, py * 0.42, 0], [0.62, 0.05, 0.05], mats.steel);
        stub.rotation.z = k * 1.15;
        grp.add(stub);
      }
      ctx.add(grp, bid, `${bid}.${s}`, `${bid}.s${s}_sh${k}`, `${bid}.shards`);

      // 3 chunky 3D concrete rubble chunks that replace this shard upon high-speed ground/rubble impact
      for (let r = 0; r < 3; r++) {
        const rGrp = new T.Group();
        rGrp.name = `${bid}_s${s}_sh${k}_r${r}`;
        rGrp.position.set(at[0] + shd.cx, at[1] + shd.cy, at[2] + zSlab);
        const rad = 0.65 + 0.38 * _fractureHash((s + 1) * 97 + k * 17 + r * 7);
        rGrp.add(_makeRubbleChunkMesh(T, `${bid}_rub_${s}_${k}_${r}`, rad, s * 31 + k * 7 + r, r % 2 === 0 ? crushedMat : heavyConcMat));
        // Secondary gravel sub-chunk attached so each rubble piece reads as broken masonry/concrete
        const sub = _makeRubbleChunkMesh(T, `${bid}_rubs_${s}_${k}_${r}`, rad * 0.55, s * 53 + k * 11 + r, crushedMat);
        sub.position.set(rad * 0.52, -rad * 0.3, -rad * 0.15);
        rGrp.add(sub);
        ctx.add(rGrp, bid, `${bid}.${s}`, `${bid}.s${s}_sh${k}_r${r}`, `${bid}.rubble`);
      }
    }

    // 3. 4 heavy reinforced concrete corner columns + spandrel wall aprons
    for (let c = 0; c < 4; c++) {
      const [ox, oy] = colOffs[c];
      const cGrp = new T.Group();
      cGrp.name = `${bid}_s${s}_col${c}`;
      cGrp.position.set(at[0] + ox, at[1] + oy, at[2] + zCol);
      cGrp.add(makeBox(T, `${bid}_cbody_${s}_${c}`, [0, 0, 0], [colW, colW, colH], heavyConcMat));
      // Thick concrete parapet/spandrel bands + recessed dark glass so intact building reads as solid heavy masonry
      const sx = ox > 0 ? -1 : 1, sy = oy > 0 ? -1 : 1;
      cGrp.add(makeBox(T, `${bid}_csp1_${s}_${c}`, [sx * (W * 0.21), sy * 0.08, -colH * 0.36], [W * 0.40, 0.22, colH * 0.26], heavyConcMat));
      cGrp.add(makeBox(T, `${bid}_csp2_${s}_${c}`, [sx * 0.08, sy * (D * 0.21), -colH * 0.36], [0.22, D * 0.40, colH * 0.26], heavyConcMat));
      cGrp.add(makeBox(T, `${bid}_cglz_${s}_${c}`, [sx * (W * 0.20), sy * 0.14, colH * 0.12], [W * 0.38, 0.05, colH * 0.68], mats.glass));
      cGrp.add(makeBox(T, `${bid}_cglz2_${s}_${c}`, [sx * 0.14, sy * (D * 0.20), colH * 0.12], [0.05, D * 0.38, colH * 0.68], mats.glass));
      ctx.add(cGrp, bid, `${bid}.${s}`, `${bid}.s${s}_col${c}`, `${bid}.columns`);
    }
  }

  // 10 layered matte concrete dust clouds billowing out from the crushing footprint
  const dustMat = new T.MeshLambertMaterial({
    color: 0xa39c90,
    emissive: 0x292620,
    transparent: true,
    opacity: 0.32,
    depthWrite: false,
  });
  const dustRing = [
    [ W * 0.32, -D * 0.28, 0.9],
    [ W * 0.48,  D * 0.18, 1.1],
    [-W * 0.24,  D * 0.42, 1.0],
    [-W * 0.44, -D * 0.26, 0.9],
    [ W * 0.08,  D * 0.04, 1.6],
    [ W * 0.58, -D * 0.04, 1.0],
    [-W * 0.06, -D * 0.48, 1.0],
    [ W * 0.26,  D * 0.44, 1.2],
    [-W * 0.42,  D * 0.20, 1.1],
    [ W * 0.00,  D * 0.00, 2.4],
  ];
  for (let d = 0; d < dustRing.length; d++) {
    const [dx, dy, dz] = dustRing[d];
    const dGrp = new T.Group();
    dGrp.name = `${bid}_dust_${d}`;
    dGrp.position.set(at[0] + dx, at[1] + dy, at[2] + dz);
    const puffs = [
      [0, 0, 0, 1.55, 0.55],
      [1.05, 0.45, 0.25, 1.25, 0.50],
      [-0.90, 0.55, 0.22, 1.15, 0.52],
      [0.42, -0.90, 0.32, 1.15, 0.48],
      [-0.45, -0.50, 0.65, 1.05, 0.58],
    ];
    for (let j = 0; j < puffs.length; j++) {
      const [px, py, pz, rad, zSquash] = puffs[j];
      const sGeo = new T.IcosahedronGeometry(rad, 2);
      const sMesh = new T.Mesh(sGeo, dustMat.clone());
      sMesh.name = `${bid}_dust_${d}_${j}`;
      sMesh.position.set(px, py, pz);
      sMesh.scale.set(1.0, 1.0, zSquash);
      sMesh.castShadow = false;
      sMesh.receiveShadow = false;
      dGrp.add(sMesh);
    }
    ctx.add(dGrp, bid, `${bid}.dust_${d}`, `${bid}.dust`);
  }
}

function buildMepRisers(T, ctx, bid, at, p, mats) {
  const H = Number(p.height ?? 40.0);
  const W = Number(p.width ?? 6.0);
  const zones = Math.max(1, Math.min(5, Math.round(p.zones ?? 3)));
  const zoneMats = [mats.mep_z0, mats.mep_z1, mats.mep_z2, mats.mep_z3, mats.mep_z4];
  const zh = H / zones;
  const rPipe = 0.22;
  // Color-coded water pressure risers segmented by pressure zone + horizontal transfer tanks
  for (let z = 0; z < zones; z++) {
    const z0 = z * zh;
    const z1 = (z + 1) * zh;
    const zMat = zoneMats[z % zoneMats.length];
    const xPipe = -W * 0.34 + z * 0.55;
    ctx.add(makeCylinder(T, `${bid}_riser_${z}`, vadd(at, [xPipe, 0, z0]), vadd(at, [xPipe, 0, z1]), rPipe, zMat, 14), bid, `${bid}.risers`);
    // Booster pump tank at the base of each pressure zone (above ground)
    if (z > 0) {
      ctx.add(makeBox(T, `${bid}_tank_${z}`, vadd(at, [-W * 0.25, 0, z0 + 0.65]), [W * 0.38, 1.35, 1.2], zMat), bid, `${bid}.tanks`);
      ctx.add(makeBox(T, `${bid}_manifold_${z}`, vadd(at, [-W * 0.25, 0, z0 + 0.08]), [W * 0.44, 1.45, 0.16], mats.steel), bid, `${bid}.tanks`);
    }
  }
  if (p.elevator !== false) {
    const ex = W * 0.24;
    const sw = Math.min(2.6, W * 0.42);
    const sd = 2.4;
    for (const sx of [-1, 1]) {
      for (const sy of [-1, 1]) {
        ctx.add(makeBox(T, `${bid}_rail_${sx}_${sy}`, vadd(at, [ex + sx * (sw / 2), sy * (sd / 2), H / 2]), [0.12, 0.12, H], mats.frame), bid, `${bid}.shaft`);
      }
    }
    // Illuminated elevator cab
    ctx.add(makeBox(T, `${bid}_cab`, vadd(at, [ex, 0, H * 0.35]), [sw - 0.24, sd - 0.24, 3.0], mats.cab_glow), bid, `${bid}.cab`);
    ctx.add(makeCylinder(T, `${bid}_hoist`, vadd(at, [ex, 0, H * 0.35 + 1.5]), vadd(at, [ex, 0, H]), 0.05, mats.steel, 8), bid, `${bid}.shaft`);
  }
}

export const BUILDERS = Object.freeze({
  rc_building: buildRcBuilding,
  wall_opening: buildWallOpening,
  penthouse: buildPenthouse,
  rebar_cage: buildRebarCage,
  anchor_bars: buildAnchorBars,
  steel_jacket: buildSteelJacket,
  x_brace: buildXBrace,
  glazing_head: buildGlazingHead,
  force_arrow: buildForceArrow,
  moment_ring: buildMomentRing,
  arc_ribbon: buildArcRibbon,
  map_pin: buildMapPin,
  plinth: buildPlinth,
  ground: buildGround,
  glb_model: buildGlbModel,
  text3d: buildText3D,
  svg_extrude: buildSvgExtrude,
  primitive: buildPrimitive,
  lathe: buildLathe,
  tube_path: buildTubePath,
  instances: buildInstances,
  particles: buildParticles,
  device_mockup: buildDeviceMockup,
  chart3d: buildChart3D,
  acrylic_pool: buildAcrylicPool,
  bridge_bearing: buildBridgeBearing,
  foundation_piles: buildFoundationPiles,
  tuned_mass_damper: buildTunedMassDamper,
  fracture_tower: buildFractureTower,
  mep_risers: buildMepRisers,
});

/**
 * Merge every mesh of a glTF scene (Y-up) into one Z-up geometry fitted inside size [w, d, h]:
 * uniform scale, centred in x/y, resting on the floor of the box. Returns null without meshes.
 */
export function fitGlbGeometry(T, root, size) {
  root.updateMatrixWorld(true);
  const toZUp = new T.Matrix4().makeRotationX(Math.PI / 2);
  const pos = [];
  const nrm = [];
  const v = new T.Vector3();
  root.traverse((child) => {
    if (!child.isMesh) return;
    const g = child.geometry.index ? child.geometry.toNonIndexed() : child.geometry.clone();
    if (!g.attributes.normal) g.computeVertexNormals();
    g.applyMatrix4(child.matrixWorld).applyMatrix4(toZUp);
    for (let i = 0; i < g.attributes.position.count; i++) {
      v.fromBufferAttribute(g.attributes.position, i);
      pos.push(v.x, v.y, v.z);
      v.fromBufferAttribute(g.attributes.normal, i);
      nrm.push(v.x, v.y, v.z);
    }
  });
  if (!pos.length) return null;
  const geo = new T.BufferGeometry();
  geo.setAttribute('position', new T.Float32BufferAttribute(pos, 3));
  geo.setAttribute('normal', new T.Float32BufferAttribute(nrm, 3));
  geo.computeBoundingBox();
  const box = geo.boundingBox;
  const span = box.getSize(new T.Vector3());
  const mid = box.getCenter(new T.Vector3());
  const ratios = [0, 1, 2].filter((i) => span.getComponent(i) > 1e-9).map((i) => size[i] / span.getComponent(i));
  const s = ratios.length ? Math.min(...ratios) : 1;
  geo.translate(-mid.x, -mid.y, -box.min.z);
  geo.scale(s, s, s);
  geo.translate(0, 0, -size[2] / 2);
  return geo;
}

export function buildBlocks(T, ctx, resolvedBlocks, look = {}) {
  const mats = makePalette(T, look);
  for (const blk of resolvedBlocks || []) {
    const fn = BUILDERS[blk.type];
    if (fn) fn(T, ctx, blk.id, blk.at || [0, 0, 0], blk.params || {}, mats, resolvedBlocks);
  }
}
