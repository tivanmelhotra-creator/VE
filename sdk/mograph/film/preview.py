"""T3-30: Interactive browser preview generator (`python3 -m mograph.film preview <project>`)."""
import json
import shutil
from pathlib import Path

from . import compiler

SDK = Path(__file__).resolve().parents[2]
THREE_DIR = SDK / "mograph" / "three_scene"

HTML_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>VE Interactive Preview — __TITLE__</title>
<style>
  body { margin: 0; font-family: system-ui, sans-serif; background: #14171c; color: #eceef2; display: flex; flex-direction: column; height: 100vh; }
  header { padding: 10px 16px; background: #1c2028; display: flex; gap: 12px; align-items: center; flex-wrap: wrap; border-bottom: 1px solid #2b313c; }
  main { flex: 1; display: flex; justify-content: center; align-items: center; overflow: hidden; position: relative; }
  canvas { max-height: calc(100vh - 130px); max-width: 100%; aspect-ratio: 9 / 16; box-shadow: 0 12px 40px rgba(0,0,0,0.45); border-radius: 6px; }
  footer { padding: 10px 16px; background: #1c2028; border-top: 1px solid #2b313c; display: flex; flex-direction: column; gap: 8px; }
  .row { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; }
  button { background: #2d3544; color: #fff; border: 1px solid #414c61; padding: 6px 12px; border-radius: 5px; cursor: pointer; font-size: 13px; }
  button.active, button:hover { background: #168ad5; border-color: #168ad5; }
  input[type="range"] { flex: 1; min-width: 200px; }
  .meta { font-family: monospace; font-size: 13px; color: #9fb0c8; }
</style>
<script type="importmap">
{
  "imports": {
    "three": "./three/three.module.js"
  }
}
</script>
</head>
<body>
<header>
  <strong>VE Preview: __TITLE__</strong>
  <button id="btnPlay">Play</button>
  <button id="btnCam">Camera: Film</button>
  <span id="info" class="meta">f=0 / t=0.00s</span>
</header>
<main id="stage"></main>
<footer>
  <div class="row">
    <input id="scrubber" type="range" min="0" max="1" value="0" step="1" />
  </div>
  <div id="shots" class="row"></div>
</footer>
<script type="module">
import * as T from 'three';
import { OrbitControls } from './jsm/controls/OrbitControls.js';
import { buildBlocks } from './blocks_three.mjs';
import { evaluateMerged, applyChannelsToObject } from './film.mjs';

const compiled = await (await fetch('./film.compiled.json')).json();
const render = compiled.render;
const fps = render.fps || 24;
const total = render.frames || 1;

const W = 540, H = 960;
const renderer = new T.WebGLRenderer({ antialias: true });
renderer.setSize(W, H, false);
renderer.outputColorSpace = T.SRGBColorSpace;
document.getElementById('stage').appendChild(renderer.domElement);

const scene = new T.Scene();
scene.background = new T.Color('#f3f0e9');
const key = new T.DirectionalLight(0xfffaf0, 2.2);
key.position.set(14, 22, 16);
scene.add(key);
scene.add(new T.HemisphereLight(0xf6f3ec, 0xc8c0b4, 0.95));

const world = new T.Group();
world.rotation.x = -Math.PI / 2;
scene.add(world);

const objects = [];
const ctx = {
  add(obj, ...tags) {
    if (!obj.parent) world.add(obj);
    obj.userData.veTags = tags.filter(Boolean);
    obj.userData.veBasePos = obj.position.clone();
    obj.userData.veBaseRotZ = obj.rotation.z;
    obj.userData.veBaseScale = obj.scale.clone();
    if (obj.material) {
      obj.userData.veBaseOpacity = obj.material.opacity ?? 1.0;
      obj.userData.veBaseTransparent = Boolean(obj.material.transparent);
      obj.userData.veBaseEmissive = obj.material.emissive ? obj.material.emissive.clone() : new T.Color(0);
      obj.userData.veBaseEmissiveIntensity = obj.material.emissiveIntensity ?? 0.0;
    }
    objects.push(obj);
    return obj;
  }
};
buildBlocks(T, ctx, render.blocks || []);

const filmCam = new T.PerspectiveCamera(25, W / H, 0.1, 2000);
const freeCam = new T.PerspectiveCamera(35, W / H, 0.1, 2000);
freeCam.position.set(16, 12, 16);
const controls = new OrbitControls(freeCam, renderer.domElement);
controls.enableDamping = true;

let freeMode = false;
let playing = false;
let frame = 0;

const scrubber = document.getElementById('scrubber');
scrubber.max = String(Math.max(0, total - 1));
const info = document.getElementById('info');
const btnPlay = document.getElementById('btnPlay');
const btnCam = document.getElementById('btnCam');

const shotsDiv = document.getElementById('shots');
for (const s of render.shots || []) {
  const b = document.createElement('button');
  b.textContent = `${s.id} (${(s.f0 / fps).toFixed(1)}s)`;
  b.onclick = () => { frame = s.f0; scrubber.value = String(frame); draw(frame); };
  shotsDiv.appendChild(b);
}

btnPlay.onclick = () => {
  playing = !playing;
  btnPlay.textContent = playing ? 'Pause' : 'Play';
  btnPlay.classList.toggle('active', playing);
};
btnCam.onclick = () => {
  freeMode = !freeMode;
  btnCam.textContent = freeMode ? 'Camera: Free Orbit' : 'Camera: Film';
  btnCam.classList.toggle('active', freeMode);
  if (freeMode) { freeCam.position.copy(filmCam.position); controls.update(); }
};
scrubber.oninput = () => { frame = Number(scrubber.value); draw(frame); };

function draw(f) {
  const idx = Math.max(0, Math.min(total - 1, Math.round(f)));
  const row = render.camera_yup[idx];
  const [lx, ly, lz, qw, qx, qy, qz, lens, near, far] = row;
  filmCam.position.set(lx, ly, lz);
  filmCam.quaternion.set(qx, qy, qz, qw);
  filmCam.fov = (2 * Math.atan(18 / lens) * 180) / Math.PI;
  filmCam.near = near;
  filmCam.far = far;
  filmCam.setViewOffset(W, H, 0, -render.shift_y * H, W, H);
  filmCam.updateProjectionMatrix();

  const ch = render.channels || {};
  const piv = render.pivots || {};
  for (const obj of objects) {
    applyChannelsToObject(T, obj, evaluateMerged(ch, obj.userData.veTags, idx), piv, (names) => evaluateMerged(ch, names, idx));
  }
  const shot = (render.shots || []).find(s => idx >= s.f0 && idx < s.f1);
  info.textContent = `f=${idx}/${total - 1} | t=${(idx / fps).toFixed(2)}s | shot=${shot ? shot.id : '-'}`;
  renderer.render(scene, freeMode ? freeCam : filmCam);
}

let lastT = performance.now();
function loop(now) {
  requestAnimationFrame(loop);
  if (playing && now - lastT >= 1000 / fps) {
    lastT = now;
    frame = (frame + 1) % total;
    scrubber.value = String(frame);
  }
  if (freeMode) controls.update();
  draw(frame);
}
draw(0);
requestAnimationFrame(loop);
</script>
</body>
</html>
"""


def build_preview(project, out_dir=None):
    proj = Path(project).resolve()
    compiled = compiler.compile_project(proj, with_plates=False)
    dst = Path(out_dir or (proj / "build" / "preview")).resolve()
    dst.mkdir(parents=True, exist_ok=True)

    (dst / "film.compiled.json").write_text(json.dumps(compiled, ensure_ascii=False), encoding="utf-8")
    for fname in ("film.mjs", "blocks_three.mjs"):
        shutil.copy2(THREE_DIR / fname, dst / fname)
    lighting_src = SDK / "mograph" / "film" / "studio_lighting.json"
    if lighting_src.exists():
        shutil.copy2(lighting_src, dst / "studio_lighting.json")

    three_build = THREE_DIR / "node_modules" / "three" / "build"
    if three_build.is_dir():
        (dst / "three").mkdir(exist_ok=True)
        for tf in ("three.module.js", "three.core.js"):
            if (three_build / tf).exists():
                shutil.copy2(three_build / tf, dst / "three" / tf)
    orbit_src = THREE_DIR / "node_modules" / "three" / "examples" / "jsm" / "controls" / "OrbitControls.js"
    if orbit_src.exists():
        (dst / "jsm" / "controls").mkdir(parents=True, exist_ok=True)
        shutil.copy2(orbit_src, dst / "jsm" / "controls" / "OrbitControls.js")

    title = compiled.get("meta", {}).get("id", proj.name)
    (dst / "index.html").write_text(HTML_TEMPLATE.replace("__TITLE__", str(title)), encoding="utf-8")
    return dst
