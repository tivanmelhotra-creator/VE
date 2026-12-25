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
export function makeCausticsTexture(T, { size = 256, repeat = [2, 1], cells = 6, seed = 97 } = {}) {
  const makeGrid = (n, s) => {
    const arr = [];
    for (let cy = 0; cy < n; cy++) {
      for (let cx = 0; cx < n; cx++) {
        arr.push([cx + 0.12 + hash2(cx, cy, s) * 0.76, cy + 0.12 + hash2(cx, cy, s + 19) * 0.76]);
      }
    }
    return arr;
  };
  const evalLayer = (u, v, n, pts) => {
    const px = u * n;
    const py = v * n;
    const gx = Math.floor(px);
    const gy = Math.floor(py);
    let d1 = 99, d2 = 99;
    for (let oy = -1; oy <= 1; oy++) {
      for (let ox = -1; ox <= 1; ox++) {
        const cx = ((gx + ox) % n + n) % n;
        const cy = ((gy + oy) % n + n) % n;
        const p = pts[cy * n + cx];
        const d = Math.hypot((gx + ox + (p[0] - cx)) - px, (gy + oy + (p[1] - cy)) - py);
        if (d < d1) { d2 = d1; d1 = d; }
        else if (d < d2) { d2 = d; }
      }
    }
    const edge = Math.max(0, 1 - (d2 - d1) * 3.8);
    return Math.pow(edge, 2.8);
  };
  const cellsB = Math.max(4, Math.round(cells * 1.65));
  const ptsA = makeGrid(cells, seed);
  const ptsB = makeGrid(cellsB, seed + 131);
  const data = new Uint8Array(size * size * 4);
  for (let y = 0; y < size; y++) {
    const v0 = y / size;
    for (let x = 0; x < size; x++) {
      const u0 = x / size;
      // Smooth domain warp breaks straight Voronoi edges into fluid optical water ribbons
      const wu = (fbmTile(u0, v0, 4, 3, seed + 53) - 0.5) * 0.14;
      const wv = (fbmTile(u0 + 0.31, v0 + 0.47, 4, 3, seed + 89) - 0.5) * 0.14;
      const u = (u0 + wu + 1) % 1;
      const v = (v0 + wv + 1) % 1;
      const gA = evalLayer(u, v, cells, ptsA);
      const gB = evalLayer((u + 0.27) % 1, (v + 0.61) % 1, cellsB, ptsB);
      const wave = 0.65 * gA + 0.55 * gB + 0.35 * (gA * gB * 2.2);
      // Soft elliptical fade so projected caustics feather organically without a rectangular border
      const rx = u0 * 2 - 1;
      const ry = v0 * 2 - 1;
      const r = Math.hypot(rx * 0.92, ry * 0.96);
      const fade = Math.max(0, 1 - Math.pow(Math.min(1, r), 2.6));
      const intensity = Math.min(1, wave * (0.35 + 0.65 * fade));
      const idx = (y * size + x) * 4;
      data[idx] = clampByte(218 * intensity);
      data[idx + 1] = clampByte(246 * intensity);
      data[idx + 2] = clampByte(252 * intensity);
      data[idx + 3] = clampByte(Math.min(1, intensity * 0.92) * 255);
    }
  }
  return makeDataTex(T, data, size, { srgb: true, repeat });
}

/**
 * Procedural Parallax Interior Mapping + Fresnel Glass ShaderMaterial.
 * Projects a virtual 3D room (ceiling cove light, back wall, warm wood floor, sheer curtains,
 * and per-room brightness/tint variation) behind flat architectural window panes with zero
 * extra geometry, blended under a physical Schlick Fresnel sky reflection.
 */
