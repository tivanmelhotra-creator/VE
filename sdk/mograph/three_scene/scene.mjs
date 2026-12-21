import * as T from 'three';
import * as kit from './kit.mjs';

export const easing = Object.freeze({linear:u=>u, smooth:u=>u*u*(3-2*u), smoother:u=>u*u*u*(u*(u*6-15)+10), step:()=>0});
const vector=(v,n=3)=>Array.isArray(v)&&v.length===n&&v.every(Number.isFinite);
const color=v=>typeof v==='string' && /^#[0-9a-f]{6}$/i.test(v);
const check=(ok,msg)=>{if(!ok) throw Error(msg);};
const num=(v,lo,hi)=>Number.isFinite(v)&&v>=lo&&v<=hi;
const positive=v=>num(v,.001,1000);
export function sample(keys,t,fallback) {
  if(!keys?.length) return fallback;
  if(t<=keys[0][0]) return keys[0][1];
  for(let i=1;i<keys.length;i++) {
    const [b,y,e='smooth']=keys[i], [a,x]=keys[i-1];
    if(t===b) return y;
    if(t<b) {
      const u=easing[e]((t-a)/(b-a));
      if(Array.isArray(x)) return x.map((n,j)=>T.MathUtils.lerp(n,y[j],u));
      return typeof x==='boolean' ? x : T.MathUtils.lerp(x,y,u);
    }
  }
  return keys.at(-1)[1];
}
const stateTypes={position:vector,rotation:vector,scale:v=>vector(v)&&v.every(positive),visible:v=>typeof v==='boolean',
  opacity:v=>num(v,0,1),value:v=>num(v,-100,100),progress:v=>num(v,0,1),highlight:v=>num(v,0,1)};
const fields={ group:[], box:['size','finish','bevel'], member:['a','b','profile','width','depth','wall','deform'],
  truss:['span','height','panels','pattern','chord','web','deform'], building:['span','depth','stories','story','bays','bayDepth','cantilever','transfer','glassOpacity'],
  bracing:['span','depth','panels','width'], connection:['width','depth','height','boltRadius'],
  arrow:['direction','length','radius','pulse','frequency','role','attach','attachAt'], script:['params'] };
