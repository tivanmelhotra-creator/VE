import {createInterface} from 'node:readline';
import {existsSync} from 'node:fs';
import {readFile} from 'node:fs/promises';
import {validate} from './scene.mjs';

const rl=createInterface({input:process.stdin,crlfDelay:Infinity});
const send=o=>process.stdout.write(JSON.stringify(o)+'\n');
let browser, page;

function chromiumOpts() {
  const args=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-dev-shm-usage','--no-sandbox'];
  const envPath=process.env.VE_CHROMIUM_PATH || process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH;
  if(envPath && existsSync(envPath)) return {executablePath:envPath, args};
  return {args};
}

async function launchChromium(chromium) {
  const opts=chromiumOpts();
  try {
    return await chromium.launch(opts);
  } catch (err) {
    if(!opts.executablePath) {
      for(const fallback of ['/usr/bin/chromium','/usr/bin/chromium-browser','/usr/bin/google-chrome']) {
        if(existsSync(fallback)) return await chromium.launch({...opts, executablePath:fallback});
      }
    }
    throw err;
  }
}

import {resolve, join} from 'node:path';

async function setupPage(extraFiles = null, assetsRoot = null) {
  const {chromium}=await import('playwright');
  browser=await launchChromium(chromium);
  page=await browser.newPage({serviceWorkers:'block'});
  const local='http://ve-scene.invalid';
  const html=`<!doctype html><meta charset="utf-8"><script type="importmap">{"imports":{"three":"/three/three.module.js"}}</script>`;
  const files=new Map(['scene.mjs','kit.mjs','player.mjs','film.mjs','blocks_three.mjs','pbr_textures.mjs'].map(f=>['/'+f,new URL(f,import.meta.url)]));
  for(const f of ['three.module.js','three.core.js']) files.set('/three/'+f,new URL('node_modules/three/build/'+f,import.meta.url));
  files.set('/RoomEnvironment.js',new URL('node_modules/three/examples/jsm/environments/RoomEnvironment.js',import.meta.url));
  files.set('/studio_lighting.json',new URL('../film/studio_lighting.json',import.meta.url));
  files.set('/jsm/loaders/GLTFLoader.js',new URL('node_modules/three/examples/jsm/loaders/GLTFLoader.js',import.meta.url));
  files.set('/jsm/utils/BufferGeometryUtils.js',new URL('node_modules/three/examples/jsm/utils/BufferGeometryUtils.js',import.meta.url));
  if(extraFiles) {
    for(const [k,v] of extraFiles) files.set(k,v);
  }
  const safeRoot = assetsRoot ? resolve(assetsRoot) : null;
  await page.route('**/*',async route=>{
    const u=new URL(route.request().url());
    if (u.origin!==local) return route.abort();
    if (u.pathname==='/') return route.fulfill({contentType:'text/html',body:html});
    const f=files.get(u.pathname);
    if (f) return route.fulfill({contentType: u.pathname.endsWith('.json') ? 'application/json' : 'text/javascript', body: await readFile(f)});
    if (safeRoot && u.pathname.startsWith('/assets/parts/') && u.pathname.endsWith('.glb')) {
      const rel = u.pathname.slice(1);
      if (rel.includes('..')) return route.abort();
      const target = resolve(join(safeRoot, rel));
      if (!target.startsWith(safeRoot) || !existsSync(target)) return route.abort();
      return route.fulfill({contentType:'model/gltf-binary',body:await readFile(target)});
    }
    return route.abort();
  });
  await page.goto(local);
  return page;
}

try {
  for await (const line of rl) {
    const msg=JSON.parse(line);
    if(msg.cmd==='check') {validate(msg.config);send({ok:true});break;}
    if(msg.cmd==='init') {
      validate(msg.config);
      const extra=msg.script ? [['/custom.mjs',msg.script]] : null;
      await setupPage(extra);
      const backend=await page.evaluate(async ({config,w,h,script})=>{
        const {initialize}=await import('/player.mjs');
        const plugin=script?await import('/custom.mjs'):null;
        return initialize(config,w,h,plugin);
      },msg);
      if(!backend || typeof backend !== 'string') throw Error('WebGL renderer backend unavailable');
      send({backend});continue;
    }
    if(msg.cmd==='init_film') {
      await setupPage(null, msg.assetsRoot || null);
      const res=await page.evaluate(async ({compiled,w,h,options})=>{
        const {initialize,renderFrame,getLoadedParts}=await import('/film.mjs');
        const backend=await initialize(compiled,w||1080,h||1920,options||{});
        window.veFrame=(f,cam)=>({png:renderFrame(f,cam)});
        return {backend, loadedParts: getLoadedParts()};
      },msg);
      if(!res.backend || typeof res.backend !== 'string') throw Error('WebGL renderer backend unavailable');
      send(res);continue;
    }
    if(msg.cmd==='render'&&page) {
      let timer;
      try {
        const arg=msg.f!==undefined?msg.f:msg.t;
        send(await Promise.race([page.evaluate(([v,cam])=>window.veFrame(v,cam),[arg,msg.camera||null]),new Promise((_,reject)=>{
          timer=setTimeout(()=>reject(Error('frame exceeded 45 s')),45000);
        })]));
      } finally {clearTimeout(timer);}
      continue;
    }
    throw Error('invalid worker command');
  }
} catch (e) {send({error:e.message});process.exitCode=1;}
finally {rl.close();await browser?.close();}
