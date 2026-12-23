/**
 * Level-2 geometric & raycast doctor for engine="three" (no Blender required).
 * Reads compiled film JSON and checks G01 (empty geometry), G04, G05, M01 and P01.
 * G02, G03, G06, G07 and G08 are not implemented yet and are reported as SKIPPED.
 */
import { readFileSync, writeFileSync } from 'node:fs';
import * as T from './node_modules/three/build/three.module.js';
import { buildBlocks } from './blocks_three.mjs';

const [, , compiledPath, outPath] = process.argv;
const compiled = JSON.parse(readFileSync(compiledPath, 'utf-8'));

const root = new T.Group();
const objects = [];
const byTag = new Map();
const ctx = {
  add(obj, ...tags) {
    root.add(obj);
    objects.push(obj);
    for (const tag of tags.filter(Boolean)) {
      const arr = byTag.get(tag) || [];
      arr.push(obj);
      byTag.set(tag, arr);
    }
    return obj;
  },
};

buildBlocks(T, ctx, compiled.render?.blocks || []);
root.updateMatrixWorld(true);

const findings = [];
const addFinding = (id, where, message, fix, measured = null, limit = null, level = 'error') => {
  findings.push({ id, level, where, message, fix, measured, limit });
};

// G01: degenerate / empty meshes, M01: missing materials
const boxes = [];
let totalTris = 0;
for (const obj of objects) {
  if (!obj.isMesh) continue;
  if (!obj.material) {
    addFinding('M01', obj.name || 'mesh', 'mesh has no material', 'assign a standard material');
  }
  const box = new T.Box3().setFromObject(obj);
  const sz = new T.Vector3();
  box.getSize(sz);
  if (box.isEmpty() || (sz.x < 1e-4 && sz.y < 1e-4 && sz.z < 1e-4)) {
    addFinding('G01', obj.name || 'mesh', 'zero-size geometry', 'check block dimensions');
  } else {
    boxes.push({ obj, box, sz });
  }
  const geo = obj.geometry;
  if (geo) {
    totalTris += geo.index ? geo.index.count / 3 : (geo.attributes.position?.count || 0) / 3;
  }
}

// P01: every non-ground block produced at least one mesh
for (const blk of compiled.render?.blocks || []) {
  if (blk.type === 'ground') continue;
  if (!(byTag.get(blk.id) || []).length) {
    addFinding('P01', blk.id, `block ${blk.type} produced no meshes`, 'check block params');
  }
}

// G04: nothing sinks below the studio floor (same limit as doctor_bpy.py)
const FLOOR_Z = -0.46;
const ground = new Set((compiled.render?.blocks || []).filter(b => b.type === 'ground').flatMap(b => byTag.get(b.id) || []));
for (const { obj, box } of boxes) {
  if (!ground.has(obj) && box.min.z < FLOOR_Z - 0.01) {
    addFinding('G04', obj.name || 'mesh', 'goes below the floor', 'raise it above the studio floor',
      Math.round(box.min.z * 1000) / 1000, `>= ${FLOOR_Z - 0.01}`);
  }
}

// G05: camera inside solid mesh at shot start/mid/end (in Z-up coordinates)
const posesZ = compiled.render?.camera || [];
for (const shot of compiled.render?.shots || []) {
  const frames = [shot.f0, Math.floor((shot.f0 + shot.f1) / 2), Math.max(shot.f0, shot.f1 - 1)];
  for (const f of frames) {
    const row = posesZ[f];
    if (!row) continue;
    const camPt = new T.Vector3(row[0], row[1], row[2]);
    for (const { obj } of boxes) {
      // oriented box: a world AABB around a rotated part would report false hits
      obj.geometry.computeBoundingBox();
      if (obj.geometry.boundingBox.containsPoint(obj.worldToLocal(camPt.clone()))) {
        addFinding('G05', `${shot.id} f${f}`, `camera inside ${obj.name}`, 'pull camera back');
        break;
      }
    }
  }
}

const out = {
  engine: 'three',
  meshes: boxes.length,
  triangles: Math.round(totalTris),
  findings,
  unimplemented: ['G02', 'G03', 'G06', 'G07', 'G08'],
};
writeFileSync(outPath, JSON.stringify(out, null, 2), 'utf-8');