const section={profile:v=>['solid','hss','i','channel','angle'].includes(v),width:positive,depth:positive,wall:positive};
const has=(o,k)=>Object.hasOwn(o,k);
function keysOnly(o,allowed,id) {
  check(o && typeof o==='object' && !Array.isArray(o),`${id} must be an object`);
  for(const k of Object.keys(o)) check(allowed.includes(k),`${id}: unknown key ${k}`);
}
function validateKeys(keys,valid,id) {
  check(Array.isArray(keys)&&keys.length,`${id}: expected nonempty keyframe list`);
  let last=-Infinity;
  for(const k of keys) {
    check(Array.isArray(k)&&[2,3].includes(k.length)&&Number.isFinite(k[0])&&k[0]>last&&valid(k[1])&&(k.length===2||has(easing,k[2])),`${id}: invalid or unordered keyframe ${JSON.stringify(k)}`);
    last=k[0];
  }
}
export function validate(cfg) {
  keysOnly(cfg,['version','shots','script','shadowSize'],'three_scene');
  check([1,2].includes(cfg.version),'three_scene.version must be 1 or 2');
  check(cfg.shadowSize===undefined||[256,512,1024,2048].includes(cfg.shadowSize),'invalid shadowSize');
  check(Array.isArray(cfg.shots)&&cfg.shots.length&&cfg.shots.length<=80,'expected 1–80 shots');
  let previous=-Infinity;
  const shotIds=new Set();
  for(const s of cfg.shots) {
    keysOnly(s,['id','t','camera','studio','nodes','tracks','anchors','cards'],'shot');
    check(typeof s.id==='string'&&s.id&&!shotIds.has(s.id)&&Number.isFinite(s.t)&&s.t>previous,`invalid shot id/start: ${s.id}`);
    shotIds.add(s.id); previous=s.t;
    keysOnly(s.camera,['position','target','fov','fit'],`${s.id}.camera`);
    for(const k of ['position','target','fov']) if((!s.camera.fit&&k!=='fov')||s.camera[k]) validateKeys(s.camera[k],k==='fov'?v=>num(v,10,100):vector,`${s.id}.camera.${k}`);
    if(s.camera.fit) {
      const f=s.camera.fit;
      keysOnly(f,['node','azimuth','elevation','padding'],`${s.id}.camera.fit`);
      check(!s.camera.position&&!s.camera.target&&typeof f.node==='string',`${s.id}: fit replaces position/target and requires node`);
      if(f.padding!==undefined) check(Array.isArray(f.padding)&&f.padding.length===4&&f.padding.every(x=>num(x,0,.44))&&f.padding[0]+f.padding[2]<.85&&f.padding[1]+f.padding[3]<.85,`${s.id}: invalid [left,top,right,bottom] fit padding`);
      for(const k of ['azimuth','elevation']) if(f[k]!==undefined) {
        const valid=k==='azimuth'?Number.isFinite:v=>num(v,-85,85);
        if(Array.isArray(f[k])) validateKeys(f[k],valid,`fit.${k}`);else check(valid(f[k]),`invalid fit.${k}`);
      }
    }
    const studio=s.studio??{};
    keysOnly(studio,['color','ground','center','radius','grid','preset','ibl'],`${s.id}.studio`);
    for(const [k,v] of Object.entries(studio)) check(({color,preset:v=>Object.hasOwn(studios,v),ibl:v=>num(v,0,3),ground:Number.isFinite,center:vector,radius:positive,grid:v=>typeof v==='boolean'})[k](v),`${s.id}.studio.${k}: invalid value`);
    check(Array.isArray(s.nodes)&&s.nodes.length<=300,`${s.id}: expected up to 300 nodes`);
    const ids=new Map(), anchors=new Set();
    for(const n of s.nodes) {
      check(n && has(fields,n.type),`${s.id}: unknown node type ${n?.type}`);
      keysOnly(n,['id','type','parent','position','rotation','scale','visible','opacity','value','progress','highlight','color',...fields[n.type]],n.id);
      check(typeof n.id==='string'&&/^[A-Za-z][\w-]*$/.test(n.id)&&!ids.has(n.id),`${s.id}: invalid or duplicate node id ${n.id}`);
      check(n.parent===undefined||ids.has(n.parent),`${n.id}: declare parent first`);
      for(const [k,v] of Object.entries(n)) {
        const fn = has(stateTypes,k) ? stateTypes[k] : has(section,k)&&!(k==='depth'&&n.type==='connection') ? section[k] : ({
          color,bevel:positive,finish:v=>['steel','concrete'].includes(v),glassOpacity:v=>num(v,.05,.85),
          attach:v=>typeof v==='string'&&anchors.has(v)&&ids.get(v.split('.')[0])!=='arrow',attachAt:v=>['tail','tip'].includes(v), size:v=>vector(v)&&v.every(positive),a:vector,b:vector, direction:v=>vector(v)&&kit.vec(v).lengthSq()>0,
          span:positive,height:positive,story:v=>num(v,.7,100),depth:positive,width:positive,boltRadius:positive,
          panels:v=>Number.isInteger(v)&&num(v,1,40),stories:v=>Number.isInteger(v)&&num(v,1,20),
          bays:v=>Number.isInteger(v)&&num(v,1,12),bayDepth:v=>Number.isInteger(v)&&num(v,1,12),
          transfer:v=>Number.isInteger(v)&&num(v,0,(n.stories??5)-1),cantilever:v=>num(v,0,100),
          pattern:v=>['warren','pratt','howe'].includes(v),role:v=>has(kit.roles,v),length:positive,radius:positive,pulse:v=>num(v,0,.85),frequency:positive,
        })[k];
        if(fn) check(fn(v),`${s.id}.${n.id}.${k}: invalid value`);
      }
      if(n.type==='box') check(vector(n.size),`${n.id}: size required`);
      if(n.type==='member') check(vector(n.a)&&vector(n.b)&&kit.vec(n.a).distanceToSquared(kit.vec(n.b))>1e-10,`${n.id}: distinct a,b required`);
      if(n.type==='script') check(cfg.script,`${n.id}: three_scene.script required`);
      if(n.deform) {
        keysOnly(n.deform,['kind','axis'],`${n.id}.deform`);
        check(['flexure','simple_bending','cantilever_bending','fixed_bending','buckling'].includes(n.deform.kind)&&(!has(n.deform,'axis')||(vector(n.deform.axis)&&kit.vec(n.deform.axis).lengthSq()>0)),`${n.id}: invalid deformation`);
      }
      for(const p of [n.chord,n.web]) if(p!==undefined) {
        keysOnly(p,Object.keys(section),`${n.id}.section`);
        for(const [k,v] of Object.entries(p)) check(section[k](v),`${n.id}: invalid section ${k}`);
        const w=p.width??(p===n.chord ? .22 : .12), d=p.depth??w;
        check(p.wall===undefined||p.wall<Math.min(w,d)/2,`${n.id}: section wall too thick`);
      }
      if(n.type==='member') check(n.wall===undefined||n.wall<Math.min(n.width??.16,n.depth??n.width??.16)/2,`${n.id}: section wall too thick`);
      ids.set(n.id,n.type);
      anchors.add(n.id);
      for(const a of ({member:['mid','start','end'],truss:['top','bottom','tip'],connection:['plate','bolt','foundation','gap','boltAxis','upliftLeft','upliftRight'],building:['transfer']})[n.type]??[]) anchors.add(`${n.id}.${a}`);
    }
    if(s.camera.fit) check(ids.has(s.camera.fit.node),`${s.id}: unknown camera.fit node`);
    for(const [id,a] of Object.entries(s.anchors??{})) {
      keysOnly(a,['node','point'],`${s.id}.anchors.${id}`);
      check(!anchors.has(id)&&vector(a.point)&&(a.node===undefined||ids.has(a.node)),`${s.id}: invalid anchor ${id}`);
      anchors.add(id);
    }
    for(const [id,map] of Object.entries(s.tracks??{})) {
      const [name,part,...rest]=id.split('.');
      const match=part?.match(/^(facade|slab|posts)-(\d+)$/);
      const stories=s.nodes.find(n=>n.id===name)?.stories??5;
      const floor=match && Number(match[2]) < stories+(match[1]==='slab'?1:0);
      check(ids.has(name)&&!rest.length&&(!part||(ids.get(name)==='building'&&(['slab','facade','frame'].includes(part)||floor))),`${s.id}: unknown track target ${id}`);
      for(const [k,v] of Object.entries(map)) {
        check(has(stateTypes,k),`${id}: unknown track property ${k}`);
        validateKeys(v,stateTypes[k],`${id}.${k}`);
      }
    }
    for(const c of s.cards??[]) {
      for(const key of ['anchor','to']) if(c[key]) check(anchors.has(c[key])||ids.get(c[key].split('.')[0])==='script',`${s.id}: unknown card anchor ${c[key]}`);
    }
  }
}
function appearance(m,entry) {
  check(!Array.isArray(m.material),'script meshes must use one material per mesh');
  const orig=m.material, cache=entry.materials ??= new Map();
  if(!cache.has(orig)) cache.set(orig,orig.clone());
  const mat=cache.get(orig);
  m.material=mat;
  mat.onBeforeCompile=orig.onBeforeCompile;
  m.userData.appearance={baseOpacity:orig.opacity, transparent:orig.transparent, depthWrite:orig.depthWrite,
    emissive:orig.emissive?.clone(), cast:m.castShadow};
}
const HIGHLIGHT=new T.Color('#f2b64a');
function paint(m,opacity,highlight) {
  const a=m.userData.appearance, mat=m.material;
  mat.opacity=a.baseOpacity*opacity;
  // Closed solid objects stay in the depth-writing opaque pass until they fade.
  // Fading surfaces and individual panes then blend back-to-front without writing depth.
  const blend=a.transparent || opacity<.999;
  if(mat.transparent!==blend) {mat.transparent=blend;mat.needsUpdate=true;}
  mat.depthWrite=!blend && a.depthWrite;
  if(a.emissive) {mat.emissive.copy(a.emissive).lerp(HIGHLIGHT,highlight);mat.emissiveIntensity=1;}
  m.castShadow=a.cast && !blend;
}
const studios={studio_light:['#e9edf1','#fff1df','#e3efff',.79],studio_warm:['#eee8dd','#ffdcab','#dfebff',.88],
  blueprint_dark:['#334959','#e1edff','#8ac4f6',1.04]};