export function makeInteriorGlassMaterial(T, {
  interiorGlow = 0.16,
  skyTop = '#d8d4ca',
  skyBottom = '#f2efe7',
  bayWidth = 2.6,
  floorHeight = 2.8,
  roomDepth = 0.85,
  opacity = 0.96,
} = {}) {
  return new T.ShaderMaterial({
    transparent: true,
    depthWrite: true,
    side: T.DoubleSide,
    uniforms: {
      uInteriorGlow: { value: Number(interiorGlow) },
      uSkyTop: { value: new T.Color(skyTop) },
      uSkyBottom: { value: new T.Color(skyBottom) },
      uBayWidth: { value: Number(bayWidth) },
      uFloorHeight: { value: Number(floorHeight) },
      uRoomDepth: { value: Number(roomDepth) },
      uOpacity: { value: Number(opacity) },
    },
    vertexShader: `
      attribute vec3 aRestPos;
      varying vec3 vWorldPos;
      varying vec3 vWorldNormal;
      varying vec3 vRestPos;
      varying vec3 vLocalNormal;
      void main() {
        vec4 wp = modelMatrix * vec4(position, 1.0);
        vWorldPos = wp.xyz;
        vWorldNormal = normalize(mat3(modelMatrix) * normal);
        vRestPos = aRestPos;
        vLocalNormal = normal;
        gl_Position = projectionMatrix * viewMatrix * wp;
      }
    `,
    fragmentShader: `
      uniform float uInteriorGlow;
      uniform vec3 uSkyTop;
      uniform vec3 uSkyBottom;
      uniform float uBayWidth;
      uniform float uFloorHeight;
      uniform float uRoomDepth;
      uniform float uOpacity;
      varying vec3 vWorldPos;
      varying vec3 vWorldNormal;

      float hash21(vec2 p) {
        p = fract(p * vec2(123.34, 456.21));
        p += dot(p, p + 45.32);
        return fract(p.x * p.y);
      }

      void main() {
        vec3 N = normalize(vWorldNormal);
        if (!gl_FrontFacing) N = -N;
        vec3 V = normalize(cameraPosition - vWorldPos);
        vec3 upRef = abs(N.y) > 0.95 ? vec3(1.0, 0.0, 0.0) : vec3(0.0, 1.0, 0.0);
        vec3 U = normalize(cross(upRef, N));
        vec3 B = cross(N, U);

        // Object-space locked room coordinates (vRestPos in Z-up building space -> ZERO sliding during sway/motion!)
        float hCoord = abs(vLocalNormal.x) > 0.5 ? vRestPos.y : vRestPos.x;
        float vCoord = vRestPos.z;
        float faceId = floor(vLocalNormal.x * 2.0 + vLocalNormal.y * 3.0 + 0.5);
        float cellX = floor(hCoord / uBayWidth);
        float cellY = floor((vCoord + 0.5) / uFloorHeight);
        vec2 ruv = vec2(fract(hCoord / uBayWidth), fract((vCoord + 0.5) / uFloorHeight));

        float r1 = hash21(vec2(cellX + faceId * 13.7, cellY * 7.3));
        float r2 = hash21(vec2(cellX * 5.1, cellY + faceId * 19.3));

        // Ray direction in room-local coordinates (+z goes into room)
        vec3 D = -V;
        vec3 rd = vec3(dot(D, U), dot(D, B), max(0.08, dot(D, -N)));
        float tx = rd.x > 0.0 ? (1.0 - ruv.x) / max(rd.x, 1e-4) : -ruv.x / min(rd.x, -1e-4);
        float ty = rd.y > 0.0 ? (1.0 - ruv.y) / max(rd.y, 1e-4) : -ruv.y / min(rd.y, -1e-4);
        float tz = uRoomDepth / rd.z;
        float tHit = min(min(tx, ty), tz);
        vec3 hit = vec3(ruv, 0.0) + rd * tHit;

        // Determine which interior surface was hit and shade it
        vec3 wallWarm = mix(vec3(0.84, 0.78, 0.70), vec3(0.75, 0.76, 0.78), r2 * 0.45);
        vec3 ceilCol = vec3(0.95, 0.91, 0.84);
        vec3 floorCol = vec3(0.42, 0.31, 0.22);
        vec3 roomCol = wallWarm;

        if (abs(tHit - tz) < 0.002) {
          // Back wall: vertical light falloff + subtle recessed wall art / feature panel
          float vGrad = 0.55 + 0.45 * hit.y;
          roomCol = wallWarm * vGrad;
          if (hit.x > 0.30 && hit.x < 0.70 && hit.y > 0.38 && hit.y < 0.74 && r2 > 0.35) {
            roomCol *= 0.72;
          }
        } else if (abs(tHit - ty) < 0.002) {
          if (rd.y > 0.0) {
            // Ceiling with warm recessed linear / central cove light
            float dC = length(vec2(hit.x - 0.5, hit.z / uRoomDepth - 0.5));
            float lamp = smoothstep(0.36, 0.08, dC);
            roomCol = mix(ceilCol * 0.75, vec3(1.15, 0.98, 0.76), lamp);
          } else {
            // Warm hardwood / stone floor with gentle depth fade
            roomCol = floorCol * (0.75 + 0.25 * (1.0 - hit.z / uRoomDepth));
          }
        } else {
          // Side walls with soft shadow near floor and back
          float ao = (0.65 + 0.35 * hit.y) * (0.7 + 0.3 * (1.0 - hit.z / uRoomDepth));
          roomCol = wallWarm * 0.78 * ao;
        }

        // Subtle translucent sheer curtains on left/right window edges in ~60% of rooms
        float curtainEdge = smoothstep(0.18, 0.02, ruv.x) + smoothstep(0.82, 0.98, ruv.x);
        if (r1 > 0.38) {
          roomCol = mix(roomCol, vec3(0.86, 0.82, 0.76) * 0.85, clamp(curtainEdge * 0.55, 0.0, 0.65));
        }

        // Per-room lighting mood: some rooms bright warm amber, some dim/unlit
        float litMask = r1 > 0.22 ? (0.45 + 0.55 * r2) : 0.14;
        vec3 lampTint = mix(vec3(1.0, 0.80, 0.56), vec3(0.95, 0.89, 0.82), r2 * 0.55);
        vec3 dayBase = roomCol * vec3(0.32, 0.38, 0.43);
        vec3 litRoom = roomCol * lampTint * (0.35 + 1.15 * litMask) * uInteriorGlow;
        vec3 interior = dayBase + litRoom;

        // Physical Schlick Fresnel sky/studio reflection on outer glass pane
        float ndotv = clamp(dot(N, V), 0.0, 1.0);
        float fresnel = 0.06 + 0.78 * pow(1.0 - ndotv, 4.0);
        vec3 R = reflect(-V, N);
        vec3 skyRefl = mix(uSkyBottom, uSkyTop, clamp(R.y * 0.6 + 0.45, 0.0, 1.0));
        // In daylight studio, glass reflects more sky; at twilight/night, interior glow dominates
        float reflWeight = clamp(fresnel * mix(0.72, 0.32, clamp(uInteriorGlow, 0.0, 1.0)), 0.05, 0.82);
        vec3 col = mix(interior, skyRefl, reflWeight);

        gl_FragColor = vec4(col, uOpacity);
      }
    `,
  });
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


// ------------------------------------------------------------------
// Brick mortar normal/albedo/roughness + Physical PBR material helper
// ------------------------------------------------------------------
export function makeBrickMaps(T, baseHex = '#9e503d', mortarHex = '#cfc8bc', { size = 256, repeat = [3, 3], rows = 8, cols = 4, seed = 41 } = {}) {
  const [br, bg, bb] = hexToRgb(baseHex);
  const [mr, mg, mb] = hexToRgb(mortarHex);
  const mapData = new Uint8Array(size * size * 4);
  const bumpData = new Uint8Array(size * size * 4);
  const roughData = new Uint8Array(size * size * 4);
  for (let y = 0; y < size; y++) {
    const v = y / size;
    const row = Math.floor(v * rows);
    const yIn = (v * rows) % 1;
    const offset = (row % 2) * 0.5;
    for (let x = 0; x < size; x++) {
      const u = x / size;
      const colF = u * cols + offset;
      const col = Math.floor(colF);
      const xIn = colF % 1;
      const isMortar = yIn < 0.11 || xIn < 0.055;
      const grain = (fbmTile(u, v, 10, 3, seed) - 0.5) * 20;
      const i = (y * size + x) * 4;
      if (isMortar) {
        mapData[i] = clampByte(mr + grain * 0.5);
        mapData[i + 1] = clampByte(mg + grain * 0.5);
        mapData[i + 2] = clampByte(mb + grain * 0.5);
        mapData[i + 3] = 255;
        bumpData[i] = bumpData[i + 1] = bumpData[i + 2] = 45;
        bumpData[i + 3] = 255;
        roughData[i] = roughData[i + 1] = roughData[i + 2] = 235;
        roughData[i + 3] = 255;
      } else {
        const brickVar = (hash2(col, row, seed) - 0.5) * 34;
        mapData[i] = clampByte(br + brickVar + grain);
        mapData[i + 1] = clampByte(bg + brickVar * 0.8 + grain);
        mapData[i + 2] = clampByte(bb + brickVar * 0.7 + grain);
        mapData[i + 3] = 255;
        const h = clampByte(195 + (fbmTile(u, v, 14, 3, seed + 5) - 0.5) * 45);
        bumpData[i] = bumpData[i + 1] = bumpData[i + 2] = h;
        bumpData[i + 3] = 255;
        const r = clampByte(180 + (hash2(x, y, seed + 9) - 0.5) * 28);
        roughData[i] = roughData[i + 1] = roughData[i + 2] = r;
        roughData[i + 3] = 255;
      }
    }
  }
  const map = makeDataTex(T, mapData, size, { repeat, srgb: true });
  const bumpMap = makeDataTex(T, bumpData, size, { repeat, srgb: false });
  const roughnessMap = makeDataTex(T, roughData, size, { repeat, srgb: false });
  return { map, bumpMap, roughnessMap, bumpScale: 0.032 };
}

export function makePhysicalMaterial(T, {
  color = '#d9d4ca',
  roughness = 0.55,
  metalness = 0.0,
  clearcoat = 0.0,
  clearcoatRoughness = 0.1,
  transmission = 0.0,
  ior = 1.5,
  thickness = 0.0,
  iridescence = 0.0,
  iridescenceIOR = 1.3,
  anisotropy = 0.0,
  preset = null,
  repeat = [2, 2],
  seed = 17,
} = {}) {
  const opts = { color, roughness, metalness };
  if (preset === 'concrete') Object.assign(opts, makeConcreteMaps(T, color, { repeat, seed }));
  else if (preset === 'wood') Object.assign(opts, makeWoodDeckMaps(T, color, { repeat, seed }));
  else if (preset === 'metal') Object.assign(opts, makeBrushedMetalMaps(T, { repeat, seed }));
  else if (preset === 'brick') Object.assign(opts, makeBrickMaps(T, color, '#cfc8bc', { repeat, seed }));
  const MatCtor = T.MeshPhysicalMaterial || T.MeshStandardMaterial;
  const mat = new MatCtor(opts);
  if (clearcoat > 0 && 'clearcoat' in mat) {
    mat.clearcoat = clearcoat;
    mat.clearcoatRoughness = clearcoatRoughness;
  }
  if (transmission > 0 && 'transmission' in mat) {
    mat.transmission = transmission;
    mat.ior = ior;
    if (thickness > 0 && 'thickness' in mat) mat.thickness = thickness;
  }
  if (iridescence > 0 && 'iridescence' in mat) {
    mat.iridescence = iridescence;
    mat.iridescenceIOR = iridescenceIOR;
  }
  if (anisotropy > 0 && 'anisotropy' in mat) {
    mat.anisotropy = anisotropy;
  }
  return mat;
}


// ------------------------------------------------------------------
// GPU Instanced Scatter + Directional Flow Map Texture (Lookdev v2)
// ------------------------------------------------------------------
export function makeInstancedScatter(T, geometry, material, positions = [], {
  scaleRange = [0.88, 1.14],
  rotZRange = [0, Math.PI * 2],
  tintJitter = 0.08,
  seed = 17,
} = {}) {
  const count = positions.length;
  const inst = new T.InstancedMesh(geometry, material, Math.max(1, count));
  const dummy = new T.Object3D();
  const baseCol = new T.Color('#ffffff');
  for (let i = 0; i < count; i++) {
    const [x, y, z] = positions[i];
    const r1 = hash2(i, 1, seed);
    const r2 = hash2(i, 2, seed);
    const s = scaleRange[0] + r1 * (scaleRange[1] - scaleRange[0]);
    const rz = rotZRange[0] + r2 * (rotZRange[1] - rotZRange[0]);
    dummy.position.set(x, y, z);
    dummy.rotation.set(0, 0, rz);
    dummy.scale.set(s, s, s);
    dummy.updateMatrix();
    inst.setMatrixAt(i, dummy.matrix);
    if (tintJitter > 0 && typeof inst.setColorAt === 'function') {
      const jt = (k) => Math.max(0, Math.min(1, 1 + (hash2(i, 10 + k, seed) - 0.5) * 2 * tintJitter));
      baseCol.setRGB(jt(0), jt(1), jt(2));
      inst.setColorAt(i, baseCol);
    }
  }
  inst.instanceMatrix.needsUpdate = true;
  if (inst.instanceColor) inst.instanceColor.needsUpdate = true;
  return inst;
}

export function makeFlowMapTexture(T, { size = 128, dirX = 1.0, dirY = 0.0, turbulence = 0.25, seed = 61 } = {}) {
  const len = Math.hypot(dirX, dirY) || 1.0;
  const nx = dirX / len;
  const ny = dirY / len;
  const data = new Uint8Array(size * size * 4);
  for (let y = 0; y < size; y++) {
    const v = y / size;
    for (let x = 0; x < size; x++) {
      const u = x / size;
      const t1 = (fbmTile(u, v, 6, 3, seed) - 0.5) * 2.0 * turbulence;
      const t2 = (fbmTile(u, v, 6, 3, seed + 13) - 0.5) * 2.0 * turbulence;
      const fx = Math.max(-1, Math.min(1, nx + t1));
      const fy = Math.max(-1, Math.min(1, ny + t2));
      const foam = Math.max(0, Math.min(1, fbmTile(u * 1.5, v * 0.5, 8, 3, seed + 29)));
      const idx = (y * size + x) * 4;
      data[idx] = clampByte((fx * 0.5 + 0.5) * 255);
      data[idx + 1] = clampByte((fy * 0.5 + 0.5) * 255);
      data[idx + 2] = clampByte(foam * 255);
      data[idx + 3] = 255;
    }
  }
  return makeDataTex(T, data, size, { srgb: false, repeat: [2, 2] });
}

export function makePOMBrickMaterial(T, {
  color = '#9e503d',
  mortar = '#cfc8bc',
  repeat = [3, 3],
  displacementScale = 0.045,
  roughness = 0.78,
  seed = 41,
} = {}) {
  const maps = makeBrickMaps(T, color, mortar, { repeat, seed });
  const MatCtor = T.MeshPhysicalMaterial || T.MeshStandardMaterial;
  return new MatCtor({
    map: maps.map,
    bumpMap: maps.bumpMap,
    bumpScale: maps.bumpScale,
    displacementMap: maps.bumpMap,
    displacementScale,
    roughnessMap: maps.roughnessMap,
    roughness,
    metalness: 0.02,
  });
}

// ------------------------------------------------------------------
// Lookdev v3: Clearcoat Flake, Leaf Translucency (SSS), CubeCamera Probe
// ------------------------------------------------------------------
export function makeClearcoatFlakeMaterial(T, {
  color = '#d49a1a',
  roughness = 0.28,
  metalness = 0.62,
  clearcoat = 1.0,
  clearcoatRoughness = 0.08,
  flakeScale = 64,
  flakeIntensity = 0.35,
  seed = 83,
} = {}) {
  const size = 128;
  const data = new Uint8Array(size * size * 4);
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const gx = Math.floor((x / size) * flakeScale);
      const gy = Math.floor((y / size) * flakeScale);
      const nx = (hash2(gx, gy, seed) - 0.5) * 2.0 * flakeIntensity;
      const ny = (hash2(gx, gy, seed + 19) - 0.5) * 2.0 * flakeIntensity;
      const idx = (y * size + x) * 4;
      data[idx] = clampByte((nx * 0.5 + 0.5) * 255);
      data[idx + 1] = clampByte((ny * 0.5 + 0.5) * 255);
      data[idx + 2] = 255;
      data[idx + 3] = 255;
    }
  }
  const flakeNormal = makeDataTex(T, data, size, { srgb: false, repeat: [4, 4] });
  const MatCtor = T.MeshPhysicalMaterial || T.MeshStandardMaterial;
  return new MatCtor({
    color,
    roughness,
    metalness,
    clearcoat,
    clearcoatRoughness,
    clearcoatNormalMap: flakeNormal,
    clearcoatNormalScale: new T.Vector2(flakeIntensity, flakeIntensity),
  });
}

