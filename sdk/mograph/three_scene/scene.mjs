import * as T from 'three';
import * as kit from './kit.mjs';

export const easing = Object.freeze({
  linear: u => u,
  smooth: u => u*u*(3-2*u),
  smoother: u => u*u*u*(u*(u*6-15)+10),
  step: () => 0,
  out_cubic: u => 1 - Math.pow(1 - u, 3),
  in_out_cubic: u => u < .5 ? 4*u*u*u : 1 - Math.pow(-2*u + 2, 3) / 2,
  out_expo: u => u >= 1 ? 1 : 1 - Math.pow(2, -10*u),
  in_out_expo: u => u <= 0 ? 0 : u >= 1 ? 1 : u < .5 ? Math.pow(2, 20*u - 10)/2 : (2 - Math.pow(2, -20*u + 10))/2,
  out_back: u => { const c1=1.70158, c3=c1+1; return 1 + c3*Math.pow(u-1,3) + c1*Math.pow(u-1,2); },
  in_out_back: u => { const c1=1.70158, c2=c1*1.525; return u<.5 ? (Math.pow(2*u,2)*((c2+1)*2*u-c2))/2 : (Math.pow(2*u-2,2)*((c2+1)*(u*2-2)+c2)+2)/2; },
});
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
const stateTypes={
  position:vector, rotation:vector, scale:v=>vector(v)&&v.every(positive),
  visible:v=>typeof v==='boolean', opacity:v=>num(v,0,1),
  value:v=>num(v,-100,100), progress:v=>num(v,0,1),
  highlight:v=>num(v,0,1), stress:v=>num(v,0,1), focus:v=>num(v,0,1), dim:v=>num(v,0,1),
  pour:v=>num(v,0,1), cure:v=>num(v,0,1), crack:v=>num(v,0,1),
  sway:v=>vector(v,2)&&v.every(x=>num(x,-100,100)), torsion:v=>num(v,-1.57,1.57),
  peel:v=>num(v,0,1), clipOffset:v=>num(v,-200,200)
};
const fields={
  group:[],
  box:['size','finish','bevel'],
  member:['a','b','profile','width','depth','wall','deform','stiffeners'],
  truss:['span','height','panels','pattern','chord','web','deform','deformTarget','gussets'],
  building:['span','depth','stories','story','bays','bayDepth','cantilever','transfer','glassOpacity','spandrel','detail','scaleFigure','trees','cladding','cr','cm','roofOpening'],
  bracing:['span','depth','panels','width'],
  connection:['width','depth','height','boltRadius','rebar'],
  rebar_block:['size','cover','barsX','barsZ','barRadius','stirrups','stirrupRadius','rebarColor','stirrupColor'],
  arrow:['direction','length','radius','pulse','frequency','role','attach','attachAt','style'],
  flow:['points','count','radius','speed','role','style','rail'],
  dimension:['a','b','offset','tickSize','radius'],
  wall:['width','height','thickness','finish','rebar'],
  column:['height','width','depth','shape','finish','rebar','baseplate'],
  slab:['size','finish','bevel'], pool:['size','thickness','waterLevel'],
  stair:['size','steps','landing'], formwork:['size','mode','shoreHeight','finish'],
  bearing:['size','axis'], glass_panel:['size','headGap','headMode'],
  arc_arrow:['axis','radius','angle','startAngle','thickness','role'], diagram:['a','b','axis','height','thickness'],
  site_prop:['kind','pose','height','span','size'],
  script:['params']
};
const v6Props={pour:['box','column','wall','slab','stair'],cure:['box','column','wall','slab','stair'],crack:['glass_panel'],sway:['building'],torsion:['building']};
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
  check([1,2,3,4,5,6,7,8,9].includes(cfg.version),'three_scene.version must be 1–9');
  check(cfg.shadowSize===undefined||[256,512,1024,2048].includes(cfg.shadowSize),'invalid shadowSize');
  check(Array.isArray(cfg.shots)&&cfg.shots.length&&cfg.shots.length<=80,'expected 1–80 shots');
  let previous=-Infinity;
  const shotIds=new Set();
  for(const s of cfg.shots) {
    keysOnly(s,['id','t','camera','studio','nodes','tracks','anchors','cards'],'shot');
    check(typeof s.id==='string'&&s.id&&!shotIds.has(s.id)&&Number.isFinite(s.t)&&s.t>previous,`invalid shot id/start: ${s.id}`);
    shotIds.add(s.id); previous=s.t;
    keysOnly(s.camera,['position','target','fov','fit','ortho','orthoHeight'],`${s.id}.camera`);
    for(const k of ['position','target','fov']) if((!s.camera.fit&&k!=='fov')||s.camera[k]) validateKeys(s.camera[k],k==='fov'?v=>num(v,10,100):vector,`${s.id}.camera.${k}`);
    const cam=s.camera;
    check(cam.ortho===undefined||typeof cam.ortho==='boolean',`${s.id}: ortho must be boolean`);
    check(!cam.ortho||cam.fov===undefined,`${s.id}: orthographic camera uses orthoHeight or fit, not fov`);
    check(cam.orthoHeight===undefined||(cam.ortho&&!cam.fit),`${s.id}: orthoHeight is for manual orthographic cameras`);
    if(cam.orthoHeight!==undefined) validateKeys(cam.orthoHeight,positive,`${s.id}.camera.orthoHeight`);
    if(s.camera.fit) {
      const f=s.camera.fit;
      keysOnly(f,['node','preset','azimuth','elevation','padding','zoom','offset'],`${s.id}.camera.fit`);
      if(f.preset!==undefined) check(Object.hasOwn(shotPresets,f.preset),`${s.id}: unknown camera.fit.preset ${f.preset}`);
      check(!s.camera.position&&!s.camera.target&&typeof f.node==='string',`${s.id}: fit replaces position/target and requires node`);
      if(f.padding!==undefined) check(Array.isArray(f.padding)&&f.padding.length===4&&f.padding.every(x=>num(x,0,.44))&&f.padding[0]+f.padding[2]<.85&&f.padding[1]+f.padding[3]<.85,`${s.id}: invalid [left,top,right,bottom] fit padding`);
      for(const k of ['azimuth','elevation','zoom','offset']) if(f[k]!==undefined) {
        const valid = k==='azimuth' ? Number.isFinite : k==='elevation' ? v=>num(v,-85,85) : k==='zoom' ? v=>num(v,.35,6) : vector;
        if(Array.isArray(f[k]) && (k!=='offset' || Array.isArray(f[k][0]))) validateKeys(f[k],valid,`fit.${k}`);
        else check(valid(f[k]),`invalid fit.${k}`);
      }
    }
    const studio=s.studio??{};
    keysOnly(studio,['color','ground','center','radius','grid','gridStyle','gridOpacity','preset','ibl','exposure'],`${s.id}.studio`);
    for(const [k,v] of Object.entries(studio)) check(({color,exposure:v=>num(v,.5,2),preset:v=>Object.hasOwn(studios,v),ibl:v=>num(v,0,3),ground:Number.isFinite,center:vector,radius:positive,grid:v=>typeof v==='boolean',gridStyle:v=>['lines','checker','drafting'].includes(v),gridOpacity:v=>num(v,.02,1)})[k](v),`${s.id}.studio.${k}: invalid value`);
    check(Array.isArray(s.nodes)&&s.nodes.length<=300,`${s.id}: expected up to 300 nodes`);
    const ids=new Map(), anchors=new Set();
    for(const n of s.nodes) {
      check(n && has(fields,n.type),`${s.id}: unknown node type ${n?.type}`);
      keysOnly(n,['id','type','parent','position','rotation','scale','visible','opacity','value','progress','highlight','stress','focus','focusRole','focusColor','focusPulse','dim','peel','peelDir','clip','clipOffset','color',...Object.keys(v6Props).filter(k=>v6Props[k].includes(n.type)),...fields[n.type]],n.id);
      check(typeof n.id==='string'&&/^[A-Za-z][\w-]*$/.test(n.id)&&!ids.has(n.id),`${s.id}: invalid or duplicate node id ${n.id}`);
      check(n.parent===undefined||ids.has(n.parent),`${n.id}: declare parent first`);
      for(const [k,v] of Object.entries(n)) {
        const fn = has(stateTypes,k) ? stateTypes[k] : has(section,k)&&!(k==='depth'&&n.type==='connection') ? section[k] : ({
          axis:v=>vector(v)&&kit.vec(v).lengthSq()>1e-10, cr:v=>vector(v,2), cm:v=>vector(v,2),
          cladding:v=>['timber','travertine','terracotta','bronze'].includes(v),
          steps:v=>Number.isInteger(v)&&num(v,3,24), landing:positive, mode:v=>['column','beam','slab'].includes(v),
          shoreHeight:v=>num(v,.25,50), waterLevel:v=>num(v,0,1), headGap:v=>num(v,0,2), headMode:v=>['fixed','sliding'].includes(v),
          angle:v=>Number.isFinite(v)&&Math.abs(v)>=.03&&Math.abs(v)<=2*Math.PI, startAngle:Number.isFinite,
          color, focusColor:color, focusRole:v=>has(kit.focusRoles,v), focusPulse:v=>num(v,0,12), rebarColor:color, stirrupColor:color, bevel:positive,
          finish:v=>['steel','concrete','brick','stone','wood','soil','asphalt'].includes(v), thickness:positive, shape:v=>['rect','round'].includes(v), baseplate:v=>typeof v==='boolean', trees:v=>typeof v==='boolean', kind:v=>['worker','tree','crane','excavator','excavation'].includes(v), pose:v=>['standing','inspecting','shovel'].includes(v), glassOpacity:v=>num(v,.05,.85),
          spandrel:v=>typeof v==='boolean', rebar:v=>typeof v==='boolean', gussets:v=>typeof v==='boolean', scaleFigure:v=>typeof v==='boolean', rail:v=>typeof v==='boolean', detail:v=>['standard','architectural'].includes(v), style:v=>['classic','pro','cone','chevron','ribbon'].includes(v), offset:vector, tickSize:positive,
          stiffeners:v=>Number.isInteger(v)&&num(v,1,24),
          deformTarget:v=>['top','bottom'].includes(v),
          peelDir:vector,
          attach:v=>typeof v==='string'&&anchors.has(v)&&ids.get(v.split('.')[0])!=='arrow',
          attachAt:v=>['tail','tip'].includes(v),
          size:v=>vector(v)&&v.every(positive), a:vector, b:vector,
          direction:v=>vector(v)&&kit.vec(v).lengthSq()>0,
          points:v=>Array.isArray(v)&&v.length>=2&&v.every(pt=>vector(pt)),
          count:v=>Number.isInteger(v)&&num(v,1,40), speed:v=>num(v,-10,10),
          cover:positive, barsX:v=>Number.isInteger(v)&&num(v,1,12), barsZ:v=>Number.isInteger(v)&&num(v,1,12),
          barRadius:positive, stirrups:v=>Number.isInteger(v)&&num(v,1,24), stirrupRadius:positive,
          span:positive,height:positive,story:v=>num(v,.7,100),depth:positive,width:positive,boltRadius:positive,
          panels:v=>Number.isInteger(v)&&num(v,1,40),stories:v=>Number.isInteger(v)&&num(v,1,20),
          bays:v=>Number.isInteger(v)&&num(v,1,12),bayDepth:v=>Number.isInteger(v)&&num(v,1,12),
          transfer:v=>Number.isInteger(v)&&num(v,0,(n.stories??5)-1),cantilever:v=>num(v,0,100),
          pattern:v=>['warren','pratt','howe'].includes(v),role:v=>has(kit.roles,v),length:positive,radius:positive,pulse:v=>num(v,0,.85),frequency:positive,
        })[k];
        if(fn) check(fn(v),`${s.id}.${n.id}.${k}: invalid value`);
      }
      if(n.clip) {
        keysOnly(n.clip,['axis','offset'],`${n.id}.clip`);
        check(vector(n.clip.axis)&&kit.vec(n.clip.axis).lengthSq()>0&&num(n.clip.offset,-200,200),`${n.id}: invalid clip plane`);
      }
      if(n.type==='box') check(vector(n.size),`${n.id}: size required`);
      if(n.type==='pool'&&n.thickness!==undefined) {const [w,h,d]=n.size??[5,1,2];check(n.thickness<Math.min(w/2,d/2,h),`${n.id}: pool thickness exceeds shell limits`);}
      if(n.type==='formwork'&&n.finish!==undefined) check(['wood','steel'].includes(n.finish),`${n.id}: formwork finish must be wood or steel`);
      if(n.type==='building'&&n.roofOpening!==undefined) {
        const o=n.roofOpening;
        keysOnly(o,['side','center','width'],`${n.id}.roofOpening`);
        check(['west','east'].includes(o.side)&&Number.isFinite(o.center)&&positive(o.width)
          &&Math.abs(o.center)+o.width/2<=(n.depth??5)/2-.16,`${n.id}: roof opening must fit the side parapet`);
      }
      if(n.type==='stair'&&n.landing!==undefined) check(n.landing<(n.size?.[2]??4)/2,`${n.id}: landings leave no stair run`);
      if(n.type==='bearing'&&n.axis) check(Math.hypot(n.axis[0],n.axis[2])>1e-5,`${n.id}: bearing axis must have a horizontal component`);
      if(n.type==='member'||n.type==='diagram') check(vector(n.a)&&vector(n.b)&&kit.vec(n.a).distanceToSquared(kit.vec(n.b))>1e-10,`${n.id}: distinct a,b required`);
      if(n.type==='flow') check(Array.isArray(n.points)&&n.points.length>=2,`${n.id}: flow requires >=2 points`);
      if(n.type==='dimension') check(vector(n.a)&&vector(n.b)&&kit.vec(n.a).distanceToSquared(kit.vec(n.b))>1e-10,`${n.id}: distinct a,b required`);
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
      const auto={
        member:['mid','start','end'],
        truss:['top','bottom','tip'],
        connection:['plate','bolt','foundation','gap','boltAxis','upliftLeft','upliftRight','rebar'],
        rebar_block:['core','topRebar','stirrup','surface'],
        building:['transfer','cantileverTip','roof','cm','cr'],
        pool:['surface','ends'], stair:['lower','upper','splice'], slab:['top'],
        formwork:['soffit'], bearing:['plate','joint'], glass_panel:['impact','slot'],
        arc_arrow:['start','end'], diagram:['start','peak','end'],
        flow:['start','mid','end'],
        dimension:['start','mid','end'],
        wall:['center','top','face'],
        column:['mid','top','base'],
        site_prop:['head','top','hook','cab','bucket','bed']
      };
      for(const a of auto[n.type]??[]) anchors.add(`${n.id}.${a}`);
    }
    if(s.camera.fit) check(ids.has(s.camera.fit.node),`${s.id}: unknown camera.fit node`);
    for(const [id,a] of Object.entries(s.anchors??{})) {
      keysOnly(a,['node','point'],`${s.id}.anchors.${id}`);
      check(!anchors.has(id)&&vector(a.point)&&(a.node===undefined||ids.has(a.node)),`${s.id}: invalid anchor ${id}`);
      anchors.add(id);
    }
    for(const [id,map] of Object.entries(s.tracks??{})) {
      const [name,part,...rest]=id.split('.');
      const type=ids.get(name);
      const match=part?.match(/^(facade|slab|posts)-(\d+)$/);
      const stories=s.nodes.find(n=>n.id===name)?.stories??5;
      const floor=match && Number(match[2]) < stories+(match[1]==='slab'?1:0);
      const validPart = !part
        || (type==='building' && (['slab','facade','frame','truss','roof','scaleFigure','trees','pins'].includes(part)||floor))
        || ((type==='wall'||type==='column') && ['shell','rebar'].includes(part))
        || (type==='rebar_block' && ['concrete','rebar'].includes(part))
        || (type==='stair' && ['shell','rebar','formwork','support'].includes(part))
        || (type==='bearing' && part==='vectors')
        || (type==='glass_panel' && ['head','cracks'].includes(part))
        || (type==='connection' && ['pad','rebar'].includes(part));
      check(ids.has(name)&&!rest.length&&validPart,`${s.id}: unknown track target ${id}`);
      for(const [k,v] of Object.entries(map)) {
        if(k==='clipAxis') { check(vector(v)&&kit.vec(v).lengthSq()>0,`${id}.clipAxis: invalid vector`); continue; }
        if(k==='peelDir') { check(vector(v),`${id}.peelDir: invalid vector`); continue; }
        if(k==='focusRole') { check(has(kit.focusRoles,v),`${id}.focusRole: invalid role`); continue; }
        if(k==='focusColor') { check(color(v),`${id}.focusColor: invalid color`); continue; }
        if(k==='focusPulse') { check(num(v,0,12),`${id}.focusPulse: invalid Hz`); continue; }
        check(has(stateTypes,k),`${id}: unknown track property ${k}`);
        check(!has(v6Props,k)||(!part&&v6Props[k].includes(type)),`${id}.${k}: unsupported track target`);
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
    color:orig.color?.clone(), emissive:orig.emissive?.clone(), intensity:orig.emissiveIntensity, roughness:orig.roughness, metalness:orig.metalness, cast:m.castShadow};
}
const HIGHLIGHT=new T.Color('#f2b64a');
const FRESH=new T.Color('#a3e635');
const STRESS=new T.Color('#e53935');
const DIM_TONE=new T.Color('#8e959c');
const _FOCUS=new T.Color();
function paint(m,opacity,highlight,stress,clipPlane,cure,focus=0,focusHex=null,dim=0) {
  const a=m.userData.appearance, mat=m.material;
  mat.opacity=a.baseOpacity*opacity;
  const blend=a.transparent || opacity<.999;
  if(mat.transparent!==blend) {mat.transparent=blend;mat.needsUpdate=true;}
  mat.depthWrite=!blend && a.depthWrite;
  if(a.color) {
    mat.color.copy(a.color).lerp(FRESH,(1-cure)*.95).lerp(STRESS,stress*.72);
    if(dim>0) mat.color.lerp(DIM_TONE,dim*.55);
    if(focus>0 && focusHex) mat.color.lerp(_FOCUS.set(focusHex),focus*.48);
  }
  if(m.userData.concretePour) {
    mat.roughness=T.MathUtils.lerp(.38,a.roughness,cure);
    mat.metalness=a.metalness*cure;
  }
  if(a.emissive) {
    mat.emissive.copy(a.emissive).multiplyScalar(a.intensity).lerp(HIGHLIGHT,highlight).lerp(STRESS,stress*.55);
    if(focus>0 && focusHex) mat.emissive.lerp(_FOCUS.set(focusHex),focus*.72);
    mat.emissiveIntensity=1;
  }
  const wantClip = clipPlane ? [clipPlane] : null;
  if((mat.clippingPlanes?.length??0) !== (wantClip?.length??0)) {
    mat.clippingPlanes = wantClip;
    mat.clipShadows = Boolean(wantClip);
    mat.needsUpdate = true;
  } else if(wantClip) {
    mat.clippingPlanes[0] = clipPlane;
  }
  m.castShadow=a.cast && !blend;
}
const studios={
  studio_light:['#e9edf1','#fff1df','#e3efff',.79],
  studio_warm:['#eee8dd','#ffdcab','#dfebff',.88],
  blueprint_dark:['#334959','#e1edff','#8ac4f6',1.04],
  alabaster:['#f3eee5','#fff4e3','#d9eaff',.91],
  arch_editorial:['#f1efe9','#fff3e0','#d8e8fa',.92],
  arch_checker:['#ece8df','#fff2de','#d6e6fa',.90],
  arch_studio:['#e8e3da','#fff3df','#bed8f8',.78],
  dark_engineering:['#18212d','#eef5ff','#6bb4ff',1.15]
};
export const shotPresets = Object.freeze({
  axonometric:       {azimuth:35, elevation:29, padding:[.06,.20,.07,.22], zoom:1},
  hero_establishing: {azimuth:30, elevation:10, fov:28, padding:[.07,.20,.08,.22], zoom:1.0},
  cutaway_reveal:    {azimuth:24, elevation:14, fov:30, padding:[.06,.20,.07,.21], zoom:1.12},
  elevation_clean:   {azimuth:3,  elevation:4,  fov:24, padding:[.05,.21,.05,.22], zoom:1.0},
  macro_detail:      {azimuth:32, elevation:18, fov:28, padding:[.07,.20,.08,.22], zoom:1.18},
  close_up:          {azimuth:28, elevation:14, fov:26, padding:[.05,.18,.06,.20], zoom:1.45},
  top_oblique:       {azimuth:26, elevation:30, fov:30, padding:[.06,.20,.07,.22], zoom:1.05}
});
function makeStudio(def) {
  const s=new T.Scene(), {preset='studio_light',ground=-.4,radius=12,center=[0,2,0],grid=false,gridStyle,gridOpacity,ibl}=def.studio??{};
  const [bg,key,rimColor,strength]=studios[preset], color=def.studio?.color??bg;
  s.environmentIntensity=ibl??strength;
  s.background=new T.Color(color);
  const editorial=preset==='alabaster'||preset==='arch_checker'||preset==='arch_studio';
  if(!editorial) s.fog=new T.Fog(color,radius*4,radius*8);
  const floor=kit.mesh(s,new T.PlaneGeometry(),new T.ShadowMaterial({color:'#324557',opacity:.23,depthWrite:false,fog:false}),
    [center[0],ground,center[2]],[radius*3,radius*3,1]);
  floor.rotation.x=-Math.PI/2;floor.castShadow=false;floor.renderOrder=-2;
  const wantChecker = gridStyle==='checker' || gridStyle==='drafting' || (preset==='arch_checker' && def.studio?.grid!==false && gridStyle!=='lines') || (preset==='arch_studio' && def.studio?.grid===true && gridStyle!=='lines');
  if(wantChecker) {
    const cf=kit.checkerFloor(radius,{drafting:gridStyle==='drafting'||(preset==='arch_studio'&&gridStyle!=='checker'),opacity:gridOpacity??(preset==='arch_studio'?.78:.86)});
    cf.position.set(center[0],ground+.003,center[2]);s.add(cf);
  } else if(grid) {
    const g=new T.GridHelper(radius*8,Math.ceil(radius*8),'#9aa9ac','#a9b9c1');
    g.position.set(center[0],ground+.005,center[2]);g.material.transparent=true;g.material.opacity=gridOpacity??.22;s.add(g);
  }
  s.add(new T.HemisphereLight('#f6f3ee','#d6cfc4',preset==='arch_studio'?.96:(editorial?.88:1.36)));
  const l=new T.DirectionalLight(key,preset==='arch_studio'?2.15:(editorial?1.8:2.25));
  l.target.position.fromArray(center);
  l.position.copy(l.target.position).add(kit.vec([-1.1,2.3,1.25]).multiplyScalar(radius));
  Object.assign(l.shadow.camera,{left:-radius,right:radius,top:radius,bottom:-radius,near:.2,far:radius*6});
  l.shadow.camera.updateProjectionMatrix();
  l.shadow.normalBias=radius*.0018; l.shadow.bias=-.00025; l.shadow.radius=3.2;
  l.castShadow=true;s.add(l,l.target);
  const rim=new T.DirectionalLight(rimColor,preset==='arch_studio'?.82:(editorial?.66:1.08));
  rim.position.set(3,7,-5);s.add(rim);
  if(preset==='arch_studio') {
    const fill=new T.DirectionalLight('#cde0f7',.28);
    fill.position.set(radius*1.2,radius*.7,radius*.9);
    s.add(fill);
  }
  return {s,l};
}
export function buildShot(def,aspect,shadowSize=512,plugin) {
  const {s,l}=makeStudio(def);l.shadow.mapSize.set(shadowSize,shadowSize);
  const camera=def.camera.ortho?new T.OrthographicCamera(-aspect,aspect,1,-1,.025,260):new T.PerspectiveCamera(34,aspect,.025,260);
  camera.aspect=aspect;
  const nodes=new Map(), anchors=new Map(), targets=[];
  for(const n of def.nodes) {
    const root=new T.Group();root.name=n.id;
    const parent=nodes.get(n.parent); (parent?.root??s).add(root);
    const b=n.type==='script' ? plugin.build(root,n,{THREE:T,kit,frameBox:kit.frameBox})??{} : kit.build(root,n);
    if(['arrow','flow','dimension','arc_arrow','diagram'].includes(n.type)) root.traverse(m=>{m.userData.ignoreFit=true;});
    const entry={root,n,update:b.update,afterPaint:b.afterPaint,parent,length:b.length,state:{},baseRotation:root.quaternion.clone(),clipPlane:null};
    nodes.set(n.id,entry);targets.push(entry);
    anchors.set(n.id,()=>root.localToWorld(new T.Vector3()));
    for(const [name,fn] of Object.entries(b.anchors??{})) anchors.set(`${n.id}.${name}`,()=>root.localToWorld(fn(entry.state.value,entry.state.progress)));
    const partNodes=new Map([[root,entry]]);
    for(const [part,g] of Object.entries(b.parts??{})) {
      const partEntry={root:g,n:{id:`${n.id}.${part}`},parent:partNodes.get(g.parent)??entry,state:{},clipPlane:null};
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
    if(!p) return;
    const entry=byRoot.get(p);
    appearance(m,entry);
    drawables.push([m,entry]);
  });
  function set(t) {
    if(!def.camera.fit) {
      camera.position.fromArray(sample(def.camera.position,t));
      const aim=kit.vec(sample(def.camera.target,t));
      if(camera.position.distanceToSquared(aim)<1e-8) throw Error(`${def.id}: camera equals target at ${t}`);
      camera.lookAt(aim);
      if(camera.isOrthographicCamera) setOrtho(camera,sample(def.camera.orthoHeight,t,5)/2);
      else camera.fov=sample(def.camera.fov,t,34);
      camera.updateProjectionMatrix();camera.updateMatrixWorld();
    }
    for(const e of targets) {
      const {n,root,state,parent}=e, tr=def.tracks?.[n.id]??{};
      for(const [key,base] of Object.entries({position:[0,0,0],rotation:[0,0,0],scale:[1,1,1],opacity:1,value:0,progress:1,highlight:0,stress:0,focus:0,dim:0,peel:0,visible:true,pour:1,cure:1,crack:0,sway:[0,0],torsion:0}))
        state[key]=sample(tr[key],t,n[key]??base);
      const peelDir = tr.peelDir ?? n.peelDir ?? [0,0,2.5];
      root.position.set(
        state.position[0] + peelDir[0]*state.peel,
        state.position[1] + peelDir[1]*state.peel,
        state.position[2] + peelDir[2]*state.peel
      );
      root.rotation.set(...state.rotation);
      if(n.type==='arrow') root.quaternion.multiply(e.baseRotation);
      root.scale.fromArray(state.scale);
      const peelAlpha = Math.max(0, 1 - state.peel*1.35);
      state.alpha=state.opacity*peelAlpha*(parent?.state.alpha??1);
      state.light=Math.max(state.highlight,parent?.state.light??0);
      state.stressVal=Math.max(state.stress,parent?.state.stressVal??0);
      const pulseHz = tr.focusPulse ?? n.focusPulse ?? 0;
      const pulseMul = pulseHz > 0 ? (.35 + .65*(.5 + .5*Math.sin(t*pulseHz*Math.PI*2))) : 1;
      const localFocus = state.focus * pulseMul;
      const localFocusHex = tr.focusColor ?? n.focusColor ?? kit.focusRoles[tr.focusRole ?? n.focusRole] ?? null;
      if(localFocus >= (parent?.state.focusVal??0) && localFocus > 0) {
        state.focusVal = localFocus;
        state.focusHex = localFocusHex ?? parent?.state.focusHex ?? kit.focusRoles.accent;
      } else {
        state.focusVal = parent?.state.focusVal ?? 0;
        state.focusHex = parent?.state.focusHex ?? localFocusHex;
      }
      state.dimVal = Math.max(state.dim, parent?.state.dimVal ?? 0);
      // Clipping plane (inherited from parent if not overridden)
      const hasClip = Boolean(n.clip || tr.clipOffset || n.clipOffset!==undefined);
      if(hasClip) {
        const axisArr = tr.clipAxis ?? n.clip?.axis ?? [0,0,-1];
        const off = sample(tr.clipOffset,t,n.clipOffset ?? n.clip?.offset ?? 100);
        if(!e.clipPlane) e.clipPlane = new T.Plane();
        e.clipPlane.normal.fromArray(axisArr).normalize();
        e.clipPlane.constant = off;
        state.clip = e.clipPlane;
      } else {
        state.clip = parent?.state.clip ?? null;
      }
      root.visible=state.visible&&state.alpha>0;
    }
    // Builder pose is applied after resetting all part and node transforms.
    for(const {update,state} of nodes.values()) update?.(state.value,state.progress,t,state);
    for(const [m,e] of drawables) {
      const cure=m.userData.concretePour?T.MathUtils.clamp(nodes.get(e.n.id.split('.')[0]).state.cure,0,1):1;
      paint(m,e.state.alpha,e.state.light,e.state.stressVal,e.state.clip,cure,e.state.focusVal,e.state.focusHex,e.state.dimVal);
    }
    // Script look-dev runs after the deterministic material reset.
    for(const {afterPaint,state} of nodes.values()) afterPaint?.(t,state);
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
        const matrix=m.userData.concretePour ? m.parent.matrixWorld.clone().multiply(new T.Matrix4().compose(
          m.position.clone().setY(m.userData.fitY),m.quaternion,m.scale.clone().setY(m.userData.fitScaleY))) : m.matrixWorld;
        box.union(m.geometry.boundingBox.clone().applyMatrix4(matrix));
      });
      const pre = fit.preset ? shotPresets[fit.preset] : null;
      const zoom = angle(fit.zoom,t,pre?.zoom ?? 1);
      const offset = fit.offset ? (Array.isArray(fit.offset[0]) ? sample(fit.offset,t,[0,0,0]) : fit.offset) : [0,0,0];
      fitCamera(camera,box,angle(fit.azimuth,t,pre?.azimuth ?? 28),angle(fit.elevation,t,pre?.elevation ?? 13),sample(def.camera.fov,t,pre?.fov ?? 36),fit.padding ?? pre?.padding,zoom,offset);
    }
  }
  const ray=new T.Raycaster(), solids=[];
  function projectAnchors(w,h,t) {
    const selected=new Map();
    for(const c of def.cards??[]) if(t>=(c.t??0)&&t<(c.end??Infinity)) for(const id of [c.anchor,c.to]) if(id) selected.set(id,true);
    solids.length=0;
    if(selected.size) for(const [m] of drawables) if(!m.material.transparent&&!m.userData.nonOccluding&&!m.userData.helper&&shown(m)) solids.push(m);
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
  if(camera.isOrthographicCamera) {
    const p=point.clone().project(camera);
    ray.setFromCamera(new T.Vector2(p.x,p.y),camera);
    ray.near=camera.near;
    ray.far=Math.max(0,point.clone().sub(ray.ray.origin).dot(ray.ray.direction)-.016);
  } else {
    const delta=point.clone().sub(camera.position),d=delta.length();
    ray.set(camera.position,delta.normalize());ray.near=camera.near;ray.far=Math.max(0,d-Math.max(.016,d*.002));
  }
  return ray.intersectObjects(solids,false).some(hit=>{
    const planes=hit.object.material?.clippingPlanes;
    return !planes?.length || planes.every(pl=>pl.distanceToPoint(hit.point)>=0);
  });
}
function setOrtho(cam,halfY) {
  cam.top=halfY;cam.bottom=-halfY;cam.right=halfY*cam.aspect;cam.left=-cam.right;
}
export function fitCamera(cam,box,az,el,fov,padding=[.075,.23,.10,.24],zoom=1,offset=[0,0,0]) {
  if(box.isEmpty())throw new Error('camera.fit target has no visible meshes');
  const a=T.MathUtils.degToRad(az),e=T.MathUtils.degToRad(el);
  const n=new T.Vector3(Math.sin(a)*Math.cos(e),Math.sin(e),Math.cos(a)*Math.cos(e));
  const right=new T.Vector3().crossVectors(new T.Vector3(0,1,0),n).normalize(),up=new T.Vector3().crossVectors(n,right);
  const c=box.getCenter(new T.Vector3()).add(new T.Vector3(...offset));
  if(cam.isOrthographicCamera) {
    const [l,t,r,b]=padding, size=box.getSize(new T.Vector3()).multiplyScalar(.5);
    const halfAlong=v=>Math.abs(v.x)*size.x+Math.abs(v.y)*size.y+Math.abs(v.z)*size.z;
    const halfY=Math.max(.001,halfAlong(up)/(1-t-b),halfAlong(right)/(cam.aspect*(1-l-r)))*1.015/Math.max(.35,zoom);
    const d=halfAlong(n)+size.length()+2;
    setOrtho(cam,halfY);
    cam.position.copy(c).addScaledVector(n,d).addScaledVector(right,-(l-r)*halfY*cam.aspect).addScaledVector(up,-(b-t)*halfY);
    cam.lookAt(cam.position.clone().sub(n));cam.far=Math.max(260,d+size.length()*3);
    cam.updateProjectionMatrix();cam.updateMatrixWorld();return;
  }
  const ty=Math.tan(T.MathUtils.degToRad(fov/2)), tx=ty*cam.aspect;
  const [l,t,r,b]=padding, halfX=(1-l-r)*tx,halfY=(1-t-b)*ty, cx=(l-r)*tx,cy=(b-t)*ty;
  let d=.1;
  for(const x of [box.min.x,box.max.x]) for(const y of [box.min.y,box.max.y]) for(const z of [box.min.z,box.max.z]) {
    const v=new T.Vector3(x,y,z).sub(c),vz=v.dot(n);
    d=Math.max(d,vz+Math.abs(v.dot(right)+cx*vz)/halfX,vz+Math.abs(v.dot(up)+cy*vz)/halfY,vz+cam.near*2);
  }
  d=(d*1.015)/Math.max(.35,zoom);
  cam.position.copy(c).addScaledVector(n,d).addScaledVector(right,-cx*d).addScaledVector(up,-cy*d);
  cam.lookAt(cam.position.clone().sub(n));cam.fov=fov;cam.far=Math.max(260,d+box.getSize(new T.Vector3()).length()*2);
  cam.updateProjectionMatrix();cam.updateMatrixWorld();
}
