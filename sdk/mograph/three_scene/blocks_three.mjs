/**
 * Three.js Z-up geometry builders for all 14 version-1 VE blocks (mirroring blocks_bpy.py).
 *
 * Every mesh is built directly in Blender's Z-up coordinate system (inside `world` which has
 * rotation.x = -Math.PI/2) and registered individually with its block id, tags, and indexed
 * sub-tags (`${bid}.${tag}`, `${bid}.${tag}.${idx}`), so cues animate parts without hiding siblings.
 */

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

function cornerSigns(code) {
  return [code.includes('+x') ? 1 : -1, code.includes('+y') ? 1 : -1];
}

function makePalette(T) {
  const mat = (hex, rough = 0.75, metal = 0.0, alpha = 1.0) => {
    const opts = {
      color: new T.Color(hex),
      roughness: rough,
      metalness: metal,
    };
    if (alpha < 0.999) {
      opts.transparent = true;
      opts.opacity = alpha;
      opts.depthWrite = false;
    }
    return new T.MeshStandardMaterial(opts);
  };
  const roles = {};
  for (const [k, hx] of Object.entries(ROLE_HEX)) roles[k] = mat(hx, 0.42, 0.05);
  return {
    concrete: mat('#d8d2c6', 0.78, 0.0),
    slab: mat('#cbc4b6', 0.80, 0.0),
    plinth: mat('#c4bdb0', 0.84, 0.0),
    steel: mat('#2f4858', 0.35, 0.82),
    rebar: mat('#4b5563', 0.38, 0.85),
    frame: mat('#262b31', 0.40, 0.65),
    glass: mat('#9bc4d8', 0.08, 0.05, 0.32),
    wood: mat('#c29263', 0.62, 0.0),
    accent: mat('#e6513b', 0.45, 0.05),
    strip: mat('#008974', 0.55, 0.05),
    crack: mat('#1a1d21', 0.70, 0.0),
    roles,
  };
}

function makeBox(T, name, pos, size, mat) {
  const geo = new T.BoxGeometry(size[0], size[1], size[2]);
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
  const obj = makeBox(T, `${bid}_base`, vadd(at, [0, 0, -h / 2]), [w, d, h], mats.plinth);
  ctx.add(obj, bid, `${bid}.base`);
}

function buildGround(T, ctx, bid, at, p, mats) {
  if (Math.abs((p.z ?? -0.46) - (-0.46)) > 0.05) {
    const s = p.size || 260;
    const obj = makeBox(T, `${bid}_ground`, vadd(at, [0, 0, p.z - 0.025]), [s, s, 0.05], mats.plinth);
    ctx.add(obj, bid, `${bid}.base`);
  }
}

