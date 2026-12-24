#!/usr/bin/env node
/**
 * Export a compiled VE film project's Three.js procedural 3D world to a standalone binary .glb file.
 * Usage: node sdk/mograph/three_scene/export_glb.mjs <project_dir> <out.glb> [--include-arrows]
 */
import fs from 'node:fs';
import path from 'node:path';
import * as THREE from 'three';
import { GLTFExporter } from 'three/examples/jsm/exporters/GLTFExporter.js';
import { buildBlocks } from './blocks_three.mjs';

// Minimal FileReader polyfill for Node.js so GLTFExporter binary mode works without a browser DOM
if (typeof globalThis.FileReader === 'undefined') {
  globalThis.FileReader = class FileReader {
    readAsArrayBuffer(blob) {
      blob.arrayBuffer().then((buf) => {
        this.result = buf;
        if (this.onloadend) this.onloadend({ target: this });
        if (this.onload) this.onload({ target: this });
      }).catch((err) => {
        if (this.onerror) this.onerror(err);
      });
    }
    readAsDataURL(blob) {
      blob.arrayBuffer().then((buf) => {
        const b64 = Buffer.from(buf).toString('base64');
        this.result = `data:${blob.type || 'application/octet-stream'};base64,${b64}`;
        if (this.onloadend) this.onloadend({ target: this });
        if (this.onload) this.onload({ target: this });
      }).catch((err) => {
        if (this.onerror) this.onerror(err);
      });
    }
  };
}

const args = process.argv.slice(2);
if (args.length < 2) {
  console.error('Usage: node export_glb.mjs <project_dir> <out.glb> [--include-arrows]');
  process.exit(2);
}
const [projectDir, outPath] = args;
const includeArrows = args.includes('--include-arrows');

const candidates = ['film.json', 'build/film.compiled.json', 'build/compiled.json', 'build/scene.json'];
const srcPath = candidates.map((c) => path.join(projectDir, c)).find((p) => fs.existsSync(p));
if (!fs.existsSync(srcPath)) {
  console.error(`Missing compiled.json / film.json in ${projectDir}`);
  process.exit(1);
}

const data = JSON.parse(fs.readFileSync(srcPath, 'utf8'));
const rawBlocks = (data.world && data.world.blocks) || data.blocks || [];
const blocks = includeArrows ? rawBlocks : rawBlocks.filter((b) => b.type !== 'force_arrow');

const scene = new THREE.Scene();
scene.name = (data.meta && data.meta.id) || path.basename(projectDir);
const root = new THREE.Group();
root.name = 'VE_Architecture_Zup_to_Yup';
// VE uses Z-up; glTF standard is Y-up -> rotate -90 deg around X so the building stands upright in Blender/glTF viewers
root.rotation.x = -Math.PI / 2;
scene.add(root);

const ctx = {
  add(obj, ...tags) {
    if (!obj) return;
    obj.userData.tags = tags;
    root.add(obj);
  },
};

const look = (data.style && data.style.look) || { mood: 'studio' };
buildBlocks(THREE, ctx, blocks, { look });

// Strip DataTextures/procedural textures whose image lacks HTMLCanvasElement/ImageData for headless Node GLTFExporter,
// preserving every PBR color, roughness, metalness, opacity, and clearcoat cleanly.
let meshCount = 0;
let triCount = 0;
const matNames = new Set();
scene.traverse((obj) => {
  if (obj.isMesh) {
    meshCount++;
    const g = obj.geometry;
    if (g && g.index) triCount += Math.floor(g.index.count / 3);
    else if (g && g.attributes && g.attributes.position) triCount += Math.floor(g.attributes.position.count / 3);
    if (obj.material && obj.material.isShaderMaterial) {
      obj.material = new THREE.MeshStandardMaterial({
        name: 'glazing_interior',
        color: '#4e606b',
        roughness: 0.16,
        metalness: 0.22,
        transparent: true,
        opacity: 0.78,
      });
    }
    const mats = Array.isArray(obj.material) ? obj.material : [obj.material];
    for (const m of mats) {
      if (!m) continue;
      matNames.add(m.name || m.type);
      if (m.map && m.color && m.color.r > 0.96 && m.color.g > 0.96 && m.color.b > 0.96) {
        // Assign representative architectural tint when stripping procedural canvas/data texture for GLB
        const n = (obj.name || '').toLowerCase();
        if (n.includes('plinth')) m.color.set('#d9c5a9');
        else if (n.includes('louver') || n.includes('mul') || n.includes('frame') || n.includes('sill')) m.color.set('#a57140');
        else if (n.includes('water')) m.color.set('#52a4b5');
        else if (n.includes('glass') || n.includes('win')) m.color.set('#5c6f78');
        else m.color.set('#ccc7bc');
      }
      for (const k of ['map', 'bumpMap', 'roughnessMap', 'normalMap', 'metalnessMap', 'alphaMap']) {
        if (m[k]) m[k] = null;
      }
      m.needsUpdate = true;
    }
  }
});

const exporter = new GLTFExporter();
const glbBuffer = await new Promise((resolve, reject) => {
  exporter.parse(
    scene,
    (res) => {
      if (res instanceof ArrayBuffer) resolve(Buffer.from(res));
      else resolve(Buffer.from(JSON.stringify(res)));
    },
    (err) => reject(err),
    { binary: true, onlyVisible: true }
  );
});

fs.mkdirSync(path.dirname(path.resolve(outPath)), { recursive: true });
fs.writeFileSync(outPath, glbBuffer);
const magic = glbBuffer.subarray(0, 4).toString('ascii');
console.log(JSON.stringify({
  out: path.resolve(outPath),
  bytes: glbBuffer.length,
  magic,
  blocks: blocks.length,
  meshes: meshCount,
  triangles: triCount,
  materials: matNames.size,
}));
if (magic !== 'glTF' || glbBuffer.length < 1024) {
  console.error('Invalid GLB output');
  process.exit(1);
}
