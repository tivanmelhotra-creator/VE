/**
 * Pure deterministic procedural PBR textures (Uint8Array DataTextures) for VE Three.js.
 *
 * Works identically in Node (unit tests) and headless Chromium / SwiftShader without needing
 * a DOM Canvas. Generates seamless tileable albedo, bump, roughness, water-ripple, caustics,
 * and architectural studio floor-grid maps.
 */

function hash2(ix, iy, seed) {
  let n = Math.imul(ix, 374761393) + Math.imul(iy, 668265263) + Math.imul(seed, 1442695041);
  n = (n ^ (n >>> 13)) >>> 0;
  n = Math.imul(n, 1274126177) >>> 0;
  return ((n ^ (n >>> 16)) >>> 0) / 4294967296;
}

function tileNoise(u, v, period, seed) {
  const x = u * period;
  const y = v * period;
  const ix = Math.floor(x);
  const iy = Math.floor(y);
  const fx = x - ix;
  const fy = y - iy;
  const sx = fx * fx * (3 - 2 * fx);
  const sy = fy * fy * (3 - 2 * fy);
  const x0 = ((ix % period) + period) % period;
  const y0 = ((iy % period) + period) % period;
  const x1 = (x0 + 1) % period;
  const y1 = (y0 + 1) % period;
  const a = hash2(x0, y0, seed);
  const b = hash2(x1, y0, seed);
  const c = hash2(x0, y1, seed);
  const d = hash2(x1, y1, seed);
  return a + (b - a) * sx + (c - a) * sy + (a - b - c + d) * sx * sy;
}

function fbmTile(u, v, basePeriod, octaves, seed) {
  let sum = 0;
  let amp = 0.5;
  let norm = 0;
  let p = basePeriod;
  for (let o = 0; o < octaves; o++) {
    sum += amp * tileNoise(u, v, p, seed + o * 31);
    norm += amp;
    amp *= 0.5;
    p *= 2;
  }
  return sum / norm;
}

function makeDataTex(T, data, size, { srgb = true, repeat = [1, 1] } = {}) {
  const tex = new T.DataTexture(data, size, size, T.RGBAFormat);
  tex.wrapS = T.RepeatWrapping;
  tex.wrapT = T.RepeatWrapping;
  tex.repeat.set(repeat[0], repeat[1]);
  tex.colorSpace = srgb ? T.SRGBColorSpace : T.NoColorSpace;
  tex.magFilter = T.LinearFilter;
  tex.minFilter = T.LinearMipmapLinearFilter;
  tex.generateMipmaps = true;
  tex.needsUpdate = true;
  return tex;
}

function clampByte(v) {
  return v <= 0 ? 0 : (v >= 255 ? 255 : Math.round(v));
}

function hexToRgb(hex) {
  const h = String(hex).replace('#', '');
  return [
    parseInt(h.slice(0, 2), 16),
    parseInt(h.slice(2, 4), 16),
    parseInt(h.slice(4, 6), 16),
  ];
}

/**
 * Board-formed / architectural travertine concrete with subtle formwork joints,
 * fine mineral aggregate pores, and soft tonal mottling.
 */