function buildRcBuilding(T, ctx, bid, at, p, mats) {
  const gx = p.grid_x;
  const gy = p.grid_y;
  const storeys = Math.round(p.storeys);
  const sh = Number(p.storey_h);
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
  const colH = sh - slabT - 0.006;

  const wxSpan = Math.max(0.5, Math.abs(fcX - cx));
  const wySpan = Math.max(0.5, Math.abs(fcY - cy));
  const cornerSag = (wx, wy) => {
    const ux = Math.max(0, 1 - Math.abs((wx - at[0]) - fcX) / wxSpan);
    const uy = Math.max(0, 1 - Math.abs((wy - at[1]) - fcY) / wySpan);
    return 0.16 * Math.pow(ux * uy, 1.5);
  };

  for (let s = 0; s < storeys; s++) {
    const zBot = s * sh;
    const zSlab = (s + 1) * sh - slabT / 2;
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
    const sl = makeSagBox(T, `${bid}_slab_s${s}`, vadd(at, [cx, cy, zSlab]), [sw, sd, slabT], mats.slab, cornerSag, 8);
    ctx.add(sl, bid, `${bid}.slab`, `${bid}.corner_slab`, ...sTags);

    // Perimeter beams
    const bz = zSlab - slabT / 2 - beamH / 2 - 0.003;
    for (const y of [minY, maxY]) {
      for (let i = 0; i < gx.length - 1; i++) {
        const lx = (gx[i + 1] - gx[i]) - colW - 0.01;
        if (lx > 0.1) {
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
        if (ly > 0.1) {
          const my = (gy[j] + gy[j + 1]) / 2;
          const isCb = Math.abs(x - fcX) < 1e-4 && (Math.abs(gy[j] - fcY) < 1e-4 || Math.abs(gy[j + 1] - fcY) < 1e-4);
          const bm = isCb
            ? makeSagBox(T, `${bid}_by_s${s}_${j}_${x.toFixed(1)}`, vadd(at, [x, my, bz]), [beamW, ly, beamH], mats.concrete, cornerSag, 8)
            : makeBox(T, `${bid}_by_s${s}_${j}_${x.toFixed(1)}`, vadd(at, [x, my, bz]), [beamW, ly, beamH], mats.concrete);
          ctx.add(bm, bid, `${bid}.beam`, ...(isCb ? [`${bid}.corner_beam`] : []), ...sTags);
        }
      }
    }

    if (p.facade) {
      const gz = zBot + sh * 0.45;
      const gh = sh - slabT - beamH - 0.12;
      if (gh > 0.3) {
        const gl = makeBox(T, `${bid}_gl_s${s}`, vadd(at, [fcX - sx * 0.9, fcY - sy * 0.08, gz]), [1.4, 0.03, gh], mats.glass);
        ctx.add(gl, bid, `${bid}.facade`, `${bid}.corner_glass`, ...sTags);
      }
    }

    const coreX = cx - sx * (sw * 0.22);
    const coreY = cy - sy * (sd * 0.22);
    const coreObj = makeBox(T, `${bid}_core_s${s}`, vadd(at, [coreX, coreY, zBot + colH / 2 + 0.003]), [1.1, 0.22, colH], mats.concrete);
    ctx.add(coreObj, bid, `${bid}.core`, ...sTags);

    const intObj = makeBox(T, `${bid}_int_s${s}`, vadd(at, [cx, cy, zBot + colH / 2 + 0.003]), [0.14, Math.max(0.8, sd * 0.35), colH - 0.04], mats.slab);
    ctx.add(intObj, bid, `${bid}.interior`, ...sTags);
  }

  if (p.roof) {
    const rz = storeys * sh + 0.22;
    const ph = 0.40, pt = 0.16;
    const parapets = [
      ['n', [cx, y1 - pt / 2 - 0.01, rz], [sw - 0.04, pt, ph]],
      ['s', [cx, y0 + pt / 2 + 0.01, rz], [sw - 0.04, pt, ph]],
      ['e', [x1 - pt / 2 - 0.01, cy, rz], [pt, sd - 2 * pt - 0.04, ph]],
      ['w', [x0 + pt / 2 + 0.01, cy, rz], [pt, sd - 2 * pt - 0.04, ph]],
    ];
    for (const [nm, pos, sz] of parapets) {
      ctx.add(makeBox(T, `${bid}_parapet_${nm}`, vadd(at, pos), sz, mats.slab), bid, `${bid}.roof`);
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
    buildWallOpening(T, ctx, bid, vadd(at, [0, -d / 2 + t / 2, 0]), {
      size: [w - 2 * t - 0.02, h], thickness: t,
      opening: [0, h * 0.25, w * 0.55, h * 0.5], fill: 'glass', recess: 0.05, frame: 0.04,
    }, mats, `${bid}_front`, [`${bid}.window`]);
  }
  if (p.door) {
    const dw = Math.min(0.95, w * 0.32);
    const dh = Math.min(2.05, h * 0.82);
    ctx.add(makeBox(T, `${bid}_door`, vadd(at, [w / 2 - t / 2 + 0.02, -d * 0.15, dh / 2 + 0.01]),
      [0.06, dw, dh], mats.wood), bid, `${bid}.door`);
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
  const headLen = Math.min(0.45, len * 0.32);
  const shaftEnd = va.clone().addScaledVector(dir.clone().normalize(), Math.max(0.05, len - headLen));
  const stem = makeCylinder(T, `${bid}_stem`, a, [shaftEnd.x, shaftEnd.y, shaftEnd.z], p.form === 'flat' ? 0.06 : 0.065, mat, 12);
  const tipGeo = new T.ConeGeometry(p.form === 'flat' ? 0.16 : 0.15, headLen, 14);
  const tip = new T.Mesh(tipGeo, mat.clone());
  tip.name = `${bid}_tip`;
  tip.position.copy(shaftEnd).add(vb).multiplyScalar(0.5);
  tip.quaternion.setFromUnitVectors(new T.Vector3(0, 1, 0), dir.clone().normalize());
  tip.castShadow = true;
  if (p.form === 'flat') {
    stem.userData.veGrowX = true;
    ctx.add(stem, bid, `${bid}.stem`, `${bid}.tip`);
    ctx.add(tip, bid, `${bid}.stem`, `${bid}.tip`);
  } else {
    ctx.add(stem, bid, `${bid}.stem`);
    ctx.add(tip, bid, `${bid}.tip`);
  }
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
  const mat = (mats.roles[p.role] || mats.roles.load).clone();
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
  ctx.add(makeTube(T, `${bid}_tube`, pts, Number(p.radius || 0.06), mats.roles[p.role] || mats.roles.tension, false), bid, `${bid}.tube`);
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

export function buildBlocks(T, ctx, resolvedBlocks) {
  const mats = makePalette(T);
  for (const blk of resolvedBlocks || []) {
    const fn = BUILDERS[blk.type];
    if (fn) fn(T, ctx, blk.id, blk.at || [0, 0, 0], blk.params || {}, mats);
  }
}
