import * as T from 'three';

export const roles = Object.freeze({ tension: '#168ad5', compression: '#e6513b', uplift: '#ed613b', restraint: '#008974' });
export const vec = a => new T.Vector3(...a);
const Y = new T.Vector3(0,1,0), Z = new T.Vector3(0,0,1);
const cube = new T.BoxGeometry();
const cylinders = new Map();
const cylinder = n => {
  if (!cylinders.has(n)) cylinders.set(n, new T.CylinderGeometry(1,1,1,n));
  return cylinders.get(n);
};
const steel = '#546679', gold = '#e2a735', concrete = '#c1c8cd';
export function material(color, opts={}) {
  return new T.MeshStandardMaterial({color, roughness:.37, metalness:.51, ...opts});
}
export function mesh(parent, geometry, mat, pos=[0,0,0], scale=[1,1,1]) {
  const m = new T.Mesh(geometry,mat);
  m.position.fromArray(pos); m.scale.fromArray(scale);
  m.castShadow = m.receiveShadow = true;
  parent.add(m); return m;
}
export const box = (p, pos, size, mat) => mesh(p,cube,mat,pos,size);

// Small reusable textures, generated once per browser (no external images or random frame state).
let rough, ao;
function texture(kind) {
  if(typeof document==='undefined') return null;
  const canvas=document.createElement('canvas');canvas.width=canvas.height=64;
  const c=canvas.getContext('2d');
  if(kind==='ao') {
    const g=c.createRadialGradient(32,32,3,32,32,32);
    g.addColorStop(0,'rgba(20,34,48,.37)');g.addColorStop(.53,'rgba(20,34,48,.16)');g.addColorStop(1,'rgba(20,34,48,0)');
    c.fillStyle=g;c.fillRect(0,0,64,64);
  } else {
    const im=c.createImageData(64,64);
    let seed=21913;
    for(let i=0;i<im.data.length;i+=4) {
      seed=(Math.imul(seed,1664525)+1013904223)>>>0;
      const v=208+(seed>>>26)%39;
      im.data[i]=im.data[i+1]=im.data[i+2]=v;im.data[i+3]=255;
    }
    c.putImageData(im,0,0);
  }
  return new T.CanvasTexture(canvas);
}
export function concreteMaterial(color) {
  rough??=texture('rough');
  return material(color,{metalness:0,roughness:.91,roughnessMap:rough,bumpMap:rough,bumpScale:.011});
}
const contactPlane=new T.PlaneGeometry();
export function contact(p,pos,size,strength=1) {
  ao??=texture('ao');if(!ao)return;
  const m=mesh(p,contactPlane,new T.MeshBasicMaterial({map:ao,transparent:true,depthWrite:false,opacity:strength}),pos,[...size,1]);
  m.rotation.x=-Math.PI/2;m.castShadow=m.receiveShadow=false;m.userData.helper=true;
  return m;
}
export function chamferBox(p,pos,size,mat,r=.018) {
  const [w,h,d]=size,b=Math.min(r,w*.18,h*.18,d*.18),x=w/2-b,y=h/2-b;
  const g=new T.ExtrudeGeometry(contour([[-x,-y],[x,-y],[x,y],[-x,y]]),
    {depth:d-2*b,bevelEnabled:true,bevelThickness:b,bevelSize:b,bevelSegments:1,steps:1});
  g.translate(0,0,-d/2+b);
  // ExtrudeGeometry UVs are in world units; normalize concrete grain on each face.
  const uv=g.attributes.uv;
  for(let i=0;i<uv.count;i++) uv.setXY(i,uv.getX(i)/Math.max(w,d)+.5,uv.getY(i)/Math.max(h,d)+.5);
  return mesh(p,g,mat,pos);
}
export function glazing(opacity=.34) {
  const mat=material('#b7dbea',{transparent:true,opacity,depthWrite:false,roughness:.19,metalness:.67,side:T.DoubleSide,forceSinglePass:true});
  const shader=p=>{
    p.fragmentShader=p.fragmentShader.replace('#include <opaque_fragment>',
      'diffuseColor.a *= 0.78 + 0.51 * pow(1.0 - abs(dot(normalize(vViewPosition), normal)), 2.0);\n#include <opaque_fragment>');
  };
  mat.onBeforeCompile=shader;return mat;
}