export function makeConcreteMaps(T, baseHex = '#dbd4c6', { size = 256, repeat = [2, 2], seed = 11 } = {}) {
  const [br, bg, bb] = hexToRgb(baseHex);
  const albedo = new Uint8Array(size * size * 4);
  const bump = new Uint8Array(size * size * 4);
  const rough = new Uint8Array(size * size * 4);

  for (let y = 0; y < size; y++) {
    const v = y / size;
    // Subtle horizontal formwork panel seam every 1/4 tile
    const panelV = (v * 4) % 1;
    const hSeam = (panelV < 0.018 || panelV > 0.982) ? 0.89 : 1.0;
    for (let x = 0; x < size; x++) {
      const u = x / size;
      const panelU = (u * 2) % 1;
      const vSeam = (panelU < 0.012 || panelU > 0.988) ? 0.93 : 1.0;

      const macro = fbmTile(u, v, 4, 3, seed);
      const fine = fbmTile(u, v, 16, 2, seed + 101);
      const pore = tileNoise(u, v, 48, seed + 211);
      const poreDip = pore < 0.12 ? 0.84 : 1.0;

      const shade = (0.91 + (macro - 0.5) * 0.16 + (fine - 0.5) * 0.09) * hSeam * vSeam * poreDip;
      const idx = (y * size + x) * 4;
      albedo[idx] = clampByte(br * shade);
      albedo[idx + 1] = clampByte(bg * shade);
      albedo[idx + 2] = clampByte(bb * shade);
      albedo[idx + 3] = 255;

      const hVal = clampByte((0.5 + (fine - 0.5) * 0.6) * hSeam * poreDip * 255);
      bump[idx] = bump[idx + 1] = bump[idx + 2] = hVal;
      bump[idx + 3] = 255;

      const rVal = clampByte((0.76 + (1 - macro) * 0.14 + (1 - poreDip) * 0.25) * 255);
      rough[idx] = rough[idx + 1] = rough[idx + 2] = rVal;
      rough[idx + 3] = 255;
    }
  }
  return {
    map: makeDataTex(T, albedo, size, { srgb: true, repeat }),
    bumpMap: makeDataTex(T, bump, size, { srgb: false, repeat }),
    roughnessMap: makeDataTex(T, rough, size, { srgb: false, repeat }),
  };
}

/**
 * Architectural warm oak / cedar rooftop decking planks with plank-to-plank tone variation,
 * crisp dark shadow grooves, and longitudinal wood grain.
 */
export function makeWoodDeckMaps(T, baseHex = '#c89b6e', { size = 256, repeat = [3, 3], planks = 12, seed = 37 } = {}) {
  const [br, bg, bb] = hexToRgb(baseHex);
  const albedo = new Uint8Array(size * size * 4);
  const bump = new Uint8Array(size * size * 4);
  const rough = new Uint8Array(size * size * 4);

  for (let y = 0; y < size; y++) {
    const v = y / size;
    const plankF = v * planks;
    const plankIdx = Math.floor(plankF);
    const localV = plankF - plankIdx;
    const groove = (localV < 0.065 || localV > 0.935) ? 0.52 : 1.0;
    const plankTone = 0.88 + hash2(plankIdx, 3, seed) * 0.22;
    const plankShift = hash2(plankIdx, 9, seed);

    for (let x = 0; x < size; x++) {
      const u = x / size;
      // Staggered butt joint per plank
      const buttU = (u + plankShift) % 1;
      const buttJoint = (buttU < 0.012 || buttU > 0.988) ? 0.62 : 1.0;

      const grain = fbmTile(u * 0.5, v * 4.0 + plankShift, 8, 3, seed + 17);
      const streak = Math.sin((v * planks * 7.5 + grain * 4.0) * Math.PI) * 0.045;
      const shade = (plankTone + (grain - 0.5) * 0.14 + streak) * groove * buttJoint;

      const idx = (y * size + x) * 4;
      albedo[idx] = clampByte(br * shade);
      albedo[idx + 1] = clampByte(bg * shade * 0.97);
      albedo[idx + 2] = clampByte(bb * shade * 0.92);
      albedo[idx + 3] = 255;

      const bVal = clampByte((0.65 + (grain - 0.5) * 0.28) * groove * buttJoint * 255);
      bump[idx] = bump[idx + 1] = bump[idx + 2] = bVal;
      bump[idx + 3] = 255;

      const rVal = clampByte((0.56 + (1 - grain) * 0.18 + (1 - groove) * 0.3) * 255);
      rough[idx] = rough[idx + 1] = rough[idx + 2] = rVal;
      rough[idx + 3] = 255;
    }
  }
  return {
    map: makeDataTex(T, albedo, size, { srgb: true, repeat }),
    bumpMap: makeDataTex(T, bump, size, { srgb: false, repeat }),
    roughnessMap: makeDataTex(T, rough, size, { srgb: false, repeat }),
  };
}