export function makeLeafTranslucencyMaterial(T, {
  color = '#4e7c36',
  translucencyColor = '#7cb342',
  roughness = 0.58,
  transmission = 0.22,
  thickness = 0.15,
} = {}) {
  const MatCtor = T.MeshPhysicalMaterial || T.MeshStandardMaterial;
  return new MatCtor({
    color,
    roughness,
    metalness: 0.0,
    transmission,
    thickness,
    sheen: 0.35,
    sheenColor: new T.Color(translucencyColor),
    emissive: new T.Color(translucencyColor),
    emissiveIntensity: 0.08,
    side: T.DoubleSide,
  });
}

export function createCubeReflectionProbe(T, { resolution = 128, near = 0.1, far = 200 } = {}) {
  const renderTarget = new T.WebGLCubeRenderTarget(resolution, {
    generateMipmaps: true,
    minFilter: T.LinearMipmapLinearFilter,
  });
  const cubeCamera = new T.CubeCamera(near, far, renderTarget);
  return {
    cubeCamera,
    renderTarget,
    envMap: renderTarget.texture,
    update(renderer, scene, position) {
      if (position) cubeCamera.position.set(position[0], position[1], position[2]);
      cubeCamera.update(renderer, scene);
    },
  };
}

// ------------------------------------------------------------------
// Broadcast Editorial: Neutral/Accent Highlight + Living City Context
// ------------------------------------------------------------------
const EDITORIAL_ROLES = {
  neutral: { color: '#d8dde4', roughness: 0.62, metalness: 0.04, emissive: '#000000', emissiveIntensity: 0.0 },
  gold:    { color: '#f5b82e', roughness: 0.34, metalness: 0.18, emissive: '#f5b82e', emissiveIntensity: 0.14 },
  cyan:    { color: '#2fa4e7', roughness: 0.28, metalness: 0.08, emissive: '#2fa4e7', emissiveIntensity: 0.12 },
  red:     { color: '#e53935', roughness: 0.36, metalness: 0.05, emissive: '#e53935', emissiveIntensity: 0.16 },
  green:   { color: '#2ecc71', roughness: 0.38, metalness: 0.05, emissive: '#2ecc71', emissiveIntensity: 0.16 },
};