function makeStudio(def) {
  const s=new T.Scene(), {preset='studio_light',ground=-.4,radius=12,center=[0,2,0],grid=false,ibl}=def.studio??{};
  const [bg,key,rimColor,strength]=studios[preset], color=def.studio?.color??bg;
  s.environmentIntensity=ibl??strength;
  s.background=new T.Color(color);
  s.fog=new T.Fog(color,radius*4,radius*8);
  // Avoid a full-screen PBR lighting pass on the studio floor.
  const floor=kit.mesh(s,new T.PlaneGeometry(),new T.ShadowMaterial({color:'#324557',opacity:.23,depthWrite:false,fog:false}),
    [center[0],ground,center[2]],[radius*3,radius*3,1]);
  floor.rotation.x=-Math.PI/2;floor.castShadow=false;floor.renderOrder=-2;
  if(grid) {
    const g=new T.GridHelper(radius*8,Math.ceil(radius*8),'#9aa9ac','#a9b9c1');
    g.position.set(center[0],ground+.005,center[2]);g.material.transparent=true;g.material.opacity=.22;s.add(g);
  }
  s.add(new T.HemisphereLight('#f2f8ff','#b1b5bd',1.36));
  const l=new T.DirectionalLight(key,2.25);
  l.target.position.fromArray(center);
  l.position.copy(l.target.position).add(kit.vec([-1.1,2.3,1.25]).multiplyScalar(radius));
  Object.assign(l.shadow.camera,{left:-radius,right:radius,top:radius,bottom:-radius,near:.2,far:radius*6});
  l.shadow.camera.updateProjectionMatrix();
  l.shadow.normalBias=radius*.0018; l.shadow.bias=-.00025; l.shadow.radius=3.2;
  l.castShadow=true;s.add(l,l.target);
  const rim=new T.DirectionalLight(rimColor,1.08);
  rim.position.set(3,7,-5);s.add(rim);
  return {s,l};
}
export function buildShot(def,aspect,shadowSize=512,plugin) {
  const {s,l}=makeStudio(def);l.shadow.mapSize.set(shadowSize,shadowSize);
  const camera=new T.PerspectiveCamera(34,aspect,.025,260);
  const nodes=new Map(), anchors=new Map(), targets=[];
  for(const n of def.nodes) {
    const root=new T.Group();root.name=n.id;
    const parent=nodes.get(n.parent); (parent?.root??s).add(root);
    const b=n.type==='script' ? plugin.build(root,n,{THREE:T,kit})??{} : kit.build(root,n);
    if(n.type==='arrow') root.traverse(m=>{m.userData.ignoreFit=true;});
    const entry={root,n,update:b.update,parent,length:b.length,state:{},baseRotation:root.quaternion.clone()};
    nodes.set(n.id,entry);targets.push(entry);
    anchors.set(n.id,()=>root.localToWorld(new T.Vector3()));
    for(const [name,fn] of Object.entries(b.anchors??{})) anchors.set(`${n.id}.${name}`,()=>root.localToWorld(fn(entry.state.value,entry.state.progress)));
    const partNodes=new Map([[root,entry]]);
    for(const [part,g] of Object.entries(b.parts??{})) {
      const partEntry={root:g,n:{id:`${n.id}.${part}`},parent:partNodes.get(g.parent)??entry,state:{}};
      targets.push(partEntry);partNodes.set(g,partEntry);
    }
  }
  for(const [name,{node,point}] of Object.entries(def.anchors??{})) anchors.set(name,()=>{
    const p=kit.vec(point);return node?nodes.get(node).root.localToWorld(p):p;
  });
  const byRoot=new Map(targets.map(e=>[e.root,e]));
  const drawables=[];
  s.traverse(m=>{
    if(!m.isMesh) return;
    let p=m;while(p&&!byRoot.has(p)) p=p.parent;
    if(!p) return; // floor and studio elements
    const entry=byRoot.get(p);
    appearance(m,entry);
    drawables.push([m,entry]);
  });
  function set(t) {
    if(!def.camera.fit) {
    camera.position.fromArray(sample(def.camera.position,t));
    const aim=kit.vec(sample(def.camera.target,t));
    if(camera.position.distanceToSquared(aim)<1e-8) throw Error(`${def.id}: camera equals target at ${t}`);
    camera.lookAt(aim);camera.fov=sample(def.camera.fov,t,34);camera.updateProjectionMatrix();camera.updateMatrixWorld();
    }
    for(const e of targets) {
      const {n,root,state,parent}=e, tr=def.tracks?.[n.id]??{};
      for(const [key,base] of Object.entries({position:[0,0,0],rotation:[0,0,0],scale:[1,1,1],opacity:1,value:0,progress:1,highlight:0,visible:true}))
        state[key]=sample(tr[key],t,n[key]??base);
      root.position.fromArray(state.position);
      root.rotation.set(...state.rotation);
      if(n.type==='arrow') root.quaternion.multiply(e.baseRotation);
      root.scale.fromArray(state.scale);
      state.alpha=state.opacity*(parent?.state.alpha??1);
      state.light=Math.max(state.highlight,parent?.state.light??0);
      root.visible=state.visible&&state.alpha>0;
      e.update?.(state.value,state.progress,t);
    }
    for(const [m,e] of drawables) paint(m,e.state.alpha,e.state.light);
    s.updateMatrixWorld(true);
    for(const e of nodes.values()) if(e.n.attach) {
      const p=anchors.get(e.n.attach)();
      e.root.parent.worldToLocal(p);e.root.position.add(p);
      if(e.n.attachAt==='tip') e.root.position.add(new T.Vector3(0,-e.length(e.state.progress,t)*e.root.scale.y,0).applyQuaternion(e.root.quaternion));
      e.root.updateMatrixWorld(true);
    }
    const fit=def.camera.fit;
    if(fit) {
      const box=new T.Box3();
      nodes.get(fit.node).root.traverse(m=>{
        if(!m.isMesh||m.userData.helper||m.userData.ignoreFit) return;
        if(!m.geometry.boundingBox)m.geometry.computeBoundingBox();
        box.union(m.geometry.boundingBox.clone().applyMatrix4(m.matrixWorld));
      });
      fitCamera(camera,box,angle(fit.azimuth,t,28),angle(fit.elevation,t,13),sample(def.camera.fov,t,36),fit.padding);
    }
  }
  const ray=new T.Raycaster(), solids=[];
  function projectAnchors(w,h,t) {
    const selected=new Map();
    for(const c of def.cards??[]) if(t>=(c.t??0)&&t<(c.end??Infinity)) for(const id of [c.anchor,c.to]) if(id) selected.set(id,true);
    solids.length=0;
    if(selected.size) for(const [m] of drawables) if(!m.material.transparent&&!m.userData.helper&&shown(m)) solids.push(m);
    return Object.fromEntries([...anchors].map(([id,fn])=>{
      const p=fn(), xy=project(p,camera,w,h);
      const hit=xy.visible&&selected.has(id)?occluded(p,camera,solids,ray):false;
      return [id,{...xy,occluded:hit}];
    }));
  }
  return {s,camera,anchors,set,nodes,projectAnchors};
}
export function project(point,camera,w,h) {
  const p=point.clone().project(camera);
  return {x:(p.x*.5+.5)*w,y:(.5-p.y*.5)*h,visible:Math.abs(p.x)<=1&&Math.abs(p.y)<=1&&Math.abs(p.z)<=1};
}