/**
 * Brushed metal roughness & micro-bump map for architectural mullions and steel hardware.
 */
export function makeBrushedMetalMaps(T, { size = 128, repeat = [2, 2], seed = 53 } = {}) {
  const rough = new Uint8Array(size * size * 4);
  const bump = new Uint8Array(size * size * 4);
  for (let y = 0; y < size; y++) {
    const v = y / size;
    const rowStreak = tileNoise(0.25, v, 32, seed);
    for (let x = 0; x < size; x++) {
      const u = x / size;
      const fine = tileNoise(u, v, 16, seed + 7);
      const val = 0.28 + rowStreak * 0.14 + (fine - 0.5) * 0.06;
      const idx = (y * size + x) * 4;
      const rb = clampByte(val * 255);
      rough[idx] = rough[idx + 1] = rough[idx + 2] = rb;
      rough[idx + 3] = 255;
      const bb = clampByte((0.5 + (rowStreak - 0.5) * 0.4) * 255);
      bump[idx] = bump[idx + 1] = bump[idx + 2] = bb;
      bump[idx + 3] = 255;
    }
  }
  return {
    roughnessMap: makeDataTex(T, rough, size, { srgb: false, repeat }),
    bumpMap: makeDataTex(T, bump, size, { srgb: false, repeat }),
  };
}

/**
 * Tileable water ripple normal/bump texture + subtle aqua surface shimmer.
 */
export function makeWaterRippleMaps(T, { size = 256, repeat = [3, 2], seed = 71 } = {}) {
  const bump = new Uint8Array(size * size * 4);
  const albedo = new Uint8Array(size * size * 4);
  for (let y = 0; y < size; y++) {
    const v = y / size;
    for (let x = 0; x < size; x++) {
      const u = x / size;
      const w1 = Math.sin((u * 4 + v * 2) * Math.PI * 2) * 0.25;
      const w2 = Math.cos((u * 3 - v * 5) * Math.PI * 2) * 0.20;
      const n1 = fbmTile(u, v, 6, 3, seed);
      const n2 = fbmTile(u + 0.37, v + 0.19, 10, 2, seed + 41);
      const h = Math.max(0, Math.min(1, 0.5 + (n1 - 0.5) * 0.75 + (n2 - 0.5) * 0.35 + (w1 + w2) * 0.22));
      const idx = (y * size + x) * 4;
      const bByte = clampByte(h * 255);
      bump[idx] = bump[idx + 1] = bump[idx + 2] = bByte;
      bump[idx + 3] = 255;

      // Deep turquoise trough to crisp specular foam crest variation
      const crest = Math.pow(Math.max(0, h - 0.54) / 0.46, 1.65);
      const trough = Math.max(0, 0.54 - h) / 0.54;
      albedo[idx] = clampByte(92 - trough * 30 + crest * 150);
      albedo[idx + 1] = clampByte(160 - trough * 34 + crest * 85);
      albedo[idx + 2] = clampByte(174 - trough * 28 + crest * 70);
      albedo[idx + 3] = 255;
    }
  }
  return {
    map: makeDataTex(T, albedo, size, { srgb: true, repeat }),
    bumpMap: makeDataTex(T, bump, size, { srgb: false, repeat }),
  };
}

/**
 * Tileable Voronoi cellular water caustics texture (bright cyan-white filaments on dark/alpha)
 * for projecting onto pool floors and concrete plinths beneath transparent pools.
 */