function contour(points, C=T.Shape) {
  const s=new C(); points.forEach(([x,y],i)=> i ? s.lineTo(x,y) : s.moveTo(x,y)); s.closePath(); return s;
}
export function profileGeometry({profile='solid', width=.16, depth=width, wall=Math.min(width,depth)*.16}={}, steps=1) {
  const x=width/2, y=depth/2, w=wall;
  if (!(w>0 && w<Math.min(x,y))) throw Error('profile wall must be positive and less than half the section');
  const k=Math.min(w*.6,x*.16,y*.16);
  const rect=profile==='hss'?[[-x+k,-y],[x-k,-y],[x,-y+k],[x,y-k],[x-k,y],[-x+k,y],[-x,y-k],[-x,-y+k]]:[[-x,-y],[x,-y],[x,y],[-x,y]];
  const shapes={solid:rect,hss:rect,
    i:[[-x,-y],[x,-y],[x,-y+w],[w/2,-y+w],[w/2,y-w],[x,y-w],[x,y],[-x,y],[-x,y-w],[-w/2,y-w],[-w/2,-y+w],[-x,-y+w]],
    channel:[[-x,-y],[x,-y],[x,-y+w],[-x+w,-y+w],[-x+w,y-w],[x,y-w],[x,y],[-x,y]],
    angle:[[-x,-y],[x,-y],[x,-y+w],[-x+w,-y+w],[-x+w,y],[-x,y]]};
  if (!Object.hasOwn(shapes,profile)) throw Error(`unknown section ${profile}`);
  const s=contour(shapes[profile]);
  if (profile==='hss') s.holes.push(contour([[-x+w,-y+w],[-x+w,y-w],[x-w,y-w],[x-w,-y+w]], T.Path));
  return new T.ExtrudeGeometry(s,{depth:1,steps,bevelEnabled:false});
}
const profiles = new Map();
function profile(spec) {
  const key=JSON.stringify([spec.profile,spec.width,spec.depth,spec.wall]);
  if(!profiles.has(key)) profiles.set(key,profileGeometry(spec));
  return profiles.get(key);
}
export function deformShape(kind,u) {
  if(kind==='flexure'||kind==='fixed_bending') return 16*u*u*(1-u)*(1-u);
  if(kind==='cantilever_bending') return u*u*(3-u)/2;
  if(kind==='buckling'||kind==='simple_bending') return Math.sin(Math.PI*u);
  throw Error(`unknown deformation ${kind}`);
}
function place(m,a,b) {
  const d=b.clone().sub(a);
  if(d.lengthSq()<1e-10) throw Error('member endpoints coincide');
  m.position.copy(a);
  const forward=d.clone().normalize(), up=Math.abs(forward.y)>.98?Z:Y;
  const right=new T.Vector3().crossVectors(up,forward).normalize();
  m.quaternion.setFromRotationMatrix(new T.Matrix4().makeBasis(right,new T.Vector3().crossVectors(forward,right),forward));
  m.scale.z=d.length();
}
export function member(parent,a,b,p,mat,def) {
  const m=mesh(parent,def ? profileGeometry(p,24) : profile(p),mat);
  a=vec(a); b=vec(b); place(m,a,b);
  const base = def && m.geometry.attributes.position.array.slice();
  const axis = def && vec(def.axis ?? (def.kind==='buckling' ? [0,0,1] : [0,-1,0])).normalize();
  const axisLocal = axis && axis.clone().applyQuaternion(m.quaternion.clone().invert());
  const span=m.scale.z;
  let lastAmplitude;
  if (def) m.frustumCulled=false;
  return {m, place:(u,v)=>place(m,u,v), point:(u,amp=0)=>a.clone().lerp(b,u).addScaledVector(axis || Z,def ? amp*deformShape(def.kind,u) : 0),
    update(amp) {
      if(!def || amp===lastAmplitude) return;
      lastAmplitude=amp;
      const at=m.geometry.attributes.position, tangent=new T.Vector3(), section=new T.Vector3(), q=new T.Quaternion();
      for(let i=0;i<base.length;i+=3) {
        const u=base[i+2], h=.0001, l=Math.max(0,u-h), r=Math.min(1,u+h);
        const slope=amp*(deformShape(def.kind,r)-deformShape(def.kind,l))/((r-l)*span);
        q.setFromUnitVectors(Z,tangent.copy(Z).addScaledVector(axisLocal,slope).normalize());
        section.set(base[i],base[i+1],0).applyQuaternion(q).addScaledVector(axisLocal,amp*deformShape(def.kind,u));
        at.setXYZ(i/3,section.x,section.y,u+section.z/span);
      }
      at.needsUpdate=true;m.geometry.computeVertexNormals();m.geometry.computeBoundingSphere();m.geometry.computeBoundingBox();
    }};
}
export function truss(parent,n,mat) {
  const {span=7,height=1.65,panels=6,pattern='warren'}=n;
  const chord={profile:'hss',width:.22,...n.chord}, web={profile:'hss',width:.12,...n.web};
  const a=(u,y)=>[(u-.5)*span,y,0];
  const top=member(parent,a(0,height),a(1,height),chord,mat,n.deform);
  const bottom=member(parent,a(0,0),a(1,0),chord,mat);
  const webs=[];
  function link(topU,bottomU) {webs.push([topU,bottomU,member(parent,a(bottomU,0),a(topU,height),web,mat)]);}
  for(let j=0;j<panels;j++) {
    const l=j/panels,r=(j+1)/panels;
    if(pattern==='warren') link((l+r)/2,l),link((l+r)/2,r);
    else {link(l,l); const flip=(j<panels/2)===(pattern==='pratt'); link(flip?l:r,flip?r:l);}
  }
  if(pattern==='warren') link(0,0);
  link(1,1);
  return {update(amp){top.update(amp); for(const [u,v,e] of webs) e.place(bottom.point(v),top.point(u,amp));},
    anchors:{top:(amp)=>top.point(.5,amp),bottom:()=>bottom.point(.5),tip:(amp)=>top.point(1,amp)}};
}
export function building(root,n) {
  const {span=6,depth=5,stories=5,story=2.35,bays=2,bayDepth=2,cantilever=2,transfer=Math.min(2,stories-1)}=n;
  const frame=new T.Group(), slab=new T.Group(), facade=new T.Group(); root.add(frame,slab,facade);
  const parts={frame,slab,facade};
  const mt=material(steel), mc=concreteMaterial(concrete), mm=material('#657582'),
    glass=glazing(n.glassOpacity), trim=material('#c4ced3'), tr=material(n.color ?? gold);
  const unitPane=new T.PlaneGeometry();
  const ext=span+cantilever, e=cantilever/2;
  contact(root,[e,-.397,0],[ext+2.5,depth+2.4]);
  chamferBox(root,[e,-.20,0],[ext+1.6,.4,depth+1.55],mc,.043);
  for(let f=0;f<=stories;f++) {
    const over=f>=transfer, w=over?ext:span, cx=over?e:0, y=f*story+.12;
    const floor=new T.Group(); slab.add(floor); parts[`slab-${f}`]=floor;
    chamferBox(floor,[cx,y,0],[w,.24,depth],mc,.027);
    if(f===stories) break;
    const skin=new T.Group(); facade.add(skin); parts[`facade-${f}`]=skin;
    const posts=new T.Group();frame.add(posts);parts[`posts-${f}`]=posts;
    if(cantilever>0 && f>transfer) for(const z of [-depth*.37,depth*.37])
      chamferBox(posts,[span/2+cantilever-.12,y+story/2-.11,z],[.19,story+.22,.19],mt);
    for(let i=0;i<=bays;i++) for(let j=0;j<=bayDepth;j++) {
      if(i!==0&&i!==bays&&j!==0&&j!==bayDepth) continue;
      const x=(i/bays-.5)*span,z=(j/bayDepth-.5)*depth;
      chamferBox(posts,[x,y+story/2,z],[.22,story,.22],mt,.012);
      if(f===0) contact(floor,[x,y+.122,z],[.55,.55],.72);
    }
    const count=Math.max(2,2*bays+(over?1:0));
    const panel=(x,z,pw,rot)=>{
      const g=new T.Group(); g.position.set(x,y+story/2,z); g.rotation.y=rot; skin.add(g);
      const pane=mesh(g,unitPane,glass,[0,0,0],[pw-.032,story-.24,1]);pane.castShadow=pane.receiveShadow=false;
      box(g,[-pw/2,0,.012],[.032,story-.19,.040],mm);
      box(g,[0,-story/2+.14,.020],[pw,.096,.044],trim);
    };
    for(let i=0;i<count;i++) for(const s of [-1,1]) panel(cx+(i+.5-count/2)*w/count,s*(depth/2+.024),w/count,s>0?0:Math.PI);
    for(let j=0;j<2*bayDepth;j++) for(const s of [-1,1]) panel(cx+s*(w/2+.025),(j+.5-bayDepth)*depth/(2*bayDepth),depth/(2*bayDepth),s*Math.PI/2);
  }
  // Deep transfer trusses span from the backspan to the projecting slab edge.
  if(cantilever>0) for(const z of [-depth*.37,depth*.37]) {
    const p=new T.Group(); p.position.set(span*.17+e,(transfer)*story+.32,z); frame.add(p);
    truss(p,{span:span*.66+cantilever,height:story-.63,panels:5},tr);
  }
  return {parts,anchors:{transfer:()=>vec([span/2,transfer*story+story*.50,depth*.37])}};
}
export function bracing(root,n) {
  const {span=7,depth=3,panels=4}=n, m=material(n.color??'#009c86'), p={profile:'hss',width:n.width??.14};
  const members=[];
  for(let i=0;i<=panels;i++) {
    const x=(i/panels-.5)*span;
    members.push(member(root,[x,0,-depth/2],[x,0,depth/2],p,m).m);
  }
  for(let i=0;i<panels;i++) {
    const z=(i%2?.5:-.5)*depth;
    members.push(member(root,[(i/panels-.5)*span,0,z],[((i+1)/panels-.5)*span,0,-z],p,m).m);
  }
  const lengths=members.map(m=>m.scale.z);
  return {update(_amp,progress){members.forEach((m,i)=>{
    const k=T.MathUtils.smoothstep(progress*members.length-i,0,1);
    m.visible=k>0; m.scale.z=lengths[i]*k;
  });},members};
}
function ringGeometry(outer,inner,height,sides) {
  const points=(r,n)=>Array.from({length:n},(_,i)=>[r*Math.cos(i*2*Math.PI/n),r*Math.sin(i*2*Math.PI/n)]);
  const shape=contour(points(outer,sides));shape.holes.push(contour(points(inner,20).reverse(),T.Path));
  const g=new T.ExtrudeGeometry(shape,{depth:height,bevelEnabled:false});g.rotateX(-Math.PI/2);return g;
}
function thread(radius,pitch,turns) {
  const points=Array.from({length:turns*12+1},(_,i)=>{
    const a=i/12*Math.PI*2;return new T.Vector3(radius*Math.cos(a),i/12*pitch,radius*Math.sin(a));
  });
  return new T.TubeGeometry(new T.CatmullRomCurve3(points),turns*12,pitch*.18,5,false);
}
export function connection(root,n) {
  const {width=1.36,depth=1.14,height=2.15,boltRadius=.045}=n;
  const mc=concreteMaterial('#d0c8b9'), mp=material(n.color??'#526987',{roughness:.32,metalness:.62}),
    mh=material('#c89440',{metalness:.76,roughness:.29}), washerMat=material('#9faeb7',{metalness:.74,roughness:.28});
  const top=.55, bed=.024, plate=.13, seat=top+bed+plate;
  contact(root,[0,.003,0],[width*2,depth*2.1]);
  chamferBox(root,[0,top/2,0],[width*1.52,top,depth*1.62],mc,.034);
  chamferBox(root,[0,top+bed/2,0],[width,bed,depth],material('#aab0a5',{metalness:0}),.003);
  const lift=new T.Group();root.add(lift);
  chamferBox(lift,[0,plate/2,0],[width,plate,depth],mp,.022);
  member(lift,[0,plate,0],[0,height,0],{profile:'hss',width:width*.37,depth:depth*.37},mp);
  for(const s of [-1,1]) {
    const shape=contour([[s*width*.17,plate],[s*width*.32,plate],[s*width*.17,.48]]);
    mesh(lift,new T.ExtrudeGeometry(shape,{depth:.055,bevelEnabled:true,bevelSegments:1,bevelThickness:.006,bevelSize:.006}),mp,[0,0,-.0275]);
  }
  const hardware=new T.Group();root.add(hardware);
  const r=Math.min(boltRadius,width*.065,depth*.065), washer=.024, nut=.072, slack=.20;
  const washerG=ringGeometry(r*1.84,r*1.06,washer,24),nutG=ringGeometry(r*1.63,r*1.05,nut,6), helix=thread(r,.019,17);
  for(const i of [-1,1]) for(const j of [-1,1]) {
    const x=i*width*.37,z=j*depth*.36;
    mesh(root,cylinder(18),mh,[x,top+.178,z],[r*.96,.64,r*.96]);
    mesh(root,helix,mh,[x,seat-.007,z]);
    mesh(hardware,washerG,washerMat,[x,0,z]);
    mesh(hardware,nutG,mh,[x,washer,z]);
    contact(lift,[x,plate+.002,z],[r*5.2,r*5.2],.7);
  }
  const hardwareY=(gap,clamp)=>seat+Math.max(Math.max(0,gap),slack*(1-clamp));
  return {update(gap,clamp){lift.position.y=top+bed+Math.max(0,gap);hardware.position.y=hardwareY(gap,clamp);},
    anchors:{plate:gap=>vec([width/2,seat+Math.max(0,gap),depth/2]),
      bolt:(gap,c)=>vec([width*.37+r*.55,hardwareY(gap,c)+washer+nut*.56,depth*.36+r*1.52]),
      boltAxis:(gap,c)=>vec([width*.37,hardwareY(gap,c)+washer+nut,depth*.36]),
      upliftLeft:gap=>vec([-width*.48,seat+Math.max(0,gap),depth*.47]),
      upliftRight:gap=>vec([width*.48,seat+Math.max(0,gap),depth*.47]),
      gap:gap=>vec([width/2,top+bed+Math.max(0,gap),depth/2]),foundation:()=>vec([width/2,top+bed,depth/2])}};
}
export function arrow(root,n) {
  const m=material(n.color??roles[n.role??'tension'],{metalness:0,roughness:.47});
  const r=n.radius??.072, dir=vec(n.direction??[0,1,0]).normalize();
  root.quaternion.setFromUnitVectors(Y,dir);
  const shaft=mesh(root,cylinder(12),m), tip=mesh(root,new T.ConeGeometry(r*2.5,1,16),m);
  const length=n.length??1.2;
  return {length:(progress,t)=>length*progress*(1+(n.pulse??0)*Math.sin(2*Math.PI*(n.frequency??1.25)*t)), update(_amp,progress,t){
    const l=length*progress*(1+(n.pulse??0)*Math.sin(2*Math.PI*(n.frequency??1.25)*t)), head=Math.min(l*.43,r*5);
    shaft.visible=tip.visible=l>1e-4;
    shaft.position.y=(l-head)/2;shaft.scale.set(r,l-head,r);tip.position.y=l-head/2;tip.scale.y=head;
  }};
}
export function build(root,n) {
  const m=()=>material(n.color??steel);
  switch(n.type) {
    case 'group':return {};
    case 'box': {
      const mat=n.finish==='concrete'?concreteMaterial(n.color??concrete):m();
      if(n.bevel) chamferBox(root,[0,0,0],n.size,mat,n.bevel);else box(root,[0,0,0],n.size,mat);
      return {};
    }
    case 'member': {const b=member(root,n.a,n.b,n,m(),n.deform);return {update:a=>b.update(a),anchors:{mid:a=>b.point(.5,a),start:a=>b.point(0,a),end:a=>b.point(1,a)}};}
    case 'building':return building(root,n);
    case 'truss':return truss(root,n,material(n.color??gold));
    case 'bracing':return bracing(root,n);
    case 'connection':return connection(root,n);
    case 'arrow':return arrow(root,n);
    default:throw Error(`unknown node type ${n.type}`);
  }
}