function shown(o) {for(let p=o;p;p=p.parent) if(!p.visible)return false;return true;}
const angle=(k,t,d)=>Array.isArray(k)?sample(k,t,d):(k??d);
export function occluded(point,camera,solids,ray=new T.Raycaster()) {
  const delta=point.clone().sub(camera.position),d=delta.length();
  ray.set(camera.position,delta.normalize());ray.near=camera.near;ray.far=Math.max(0,d-Math.max(.016,d*.002));
  return ray.intersectObjects(solids,false).length>0;
}
export function fitCamera(cam,box,az,el,fov,padding=[.075,.23,.10,.24]) {
  if(box.isEmpty())throw new Error('camera.fit target has no visible meshes');
  const a=T.MathUtils.degToRad(az),e=T.MathUtils.degToRad(el);
  const n=new T.Vector3(Math.sin(a)*Math.cos(e),Math.sin(e),Math.cos(a)*Math.cos(e));
  const right=new T.Vector3().crossVectors(new T.Vector3(0,1,0),n).normalize(),up=new T.Vector3().crossVectors(n,right);
  const c=box.getCenter(new T.Vector3());
  const ty=Math.tan(T.MathUtils.degToRad(fov/2)), tx=ty*cam.aspect;
  const [l,t,r,b]=padding, halfX=(1-l-r)*tx,halfY=(1-t-b)*ty, cx=(l-r)*tx,cy=(b-t)*ty;
  let d=.1;
  for(const x of [box.min.x,box.max.x]) for(const y of [box.min.y,box.max.y]) for(const z of [box.min.z,box.max.z]) {
    const v=new T.Vector3(x,y,z).sub(c),vz=v.dot(n);
    d=Math.max(d,vz+Math.abs(v.dot(right)+cx*vz)/halfX,vz+Math.abs(v.dot(up)+cy*vz)/halfY,vz+cam.near*2);
  }
  d*=1.015;
  cam.position.copy(c).addScaledVector(n,d).addScaledVector(right,-cx*d).addScaledVector(up,-cy*d);
  cam.lookAt(cam.position.clone().sub(n));cam.fov=fov;cam.far=Math.max(260,d+box.getSize(new T.Vector3()).length()*2);
  cam.updateProjectionMatrix();cam.updateMatrixWorld();
}