export function makeCausticsTexture(T, { size = 256, repeat = [2, 1], cells = 7, seed = 97 } = {}) {
  const pts = [];
  for (let cy = 0; cy < cells; cy++) {
    for (let cx = 0; cx < cells; cx++) {
      pts.push([
        cx + 0.15 + hash2(cx, cy, seed) * 0.7,
        cy + 0.15 + hash2(cx, cy, seed + 19) * 0.7,
      ]);
    }
  }
  const data = new Uint8Array(size * size * 4);
  for (let y = 0; y < size; y++) {
    const py = (y / size) * cells;
    const gy = Math.floor(py);
    for (let x = 0; x < size; x++) {
      const px = (x / size) * cells;
      const gx = Math.floor(px);
      let d1 = 99;
      let d2 = 99;
      for (let oy = -1; oy <= 1; oy++) {
        for (let ox = -1; ox <= 1; ox++) {
          const cx = ((gx + ox) % cells + cells) % cells;
          const cy = ((gy + oy) % cells + cells) % cells;
          const p = pts[cy * cells + cx];
          const dx = (gx + ox + (p[0] - cx)) - px;
          const dy = (gy + oy + (p[1] - cy)) - py;
          const d = Math.hypot(dx, dy);
          if (d < d1) { d2 = d1; d1 = d; }
          else if (d < d2) { d2 = d; }
        }
      }
      // Sharp bright filament where d2 - d1 approaches 0 (Voronoi cell edges)
      const edge = Math.max(0, 1 - (d2 - d1) * 5.2);
      const glow = Math.pow(edge, 2.2);
      // Soft radial vignette so the caustic patch fades smoothly at pool footprint edges
      const rx = (x / size) * 2 - 1;
      const ry = (y / size) * 2 - 1;
      const fade = Math.max(0, 1 - Math.pow(Math.max(Math.abs(rx), Math.abs(ry)), 4));
      const intensity = glow * (0.55 + 0.45 * fade);
      const idx = (y * size + x) * 4;
      data[idx] = clampByte(205 * intensity);
      data[idx + 1] = clampByte(242 * intensity);
      data[idx + 2] = clampByte(250 * intensity);
      data[idx + 3] = clampByte(Math.min(1, intensity * 1.15) * 255);
    }
  }
  const tex = makeDataTex(T, data, size, { srgb: true, repeat });
  return tex;
}

/**
 * Architectural studio cyclorama floor with subtle warm-beige drafting grid lines
 * that fade smoothly into the background color with zero harsh horizon.
 */
export function makeStudioGridTexture(T, bgHex = '#f2efe7', lineHex = '#ded8cc', { size = 512, divisions = 24 } = {}) {
  const [br, bg, bb] = hexToRgb(bgHex);
  const [lr, lg, lb] = hexToRgb(lineHex);
  const data = new Uint8Array(size * size * 4);
  for (let y = 0; y < size; y++) {
    const v = y / size;
    const dy = (v - 0.5) * 2;
    const gy = (v * divisions) % 1;
    const onY = gy < 0.025 || gy > 0.975;
    for (let x = 0; x < size; x++) {
      const u = x / size;
      const dx = (u - 0.5) * 2;
      const gx = (u * divisions) % 1;
      const onX = gx < 0.025 || gx > 0.975;
      const r = Math.hypot(dx, dy);
      const fade = Math.max(0, 1 - Math.max(0, (r - 0.25) / 0.65));
      const lineMix = (onX || onY) ? 0.65 * fade * fade : 0;
      const idx = (y * size + x) * 4;
      data[idx] = clampByte(br * (1 - lineMix) + lr * lineMix);
      data[idx + 1] = clampByte(bg * (1 - lineMix) + lg * lineMix);
      data[idx + 2] = clampByte(bb * (1 - lineMix) + lb * lineMix);
      data[idx + 3] = clampByte(fade * 255);
    }
  }
  const tex = new T.DataTexture(data, size, size, T.RGBAFormat);
  tex.wrapS = T.ClampToEdgeWrapping;
  tex.wrapT = T.ClampToEdgeWrapping;
  tex.colorSpace = T.SRGBColorSpace;
  tex.magFilter = T.LinearFilter;
  tex.minFilter = T.LinearMipmapLinearFilter;
  tex.generateMipmaps = true;
  tex.needsUpdate = true;
  return tex;
}