export function makeEditorialHighlightMaterial(T, role = 'neutral') {
  const cfg = EDITORIAL_ROLES[role] || EDITORIAL_ROLES.neutral;
  const MatCtor = T.MeshPhysicalMaterial || T.MeshStandardMaterial;
  return new MatCtor(cfg);
}

export function makeCityContext(T, {
  heroClearance = 16,
  radius = 95,
  buildings = 32,
  trees = 24,
  seed = 97,
} = {}) {
  const group = new T.Group();
  group.name = 'VE_CityContext';
  const roadMat = new T.MeshStandardMaterial({ color: '#343a42', roughness: 0.82 });
  const ground = new T.Mesh(new T.PlaneGeometry(radius * 2.2, radius * 2.2), roadMat);
  ground.rotation.x = -Math.PI / 2;
  ground.position.y = -0.06;
  ground.receiveShadow = true;
  group.add(ground);

  const bldgGeo = new T.BoxGeometry(1, 1, 1);
  const bldgMat = new T.MeshStandardMaterial({ color: '#c4ccd6', roughness: 0.68, metalness: 0.05 });
  const bInst = new T.InstancedMesh(bldgGeo, bldgMat, Math.max(1, buildings));
  const dummy = new T.Object3D();
  for (let i = 0; i < buildings; i++) {
    const ang = hash2(i, 1, seed) * Math.PI * 2;
    const dist = heroClearance + 8 + hash2(i, 2, seed) * (radius - heroClearance - 8);
    const bw = 7 + hash2(i, 3, seed) * 9;
    const bd = 7 + hash2(i, 4, seed) * 9;
    const bh = 10 + hash2(i, 5, seed) * (dist > heroClearance + 28 ? 36 : 16);
    dummy.position.set(Math.cos(ang) * dist, bh * 0.5, Math.sin(ang) * dist);
    dummy.scale.set(bw, bh, bd);
    dummy.rotation.set(0, 0, 0);
    dummy.updateMatrix();
    bInst.setMatrixAt(i, dummy.matrix);
  }
  bInst.instanceMatrix.needsUpdate = true;
  bInst.castShadow = true;
  bInst.receiveShadow = true;
  group.add(bInst);

  const treeGeo = new T.IcosahedronGeometry(1.4, 1);
  const treeMat = new T.MeshStandardMaterial({ color: '#4c8240', roughness: 0.78 });
  const tInst = new T.InstancedMesh(treeGeo, treeMat, Math.max(1, trees));
  for (let j = 0; j < trees; j++) {
    const ang = hash2(j, 11, seed) * Math.PI * 2;
    const dist = heroClearance * 0.85 + hash2(j, 12, seed) * (radius * 0.5);
    const s = 0.8 + hash2(j, 13, seed) * 0.7;
    dummy.position.set(Math.cos(ang) * dist, 1.8 * s, Math.sin(ang) * dist);
    dummy.scale.set(s, s, s);
    dummy.updateMatrix();
    tInst.setMatrixAt(j, dummy.matrix);
  }
  tInst.instanceMatrix.needsUpdate = true;
  group.add(tInst);
  return group;
}
