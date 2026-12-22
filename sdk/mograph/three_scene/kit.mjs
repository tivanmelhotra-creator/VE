import * as T from 'three';

export const roles = Object.freeze({ tension: '#168ad5', compression: '#e6513b', uplift: '#ed613b', restraint: '#008974', load: '#f59e0b' });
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

// A plate in model units. The displacement is evaluated against rest geometry,
// so random frame access and parallel chunks never accumulate deformation.
export function deflectingPlate(parent, position, size, mat, segments=10) {
  const geometry=new T.BoxGeometry(...size,segments,1,segments);
  const attribute=geometry.getAttribute('position');
  const restPositions=attribute.array.slice();
  attribute.setUsage(T.DynamicDrawUsage);
  const plate=mesh(parent,geometry,mat,position);
  return {plate, update(displacement) {
    for(let i=0;i<attribute.count;i++) {
      const j=i*3;
      attribute.setY(i,restPositions[j+1]+displacement(restPositions[j]+position[0],restPositions[j+2]+position[2]));
    }
    attribute.needsUpdate=true;
    geometry.computeVertexNormals();
    geometry.computeBoundingBox();
    geometry.computeBoundingSphere();
  }};
}

// Keep builder rig transforms inside independently trackable parts.
function rest(object) {
  Object.assign(object.userData,{restPos:object.position.clone(),restRot:object.rotation.clone()});
  return object;
}
function group(parent,name) {
  const g=new T.Group();g.name=name;parent.add(g);return rest(g);
}

// Bake only when a building actually moves. Vertices on each bearing plane use
// exactly the same pose as its slab, including for an eccentric pivot.
function storeyBender(rig,low,high) {
  let meshes;
  const p=new T.Vector3(), a=new T.Vector3(), b=new T.Vector3();
  return (lower,upper,theta0,theta1,unposed)=>{
    if(unposed) {
      if(meshes) for(const [m,,,,original] of meshes) m.geometry=original;
      return;
    }
    if(!meshes) {
      rig.updateMatrixWorld(true);
      const inv=rig.matrixWorld.clone().invert();meshes=[];
      rig.traverse(m=>{
        if(!m.isMesh) return;
        const toRig=new T.Matrix4().multiplyMatrices(inv,m.matrixWorld), fromRig=toRig.clone().invert();
        const original=m.geometry; m.geometry=original.clone();
        const pos=m.geometry.attributes.position;
        pos.setUsage(T.DynamicDrawUsage);
        meshes.push([m,pos.array.slice(),toRig,fromRig,original,m.geometry]);
      });
    }
    for(const [m,base,toRig,fromRig,,deformed] of meshes) {
      m.geometry=deformed;
      const pos=m.geometry.attributes.position;
      for(let i=0;i<pos.count;i++) {
        p.fromArray(base,i*3).applyMatrix4(toRig);
        const u=T.MathUtils.clamp((p.y-low)/(high-low),0,1);
        a.copy(p).applyAxisAngle(Y,theta0).add(lower);
        b.copy(p).applyAxisAngle(Y,theta1).add(upper);
        a.lerp(b,u).applyMatrix4(fromRig);
        pos.setXYZ(i,a.x,a.y,a.z);
      }
      pos.needsUpdate=true;m.geometry.computeVertexNormals();m.geometry.computeBoundingBox();m.geometry.boundingSphere=null;
    }
  };
}

// Procedural architectural PBR textures, generated once per browser (deterministic, zero external files).
const texCache = new Map();
function makeTex(kind, size=128) {
  if(typeof document==='undefined') return null;
  const key=`${kind}_${size}`;
  if(texCache.has(key)) return texCache.get(key);
  const canvas=document.createElement('canvas');canvas.width=canvas.height=size;
  const c=canvas.getContext('2d');
  let seed=21913 + kind.length*7919;
  const rand=()=>{ seed=(Math.imul(seed,1664525)+1013904223)>>>0; return (seed>>>8)/16777216; };
  if(kind==='ao') {
    const g=c.createRadialGradient(size/2,size/2,size*.05,size/2,size/2,size/2);
    g.addColorStop(0,'rgba(18,30,44,.40)');g.addColorStop(.54,'rgba(18,30,44,.17)');g.addColorStop(1,'rgba(18,30,44,0)');
    c.fillStyle=g;c.fillRect(0,0,size,size);
  } else if(kind==='rough') {
    const im=c.createImageData(size,size);
    for(let i=0;i<im.data.length;i+=4) {
      const v=206+Math.floor(rand()*42);
      im.data[i]=im.data[i+1]=im.data[i+2]=v;im.data[i+3]=255;
    }
    c.putImageData(im,0,0);
    // Subtle architectural concrete formwork seam lines
    c.strokeStyle='rgba(155,155,155,0.28)';c.lineWidth=1;
    c.beginPath();c.moveTo(0,size*.5);c.lineTo(size,size*.5);c.moveTo(size*.5,0);c.lineTo(size*.5,size);c.stroke();
  } else if(kind==='brick' || kind==='brick_bump') {
    const bump=kind==='brick_bump';
    c.fillStyle=bump?'#303030':'#c8c2b8'; c.fillRect(0,0,size,size); // mortar
    const rows=8, cols=4, rh=size/rows, cw=size/cols, m=Math.max(1.5,size*.018);
    for(let r=0;r<rows;r++) {
      const off=(r%2)*(cw*.5);
      for(let k=-1;k<=cols;k++) {
        const x=k*cw+off+m*.5, y=r*rh+m*.5, w=cw-m, h=rh-m;
        if(bump) {
          const v=200+Math.floor(rand()*45);
          c.fillStyle=`rgb(${v},${v},${v})`;
        } else {
          const R=164+Math.floor((rand()-.5)*28), G=86+Math.floor((rand()-.5)*18), B=62+Math.floor((rand()-.5)*14);
          c.fillStyle=`rgb(${R},${G},${B})`;
        }
        c.fillRect(x,y,w,h);
      }
    }
  } else if(kind==='stone' || kind==='stone_bump') {
    const bump=kind==='stone_bump';
    c.fillStyle=bump?'#383838':'#9c978d'; c.fillRect(0,0,size,size);
    const rows=5, rh=size/rows, m=2;
    for(let r=0;r<rows;r++) {
      let x=0;
      while(x<size) {
        const w=Math.min(size-x, size*(.24+rand()*.24));
        if(bump) { const v=195+Math.floor(rand()*50); c.fillStyle=`rgb(${v},${v},${v})`; }
        else { const base=162+Math.floor((rand()-.5)*28); c.fillStyle=`rgb(${base+4},${base},${base-6})`; }
        c.fillRect(x+m*.5,r*rh+m*.5,Math.max(2,w-m),rh-m);
        x+=w;
      }
    }
  } else if(kind==='wood') {
    c.fillStyle='#a8794d'; c.fillRect(0,0,size,size);
    for(let y=0;y<size;y+=2) {
      const d=Math.floor((rand()-.5)*22);
      c.fillStyle=`rgb(${164+d},${116+Math.floor(d*.8)},${72+Math.floor(d*.6)})`;
      c.fillRect(0,y,size,2);
    }
    c.strokeStyle='rgba(70,42,20,0.22)';c.lineWidth=1;
    for(let k=1;k<4;k++){c.beginPath();c.moveTo(0,k*size/4);c.lineTo(size,k*size/4);c.stroke();}
  } else if(kind==='soil') {
    const im=c.createImageData(size,size);
    for(let i=0;i<im.data.length;i+=4) {
      const n=rand();
      im.data[i]=108+Math.floor(n*38); im.data[i+1]=86+Math.floor(n*32); im.data[i+2]=64+Math.floor(n*24); im.data[i+3]=255;
    }
    c.putImageData(im,0,0);
  } else if(kind==='asphalt') {
    const im=c.createImageData(size,size);
    for(let i=0;i<im.data.length;i+=4) {
      const v=58+Math.floor(rand()*24);
      im.data[i]=v; im.data[i+1]=v+2; im.data[i+2]=v+5; im.data[i+3]=255;
    }
    c.putImageData(im,0,0);
  }
  const t=new T.CanvasTexture(canvas);
  t.wrapS=t.wrapT=T.RepeatWrapping;
  if(['brick','stone','wood','soil','asphalt'].includes(kind)) t.colorSpace=T.SRGBColorSpace;
  texCache.set(key,t);
  return t;
}
function repeatTex(t,rx=2,ry=2) {
  if(!t) return null;
  const c=t.clone(); c.needsUpdate=true; c.repeat.set(rx,ry); return c;
}
export function concreteMaterial(color) {
  const rough=makeTex('rough',128);
  return material(color,{metalness:0,roughness:.90,roughnessMap:rough,bumpMap:rough,bumpScale:.012});
}
export function surfaceMaterial(finish, color, rx=2, ry=2) {
  if(finish==='concrete') return concreteMaterial(color??'#d2cdc3');
  if(finish==='brick') {
    const map=repeatTex(makeTex('brick',128),rx,ry), bump=repeatTex(makeTex('brick_bump',128),rx,ry);
    return material(color??'#ffffff',{map,bumpMap:bump,bumpScale:.024,roughness:.88,metalness:0});
  }
  if(finish==='stone') {
    const map=repeatTex(makeTex('stone',128),rx,ry), bump=repeatTex(makeTex('stone_bump',128),rx,ry);
    return material(color??'#ffffff',{map,bumpMap:bump,bumpScale:.026,roughness:.86,metalness:.04});
  }
  if(finish==='wood') {
    const map=repeatTex(makeTex('wood',128),rx,ry);
    return material(color??'#ffffff',{map,bumpMap:map,bumpScale:.012,roughness:.68,metalness:.04});
  }
  if(finish==='soil') {
    const map=repeatTex(makeTex('soil',128),rx,ry);
    return material(color??'#ffffff',{map,bumpMap:map,bumpScale:.030,roughness:.96,metalness:0});
  }
  if(finish==='asphalt') {
    const map=repeatTex(makeTex('asphalt',128),rx,ry);
    return material(color??'#ffffff',{map,bumpMap:map,bumpScale:.015,roughness:.92,metalness:.02});
  }
  return material(color??steel,{roughness:.34,metalness:.62});
}
const contactPlane=new T.PlaneGeometry();
export function contact(p,pos,size,strength=1) {
  const ao=makeTex('ao',64);if(!ao)return;
  const m=mesh(p,contactPlane,new T.MeshBasicMaterial({map:ao,transparent:true,depthWrite:false,opacity:strength}),pos,[...size,1]);
  m.rotation.x=-Math.PI/2;m.castShadow=m.receiveShadow=false;m.userData.helper=true;
  return m;
}
export function chamferBox(p,pos,size,mat,r=.018) {
  const [w,h,d]=size,b=Math.min(r,w*.18,h*.18,d*.18),x=w/2-b,y=h/2-b;
  const g=new T.ExtrudeGeometry(contour([[-x,-y],[x,-y],[x,y],[-x,y]]),
    {depth:d-2*b,bevelEnabled:true,bevelThickness:b,bevelSize:b,bevelSegments:1,steps:1});
  g.translate(0,0,-d/2+b);
  const uv=g.attributes.uv;
  for(let i=0;i<uv.count;i++) uv.setXY(i,uv.getX(i)/Math.max(w,d)+.5,uv.getY(i)/Math.max(h,d)+.5);
  return mesh(p,g,mat,pos);
}
export function glazing(opacity=.34) {
  const mat=material('#b7dbea',{transparent:true,opacity,depthWrite:false,roughness:.19,metalness:.67,side:T.DoubleSide,forceSinglePass:true});
  const shader=p=>{
    p.fragmentShader=p.fragmentShader.replace('#include <opaque_fragment>',
      `vec3 skyRay = inverseTransformDirection(reflect(-normalize(vViewPosition), normal), viewMatrix);
       float skyline = smoothstep(-0.13, 0.42, skyRay.y);
       float fresnel = pow(1.0 - abs(dot(normalize(vViewPosition), normal)), 2.0);
       outgoingLight += mix(vec3(0.012,0.039,0.047),vec3(0.082,0.145,0.207),skyline) * (0.65 + 0.35 * fresnel);
       diffuseColor.a *= 0.78 + 0.51 * fresnel;
       #include <opaque_fragment>`);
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
  const m=mesh(parent,def ? profileGeometry(p,28) : profile(p),mat);
  a=vec(a); b=vec(b); place(m,a,b);
  const base = def && m.geometry.attributes.position.array.slice();
  const axis = def && vec(def.axis ?? (def.kind==='buckling' ? [0,0,1] : [0,-1,0])).normalize();
  const axisLocal = axis && axis.clone().applyQuaternion(m.quaternion.clone().invert());
  const span=m.scale.z;
  const stiffs=[];
  if(p.stiffeners && p.profile==='i') {
    const cnt=p.stiffeners, sw=p.width??.16, sd=p.depth??sw, swall=p.wall??Math.min(sw,sd)*.16;
    const plateW=sw*.96, plateH=Math.max(.02,sd-swall*2), plateT=Math.max(.015,swall*.65);
    for(let i=0;i<=cnt;i++) {
      const u=i/cnt;
      const st=box(parent,[0,0,0],[plateW,plateH,plateT],mat);
      st.quaternion.copy(m.quaternion);
      stiffs.push([u,st]);
    }
  }
  const updateStiffs=(amp)=>{
    for(const [u,st] of stiffs) {
      const pt=a.clone().lerp(b,u).addScaledVector(axis||Z,def?amp*deformShape(def.kind,u):0);
      st.position.copy(pt);
    }
  };
  updateStiffs(0);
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
      updateStiffs(amp);
    }};
}
export function truss(parent,n,mat) {
  const {span=7,height=1.65,panels=6,pattern='warren',deformTarget='top',gussets=false}=n;
  const chord={profile:'hss',width:.22,...n.chord}, web={profile:'hss',width:.12,...n.web};
  const a=(u,y)=>[(u-.5)*span,y,0];
  const top=member(parent,a(0,height),a(1,height),chord,mat,deformTarget==='top'?n.deform:undefined);
  const bottom=member(parent,a(0,0),a(1,0),chord,mat,deformTarget==='bottom'?n.deform:undefined);
  const webs=[];
  function link(topU,bottomU) {webs.push([topU,bottomU,member(parent,a(bottomU,0),a(topU,height),web,mat)]);}
  for(let j=0;j<panels;j++) {
    const l=j/panels,r=(j+1)/panels;
    if(pattern==='warren') link((l+r)/2,l),link((l+r)/2,r);
    else {link(l,l); const flip=(j<panels/2)===(pattern==='pratt'); link(flip?l:r,flip?r:l);}
  }
  if(pattern==='warren') link(0,0);
  link(1,1);
  if(gussets) {
    const gMat=material('#2f3d4c',{metalness:.68,roughness:.32});
    const gw=Math.min(span/panels*.34,height*.28), gh=gw*.72, gt=(chord.width??.22)*1.12;
    for(let j=0;j<=panels;j++) {
      const u=j/panels;
      chamferBox(parent,[a(u,0)[0],gh*.32,0],[gw,gh,gt],gMat,.008);
      chamferBox(parent,[a(u,height)[0],height-gh*.32,0],[gw,gh,gt],gMat,.008);
    }
  }
  return {
    update(amp){
      if(deformTarget==='bottom') {
        bottom.update(amp);
        for(const [u,v,e] of webs) e.place(bottom.point(v,amp),top.point(u));
      } else {
        top.update(amp);
        for(const [u,v,e] of webs) e.place(bottom.point(v),top.point(u,amp));
      }
    },
    anchors:{
      top:(amp)=>top.point(.5,deformTarget==='top'?amp:0),
      bottom:(amp)=>bottom.point(.5,deformTarget==='bottom'?amp:0),
      tip:(amp)=>top.point(1,deformTarget==='top'?amp:0)
    }
  };
}
export function building(root,n) {
  const {span=6,depth=5,stories=5,story=2.35,bays=2,bayDepth=2,cantilever=2,transfer=Math.min(2,stories-1),spandrel=false,detail='standard',scaleFigure=false}=n;
  const premium=Boolean(n.cladding), arch=detail==='architectural'||premium;
  const motion=[], bends=[], pivot=vec([n.cr?.[0]??0,0,n.cr?.[1]??0]);
  const mass=vec([n.cm?.[0]??0,0,n.cm?.[1]??0]);
  const offset=(u,state)=>vec([state.sway[0],0,state.sway[1]]).multiplyScalar(u*u);
  const pose=(point,u,state)=>point.sub(pivot).applyAxisAngle(Y,state.torsion*u).add(pivot).add(offset(u,state));
  const frame=new T.Group(), slab=new T.Group(), facade=new T.Group(); root.add(frame,slab,facade);
  const parts={frame,slab,facade};
  const rigPart=(parent,name,u,bend=false)=>{
    const target=parts[name]=group(parent,name);
    const rig=group(target,`${name}-rig`);
    if(bend) bends.push([u,storeyBender(rig,u*story+.24,(u+1)*story)]);
    else motion.push([rig,u]);
    return rig;
  };
  let groundLobby, canopyMat, stoneMat, timberUnderside;
  const mt=material(arch?'#364556':steel,{roughness:arch?.34:.37,metalness:arch?.62:.51}),
    mc=concreteMaterial(arch?'#d6d1c7':concrete),
    mm=material(premium?'#625044':arch?'#2b3642':'#5a6b78',{roughness:.30,metalness:.68}),
    glass=glazing(n.glassOpacity ?? (arch?.30:.34)),
    trim=material(arch?'#e4e1d9':'#d7dfe3',{metalness:.06,roughness:.58}),
    accentMetal=material('#48596a',{metalness:.72,roughness:.28}),
    tr=material(n.color ?? (arch?'#d4942a':gold),{roughness:.32,metalness:.58});
  const unitPane=new T.PlaneGeometry();
  const cladding=premium?({
    timber:()=>surfaceMaterial('wood','#edd2ae'), travertine:()=>surfaceMaterial('stone','#fef2dc',1.3,2),
    terracotta:()=>surfaceMaterial('brick','#ffd6b0',1.4,2), bronze:()=>material('#766052',{metalness:.78,roughness:.26})
  })[n.cladding]():null;
  const soffit=material('#f5dec1',{metalness:0,roughness:.73,emissive:'#f6cb91',emissiveIntensity:.18});
  const glow=material('#fff2d4',{metalness:0,roughness:.58,emissive:'#ffce89',emissiveIntensity:.64});
  const partition=material('#a9a296',{metalness:.07,roughness:.71});
  const fabric=material('#78918b',{metalness:0,roughness:.85});
  const spandrelGlass=material('#58777f',{metalness:.76,roughness:.25});
  const coping=material('#434c48',{metalness:.26,roughness:.46});
  const ext=span+cantilever, e=cantilever/2;
  contact(root,[e,-.397,0],[ext+3.2,depth+3.0]);
  // Architectural plinth + stepped sidewalk curb
  chamferBox(root,[e,-.20,0],[ext+1.6,.4,depth+1.55],mc,.043);
  if(arch) {
    const curbMat=concreteMaterial('#c6c1b7');
    const roadMat=surfaceMaterial('asphalt','#ffffff',3,2);
    chamferBox(root,[e,-.34,0],[ext+2.8,.12,depth+2.7],curbMat,.025);
    // Subtle urban street apron in front of sidewalk
    box(root,[e,-.385,depth/2+1.85],[ext+4.6,.04,1.35],roadMat);
    const paint=material('#eee9d7',{roughness:.88,metalness:0});
    for(let i=0;i<4;i++) box(root,[e+ext*((i+.5)/4-.5),-.363,depth/2+1.94],[ext*.10,.003,.041],paint);
    groundLobby=material('#ffe7bd',{emissive:'#f6c982',emissiveIntensity:.29,roughness:.6,metalness:0});
    canopyMat=material('#2c3845',{metalness:.74,roughness:.26});
    stoneMat=surfaceMaterial('stone','#eceae4',1.5,1.5);
    timberUnderside=surfaceMaterial('wood','#d9b892',2,1);
  }
  for(let f=0;f<=stories;f++) {
    const over=f>=transfer, w=over?ext:span, cx=over?e:0, y=f*story+.12;
    const floor=rigPart(slab,`slab-${f}`,f/stories);
    chamferBox(floor,[cx,y,0],[w,.24,depth],mc,.027);
    if(arch) {
      if(cantilever>0 && f===transfer)
        box(floor,[span/2+cantilever/2,y-.136,0],[cantilever-.08,.035,depth-.16],timberUnderside);
      // Crisp dark-steel floor-edge fascia reveal band
      box(floor,[cx,y+.02,depth/2+.008],[w+.02,.07,.025],mm);
      box(floor,[cx,y+.02,-depth/2-.008],[w+.02,.07,.025],mm);
      for(const side of [-1,1]) box(floor,[cx+side*(w/2+.008),y+.02,0],[.025,.07,depth-.009],mm);
      // Recessed warm-lit interior ceiling/room backdrop on residential/office stories (not transfer truss story)
      if(!premium && f>0 && f<stories && f!==transfer) {
        const roomMat=material('#efe6d5',{emissive:'#e8c996',emissiveIntensity:(f%2?.28:.14),roughness:.85,metalness:0});
        const coreBox=box(floor,[cx,y+story*.52,0],[w-.85,story*.68,depth-.85],roomMat);
        coreBox.castShadow=false;
      }
      if(premium&&f<stories) {
        const a=y+.12, ceiling=y+story-.17;
        box(floor,[cx,ceiling,0],[w*.89,.09,depth*.85],soffit);
        box(floor,[cx,ceiling-.052,depth*.26],[w*.65,.021,.11],glow).castShadow=false;
        box(floor,[cx,a+story*.47,-depth*.04],[w*.29,story*.90,depth*.25],partition);
        for(const sign of [-1,1]) {
          const x=cx+sign*w*.27, z=depth*.31;
          box(floor,[x,a+story*.46,sign*depth*.24],[w*.045,story*.92,depth*.056],partition);
          box(floor,[x,a+.15,z],[w*.16,.25,depth*.095],fabric);
          box(floor,[x,a+.33,z-depth*.035],[w*.16,.19,depth*.031],fabric);
          box(floor,[x+sign*w*.09,a+.21,z+depth*.052],[w*.071,.04,depth*.057],cladding);
          box(floor,[x+sign*w*.09,a+.11,z+depth*.052],[w*.028,.20,depth*.029],coping);
        }
        if(f>0&&f%2===1) {
          const width=w*.38,z=depth/2+.24,x=cx-w*.15;
          box(floor,[x,a-.045,z],[width,.10,.53],mc);
          mesh(floor,unitPane,glass,[x,a+.24,z+.255],[width,.46,1]).castShadow=false;
          box(floor,[x,a+.47,z+.26],[width,.026,.037],mm);
        }
      }
      // Subtle recessed balcony glass railing & planter accent on upper cantilevered bay
      if(f>transfer && f<stories && cantilever>0) {
        const railG=new T.Group(); floor.add(railG);
        box(railG,[span/2+cantilever*.5,y+.56,depth/2+.08],[cantilever-.22,.035,.04],accentMetal);
        const balGlass=mesh(railG,unitPane,glass,[span/2+cantilever*.5,y+.32,depth/2+.07],[cantilever-.24,.46,1]);
        balGlass.castShadow=balGlass.receiveShadow=false;
      }
    }
    if(f===stories) {
      if(arch) {
        // Roof parapet walls + metallic coping cap + rooftop core & MEP units
        const ph=.68, pt=.16, topY=y+.12;
        const roofG=rigPart(facade,'roof',1);
        for(const s of [-1,1]) {
          chamferBox(roofG,[cx,topY+ph/2,s*(depth/2-pt/2)],[w,ph,pt],trim,.015);
          box(roofG,[cx,topY+ph+.02,s*(depth/2-pt/2)],[w+.04,.045,pt+.04],accentMetal);
          const opening=n.roofOpening, edge=depth/2-pt;
          const sections=opening?.side===(s>0?'east':'west')
            ? [[-edge,opening.center-opening.width/2],[opening.center+opening.width/2,edge]]
            : [[-edge,edge]];
          for(const [a,b] of sections) if(b-a>.02) {
            const x=cx+s*(w/2-pt/2), z=(a+b)/2;
            chamferBox(roofG,[x,topY+ph/2,z],[pt,ph,b-a],trim,.015);
            box(roofG,[x,topY+ph+.02,z],[pt+.04,.045,b-a],accentMetal);
          }
        }
        // Elevator/stair penthouse core
        const cw=Math.min(span*.36,2.4), cd=Math.min(depth*.38,2.0), ch=story*.62;
        chamferBox(roofG,[-span*.18,topY+ch/2,0],[cw,ch,cd],mc,.025);
        box(roofG,[-span*.18,topY+ch+.02,0],[cw+.08,.05,cd+.08],accentMetal);
        if(premium) {
          const px=cx+w*.22,pz=depth*.22,pw=w*.31,pd=depth*.31,ph=Math.min(1.6,story*.78);
          for(const dx of [-pw/2,pw/2]) for(const dz of [-pd/2,pd/2]) box(roofG,[px+dx,topY+ph/2,pz+dz],[.065,ph,.065],mm);
          for(const dz of [-pd/2,pd/2]) box(roofG,[px,topY+ph,pz+dz],[pw+.08,.072,.076],mm);
          for(let j=0;j<9;j++) box(roofG,[px+(j/8-.5)*pw,topY+ph+.055,pz],[.038,.072,pd+.10],cladding);
          for(let j=0;j<11;j++) box(roofG,[px,topY+.016,pz+pd*((j+.5)/11-.5)],[pw,.031,pd*.084],cladding);
          for(const dx of [-pw*.22,pw*.22]) {
            box(roofG,[px+dx,topY+.15,pz],[pw*.20,.22,pd*.54],mm);
            box(roofG,[px+dx,topY+.28,pz],[pw*.197,.084,pd*.52],fabric);
            box(roofG,[px+dx,topY+.39,pz-pd*.18],[pw*.197,.079,pd*.21],fabric).rotation.x=-.46;
          }
          for(const dx of [-w*.33,w*.35]) {
            const z=-depth*.29;
            const tree=new T.Group();roofG.add(tree);tree.position.set(cx+dx,topY,z);tree.scale.setScalar(.48);
            siteProp(tree,{kind:'tree'});
          }
        }
        // Subtle rooftop HVAC mechanical units
        const hvacMat=material('#98a4ae',{metalness:.45,roughness:.45});
        chamferBox(roofG,[span*.22,topY+.24,-depth*.18],[.95,.48,.68],hvacMat,.02);
        chamferBox(roofG,[span*.22,topY+.20,depth*.16],[.72,.40,.56],hvacMat,.02);
      }
      break;
    }
    const skin=rigPart(facade,`facade-${f}`,f,true);
    const posts=rigPart(frame,`posts-${f}`,f,true);
    if(arch && f===0) {
      if(!premium) box(skin,[0,story*.44,0],[span-.65,story*.72,depth-.65],groundLobby);
      const canopy=chamferBox(skin,[-span*.16,story*.86,depth/2+.50],[span*.46,.09,1.05],canopyMat,.012);
      canopy.name='entrance-canopy';
      for(const sx of [-1,1]) for(const sz of [-1,1]) {
        const pier=chamferBox(skin,[cx+sx*(w/2-.18),y+story*.5,sz*(depth/2+.086)],[.38,story-.24,.22],stoneMat,.015);
        pier.name='stone-corner-pier';
      }
    }
    if(cantilever>0 && f>transfer) for(const z of [-depth*.37,depth*.37])
      chamferBox(posts,[span/2+cantilever-.12,y+story/2-.11,z],[.20,story+.22,.20],mt,.012);
    for(let i=0;i<=bays;i++) for(let j=0;j<=bayDepth;j++) {
      if(i!==0&&i!==bays&&j!==0&&j!==bayDepth) continue;
      const x=(i/bays-.5)*span,z=(j/bayDepth-.5)*depth;
      chamferBox(posts,[x,y+story/2,z],[.24,story-.24,.24],mt,.014);
      if(arch && f===0) {
        // Steel column baseplates at ground level
        chamferBox(posts,[x,y+.15,z],[.42,.06,.42],accentMetal,.008);
      }
      if(f===0) contact(floor,[x,y+.122,z],[.58,.58],.72);
    }
    const count=Math.max(2,2*bays+(over?1:0));
    const panel=(x,z,pw,rot,index)=>{
      const g=new T.Group(); g.position.set(x,y+story/2,z); g.rotation.y=rot; skin.add(g);
      const useSpandrel = spandrel || arch;
      const paneH=useSpandrel?story-.56:story-.24;
      const paneY=useSpandrel?.10:0;
      const paneZ=premium?-.09:arch?-.022:0; // recess glass behind mullions for architectural shadow depth
      const pane=mesh(g,unitPane,glass,[0,paneY,paneZ],[pw-.038,paneH,1]);pane.castShadow=pane.receiveShadow=false;
      // Vertical anodized aluminum mullion
      box(g,[-pw/2,0,.016],premium?[.06,story-.18,.18]:[.042,story-.18,.062],mm);
      if(premium&&f>0&&(index%3===0||n.cladding==='bronze')) {
        const nf=n.cladding==='terracotta'?1:3;
        for(let j=0;j<nf;j++) box(g,[-pw*.39+j*pw*.067,0,.105],[pw*(nf===1?.20:.041),story-.10,n.cladding==='bronze'?.19:.15],cladding);
      }
      if(useSpandrel) {
        box(g,[0,-story/2+.22,.024],[pw,.34,.060],premium?spandrelGlass:trim);
        box(g,[0,story/2-.12,.022],[pw,.11,.052],trim);
        if(arch) {
          // Horizontal intermediate transom rail + subtle architectural louver fin on upper cantilever
          box(g,[0,paneY+paneH*.22,.010],[pw-.04,.028,.044],mm);
          if(over && f>transfer) {
            box(g,[0,story/2-.24,.065],[pw-.06,.024,.11],accentMetal);
          }
        }
      } else {
        box(g,[0,-story/2+.14,.020],[pw,.096,.044],trim);
      }
    };
    for(let i=0;i<count;i++) for(const s of [-1,1]) panel(cx+(i+.5-count/2)*w/count,s*(depth/2+.024),w/count,s>0?0:Math.PI,i);
    for(let j=0;j<2*bayDepth;j++) for(const s of [-1,1]) panel(cx+s*(w/2+.025),(j+.5-bayDepth)*depth/(2*bayDepth),depth/(2*bayDepth),s*Math.PI/2,j);
  }
  const transferGroup=rigPart(frame,'truss',transfer,true);
  if(cantilever>0) for(const z of [-depth*.37,depth*.37]) {
    const p=new T.Group(); p.position.set(span*.17+e,(transfer)*story+.32,z); transferGroup.add(p);
    truss(p,{span:span*.66+cantilever,height:story-.63,panels:5,gussets:arch},tr);
  }
  if(scaleFigure || arch) {
    // Architectural human-scale figure (~1.72m tall) under the cantilever to convey true scale
    const fig=new T.Group(); fig.position.set(span/2+cantilever*.55,0,depth*.32); root.add(fig);
    siteProp(fig,{kind:'worker',pose:'inspecting'});
    fig.userData.ignoreFit=true;
    parts.scaleFigure=fig;
  }
  if(arch && n.trees!==false) {
    const treesG=new T.Group(); root.add(treesG);
    for(const [tx,tz,ts] of [[-span/2-1.05,depth/2+.75,1.0],[span/2+cantilever+.85,-depth/2-.45,.88]]) {
      const tg=new T.Group(); tg.position.set(tx,0,tz); tg.scale.setScalar(ts); treesG.add(tg);
      siteProp(tg,{kind:'tree'});
    }
    treesG.traverse(m=>{m.userData.ignoreFit=true;});
    parts.trees=treesG;
  }
  let state={sway:[0,0],torsion:0};
  const roofY=stories*story+.28;
  if(n.cm||n.cr) {
    const pins=rigPart(root,'pins',1);
    for(const [p,c] of [[mass,'#e8a930'],[pivot,'#137eaf']]) {
      const m=material(c,{emissive:c,emissiveIntensity:.18});
      mesh(pins,cylinder(12),m,[p.x,roofY+.18,p.z],[.025,.35,.025]);
      mesh(pins,new T.SphereGeometry(.11,12,8),m,[p.x,roofY+.37,p.z]);
    }
  }
  const slice=(point,f)=>{
    const u=T.MathUtils.clamp((point.y-f*story-.24)/(story-.24),0,1);
    return pose(point.clone(),f/stories,state).lerp(pose(point,(f+1)/stories,state),u);
  };
  return {parts,update:(_,__,t,next)=>{
    if(state.torsion===next.torsion&&state.sway[0]===next.sway[0]&&state.sway[1]===next.sway[1]) return;
    state={torsion:next.torsion,sway:[...next.sway]};
    const poses=Array.from({length:stories+1},(_,i)=>pose(vec([0,0,0]),i/stories,state));
    for(const [g,u] of motion) {
      g.position.copy(g.userData.restPos).add(poses[Math.round(u*stories)]);
      g.rotation.copy(g.userData.restRot);g.rotation.y=g.userData.restRot.y+state.torsion*u;
    }
    for(const [f,bend] of bends) bend(poses[f],poses[f+1],state.torsion*f/stories,state.torsion*(f+1)/stories,!state.torsion&&!state.sway.some(Boolean));
  },anchors:{transfer:()=>slice(vec([span/2,transfer*story+story*.50,depth*.37]),transfer),
    cantileverTip:()=>slice(vec([span/2+cantilever,transfer*story+story*.50,depth*.37]),transfer),
    roof:()=>pose(vec([e,stories*story+.5,0]),1,state),
    cm:()=>pose(vec([mass.x,roofY+.37,mass.z]),1,state),cr:()=>pose(vec([pivot.x,roofY+.37,pivot.z]),1,state)}};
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
export function rebarBlock(root,n) {
  const [w,h,d]=n.size??[2.2,1.1,1.8];
  const cover=n.cover??.12, barsX=n.barsX??4, barsZ=n.barsZ??3;
  const barR=n.barRadius??.028, stirrupR=n.stirrupRadius??.018, stirrups=n.stirrups??4;
  const concreteG=new T.Group(), rebarG=new T.Group();
  root.add(concreteG,rebarG);
  const mc=concreteMaterial(n.color??'#cbc8be');
  const mr=material(n.rebarColor??'#3c4a57',{metalness:.78,roughness:.32});
  const ms=material(n.stirrupColor??'#d97706',{metalness:.68,roughness:.36});
  chamferBox(concreteG,[0,h/2,0],[w,h,d],mc,.03);
  const ix=w/2-cover, iz=d/2-cover, y0=cover, y1=h-cover;
  // Horizontal longitudinal bars (top & bottom mats)
  for(const y of [y0, y1]) {
    for(let j=0;j<barsZ;j++) {
      const z=-iz+(barsZ>1?(j/(barsZ-1))*2*iz:0);
      const b=mesh(rebarG,cylinder(10),mr,[0,y,z],[barR,w-cover*1.6,barR]);
      b.rotation.z=Math.PI/2;
    }
    for(let i=0;i<barsX;i++) {
      const x=-ix+(barsX>1?(i/(barsX-1))*2*ix:0);
      const b=mesh(rebarG,cylinder(10),mr,[x,y+(y===y0?barR*1.6:-barR*1.6),0],[barR,d-cover*1.6,barR]);
      b.rotation.x=Math.PI/2;
    }
  }
  // Vertical stirrup loops around perimeter
  for(let k=0;k<stirrups;k++) {
    const x=-ix+(stirrups>1?(k/(stirrups-1))*2*ix:0);
    const pts=[
      new T.Vector3(x,y0-barR,-iz-barR),
      new T.Vector3(x,y1+barR,-iz-barR),
      new T.Vector3(x,y1+barR,iz+barR),
      new T.Vector3(x,y0-barR,iz+barR),
      new T.Vector3(x,y0-barR,-iz-barR)
    ];
    for(let s=0;s<4;s++) {
      const seg=mesh(rebarG,cylinder(8),ms,[0,0,0],[stirrupR,1,stirrupR]);
      const p1=pts[s], p2=pts[s+1], mid=p1.clone().add(p2).multiplyScalar(.5), dv=p2.clone().sub(p1);
      seg.position.copy(mid);
      seg.quaternion.setFromUnitVectors(Y,dv.clone().normalize());
      seg.scale.set(stirrupR,dv.length(),stirrupR);
    }
  }
  return {
    parts:{concrete:concreteG, rebar:rebarG},
    anchors:{
      core:()=>vec([0,h*.5,0]),
      topRebar:()=>vec([0,y1,iz]),
      stirrup:()=>vec([ix*.35,h*.5,iz+barR]),
      surface:()=>vec([0,h*.5,d/2])
    }
  };
}
export function connection(root,n) {
  const {width=1.36,depth=1.14,height=2.15,boltRadius=.045,rebar=false}=n;
  const mc=concreteMaterial('#d0c8b9'), mp=material(n.color??'#526987',{roughness:.32,metalness:.62}),
    mh=material('#c89440',{metalness:.76,roughness:.29}), washerMat=material('#9faeb7',{metalness:.74,roughness:.28});
  const top=.55, bed=.024, plate=.13, seat=top+bed+plate, cov=.09;
  contact(root,[0,.003,0],[width*2,depth*2.1]);
  const padG=new T.Group();
  chamferBox(padG,[0,top/2,0],[width*1.52,top,depth*1.62],mc,.034);
  chamferBox(padG,[0,top+bed/2,0],[width,bed,depth],material('#aab0a5',{metalness:0}),.003);
  const parts={pad:padG};
  if(rebar) {
    const cageG=new T.Group(); parts.rebar=cageG;
    const mr=material('#425262',{metalness:.78,roughness:.32}), ms=material('#d97706',{metalness:.65,roughness:.36});
    const pw=width*1.52, pd=depth*1.62, br=.018;
    for(const y of [cov, top-cov]) {
      for(const fz of [-.35,0,.35]) {
        const b=mesh(cageG,cylinder(8),mr,[0,y,fz*pd],[br,pw-cov*2,br]); b.rotation.z=Math.PI/2;
      }
      for(const fx of [-.35,0,.35]) {
        const b=mesh(cageG,cylinder(8),mr,[fx*pw,y+(y===cov?br*1.6:-br*1.6),0],[br,pd-cov*2,br]); b.rotation.x=Math.PI/2;
      }
    }
    // Vertical ties inside pad
    for(const fx of [-.35,.35]) for(const fz of [-.35,.35])
      mesh(cageG,cylinder(8),ms,[fx*pw,top/2,fz*pd],[br*.8,top-cov*2,br*.8]);
  }
  const lift=new T.Group();root.add(lift);
  chamferBox(lift,[0,plate/2,0],[width,plate,depth],mp,.022);
  member(lift,[0,plate,0],[0,height,0],{profile:'hss',width:width*.37,depth:depth*.37},mp);
  for(const s of [-1,1]) {
    const shape=contour([[s*width*.17,plate],[s*width*.32,plate],[s*width*.17,.48]]);
    mesh(lift,new T.ExtrudeGeometry(shape,{depth:.055,bevelEnabled:true,bevelSegments:1,bevelThickness:.006,bevelSize:.006}),mp,[0,0,-.0275]);
  }
  const hardware=new T.Group();root.add(hardware);root.add(padG);if(parts.rebar)root.add(parts.rebar);
  const r=Math.min(boltRadius,width*.065,depth*.065), washer=.024, nut=.072, slack=.20;
  const washerG=ringGeometry(r*1.84,r*1.06,washer,24),nutG=ringGeometry(r*1.63,r*1.05,nut,6), helix=thread(r,.019,17);
  for(const i of [-1,1]) for(const j of [-1,1]) {
    const x=i*width*.37,z=j*depth*.36;
    const rodH=rebar?top+.40:.64;
    const rodY=rebar?(top+.40)/2+.05:top+.178;
    mesh(root,cylinder(18),mh,[x,rodY,z],[r*.96,rodH,r*.96]);
    if(rebar) {
      // Embedded anchor plate / L-hook inside concrete footing
      const hook=mesh(root,cylinder(10),mh,[x-i*r*2.2,cov+.02,z],[r*.9,r*4.5,r*.9]);
      hook.rotation.z=Math.PI/2;
    }
    mesh(root,helix,mh,[x,seat-.007,z]);
    mesh(hardware,washerG,washerMat,[x,0,z]);
    mesh(hardware,nutG,mh,[x,washer,z]);
    contact(lift,[x,plate+.002,z],[r*5.2,r*5.2],.7);
  }
  const hardwareY=(gap,clamp)=>seat+Math.max(Math.max(0,gap),slack*(1-clamp));
  return {parts,
    update(gap,clamp){lift.position.y=top+bed+Math.max(0,gap);hardware.position.y=hardwareY(gap,clamp);},
    anchors:{plate:gap=>vec([width/2,seat+Math.max(0,gap),depth/2]),
      bolt:(gap,c)=>vec([width*.37+r*.55,hardwareY(gap,c)+washer+nut*.56,depth*.36+r*1.52]),
      boltAxis:(gap,c)=>vec([width*.37,hardwareY(gap,c)+washer+nut,depth*.36]),
      upliftLeft:gap=>vec([-width*.48,seat+Math.max(0,gap),depth*.47]),
      upliftRight:gap=>vec([width*.48,seat+Math.max(0,gap),depth*.47]),
      gap:gap=>vec([width/2,top+bed+Math.max(0,gap),depth/2]),foundation:()=>vec([width/2,top+bed,depth/2]),
      rebar:()=>vec([width*.32,top*.45,depth*.55])}};
}
function chevronGeometry(r) {
  // Sleek beveled 3D architectural chevron pointing along +Y
  const w=r*2.4, h=r*2.6, t=r*.72, d=r*.70;
  const s=contour([[0,h*.62],[w,-h*.38],[w-t*1.15,-h*.38],[0,h*.62-t*1.45],[-w+t*1.15,-h*.38],[-w,-h*.38]]);
  const g=new T.ExtrudeGeometry(s,{depth:d,bevelEnabled:true,bevelThickness:r*.14,bevelSize:r*.12,bevelSegments:2,steps:1});
  g.translate(0,0,-d/2);
  return g;
}
export function arrow(root,n) {
  const col=n.color??roles[n.role??'tension'];
  const pro=n.style==='pro';
  const m=material(col,{metalness:pro?.22:0,roughness:pro?.30:.47,emissive:pro?col:'#000000',emissiveIntensity:pro?.18:0});
  const r=n.radius??.072, dir=vec(n.direction??[0,1,0]).normalize();
  root.quaternion.setFromUnitVectors(Y,dir);
  const shaft=mesh(root,cylinder(pro?18:12),m), tip=mesh(root,new T.ConeGeometry(r*(pro?2.25:2.5),1,pro?20:16),m);
  let collar=null;
  if(pro) {
    const cm=material('#f8fafc',{metalness:.4,roughness:.25,emissive:col,emissiveIntensity:.35});
    collar=mesh(root,cylinder(20),cm,[0,0,0],[r*1.55,r*.45,r*1.55]);
    collar.castShadow=false;
  }
  const length=n.length??1.2;
  return {length:(progress,t)=>length*progress*(1+(n.pulse??0)*Math.sin(2*Math.PI*(n.frequency??1.25)*t)), update(_amp,progress,t){
    const l=length*progress*(1+(n.pulse??0)*Math.sin(2*Math.PI*(n.frequency??1.25)*t)), head=Math.min(l*.43,r*5);
    shaft.visible=tip.visible=l>1e-4;
    shaft.position.y=(l-head)/2;shaft.scale.set(r,l-head,r);tip.position.y=l-head/2;tip.scale.y=head;
    if(collar) { collar.visible=l>head*1.05; collar.position.y=l-head; }
  }};
}
export function flow(root,n) {
  const pts=n.points.map(vec);
  const segs=[];
  let total=0;
  for(let i=0;i<pts.length-1;i++) {
    const d=pts[i+1].distanceTo(pts[i]);
    if(d>1e-6) { segs.push({a:pts[i],b:pts[i+1],dir:pts[i+1].clone().sub(pts[i]).normalize(),len:d,start:total}); total+=d; }
  }
  if(!segs.length) throw Error('flow needs distinct points');
  const count=n.count??8, r=n.radius??.075, speed=n.speed??.45, style=n.style??'chevron';
  const showRail = n.rail ?? (style!=='cone');
  const col=n.color??roles[n.role??'tension'];
  const mat=material(col,{metalness:.22,roughness:.26,emissive:col,emissiveIntensity:.32});
  const geom = style==='cone' ? new T.ConeGeometry(r*1.65,r*3.8,12) : chevronGeometry(r);
  const items=[];
  for(let i=0;i<count;i++) {
    const m=mesh(root,geom,mat);
    m.castShadow=false; m.receiveShadow=false; m.userData.ignoreFit=true;
    items.push(m);
  }
  const rails=[];
  if(showRail) {
    const railMat=material(col,{transparent:true,opacity:.32,depthWrite:false,roughness:.35,metalness:.1,emissive:col,emissiveIntensity:.4});
    for(const s of segs) {
      const rm=mesh(root,cylinder(10),railMat,[0,0,0],[r*.32,s.len,r*.32]);
      rm.position.copy(s.a).add(s.b).multiplyScalar(.5);
      rm.quaternion.setFromUnitVectors(Y,s.dir);
      rm.castShadow=false; rm.receiveShadow=false; rm.userData.ignoreFit=true;
      rails.push(rm);
    }
  }
  const samplePath=(dist)=>{
    const d=((dist%total)+total)%total;
    for(const s of segs) if(d<=s.start+s.len+1e-6) return {pos:s.a.clone().lerp(s.b,(d-s.start)/s.len),dir:s.dir};
    const last=segs[segs.length-1]; return {pos:last.b.clone(),dir:last.dir};
  };
  return {
    update(_amp,progress,t) {
      const show=progress>1e-3;
      rails.forEach(rm=>{ rm.visible=show; });
      items.forEach((m,i)=>{
        const frac=((i/count + t*speed)%1+1)%1;
        const active=show && frac<=progress;
        m.visible=active;
        if(!active) return;
        const {pos,dir}=samplePath(frac*total);
        m.position.copy(pos);
        m.quaternion.setFromUnitVectors(Y,dir);
        const edge=Math.min(1,frac*7,(1-frac)*7);
        const sc=0.52+0.48*edge;
        m.scale.setScalar(sc);
      });
    },
    anchors:{mid:()=>samplePath(total*.5).pos, start:()=>pts[0].clone(), end:()=>pts[pts.length-1].clone()}
  };
}
export function dimension(root,n) {
  // Crisp 3D architectural dimension bracket with extension lines and 45-degree ticks
  const a=vec(n.a), b=vec(n.b), off=vec(n.offset??[0,.65,0]);
  const pa=a.clone().add(off), pb=b.clone().add(off);
  const dv=pb.clone().sub(pa), len=dv.length();
  if(len<1e-5) throw Error('dimension endpoints coincide');
  const dir=dv.clone().normalize(), r=n.radius??.022, tick=n.tickSize??.24;
  const mat=material(n.color??'#1e293b',{metalness:.25,roughness:.38});
  const mainLine=mesh(root,cylinder(10),mat,pa.clone().add(pb).multiplyScalar(.5),[r,len,r]);
  mainLine.quaternion.setFromUnitVectors(Y,dir);
  mainLine.castShadow=false; mainLine.userData.ignoreFit=true;
  const exts=[];
  if(off.length()>1e-4) {
    const extDir=off.clone().normalize(), extLen=off.length()+tick*.45;
    for(const p of [a,b]) {
      const em=mesh(root,cylinder(8),mat,p.clone().addScaledVector(extDir,extLen*.5),[r*.7,extLen,r*.7]);
      em.quaternion.setFromUnitVectors(Y,extDir);
      em.castShadow=false; em.userData.ignoreFit=true;
      exts.push(em);
    }
  }
  const ticks=[];
  const up=Math.abs(dir.y)>.95?Z:Y, side=new T.Vector3().crossVectors(dir,up).normalize(), perp=new T.Vector3().crossVectors(side,dir).normalize();
  const slashDir=dir.clone().add(perp).normalize();
  for(const p of [pa,pb]) {
    const tm=mesh(root,cylinder(8),mat,p,[r*1.15,tick,r*1.15]);
    tm.quaternion.setFromUnitVectors(Y,slashDir);
    tm.castShadow=false; tm.userData.ignoreFit=true;
    ticks.push(tm);
  }
  return {
    update(_amp,progress) {
      const k=T.MathUtils.clamp(progress,0,1), vis=k>1e-3;
      mainLine.visible=vis;
      mainLine.scale.y=len*k;
      mainLine.position.copy(pa).lerp(pb,k*.5);
      exts.forEach(m=>{m.visible=vis;});
      ticks[0].visible=vis;
      ticks[1].visible=k>.95;
    },
    anchors:{mid:()=>pa.clone().lerp(pb,.5), start:()=>pa.clone(), end:()=>pb.clone()}
  };
}

export function wall(root,n) {
  const {width=4,height=2.8,thickness=.24,finish='brick',rebar=false}=n;
  const mat=surfaceMaterial(finish,n.color,Math.max(1,width/1.6),Math.max(1,height/1.4));
  const shellG=new T.Group(); root.add(shellG);
  const set=fill(chamferBox(shellG,[0,height/2,0],[width,height,thickness],mat,.014),0);
  const parts={shell:shellG};
  if(rebar) {
    const rebarG=new T.Group(); root.add(rebarG); parts.rebar=rebarG;
    const mr=material('#3c4a57',{metalness:.78,roughness:.32});
    const br=.016, nv=Math.max(3,Math.round(width*2.5)), nh=Math.max(3,Math.round(height*2.2));
    for(let i=0;i<nv;i++) {
      const x=(-width*.44)+(nv>1?(i/(nv-1))*width*.88:0);
      mesh(rebarG,cylinder(8),mr,[x,height/2,0],[br,height-.16,br]);
    }
    for(let j=0;j<nh;j++) {
      const y=.14+(nh>1?(j/(nh-1))*(height-.28):0);
      const b=mesh(rebarG,cylinder(8),mr,[0,y,0],[br,width-.16,br]); b.rotation.z=Math.PI/2;
    }
  }
  return {parts, update:(_,__,t,state)=>set(state.pour), anchors:{center:()=>vec([0,height/2,0]), top:()=>vec([0,height,0]), face:()=>vec([0,height/2,thickness/2])}};
}
export function column(root,n) {
  const {height=3.4,width=.42,depth=width,shape='rect',finish='concrete',rebar=false,baseplate=false}=n;
  const mat=surfaceMaterial(finish,n.color,1,Math.max(1,height/1.5));
  const shellG=new T.Group(); root.add(shellG);
  const body=shape==='round'?mesh(shellG,cylinder(24),mat,[0,height/2,0],[width/2,height,width/2]):chamferBox(shellG,[0,height/2,0],[width,height,depth],mat,.018);
  const set=fill(body,0);
  const parts={shell:shellG};
  if(baseplate) {
    const bpMat=material('#364556',{metalness:.72,roughness:.28});
    chamferBox(shellG,[0,.035,0],[width*1.45,.07,depth*1.45],bpMat,.008);
  }
  if(rebar) {
    const rebarG=new T.Group(); root.add(rebarG); parts.rebar=rebarG;
    const mr=material('#3c4a57',{metalness:.78,roughness:.32}), ms=material('#d97706',{metalness:.65,roughness:.36});
    const cov=Math.min(width,depth)*.18, rx=width/2-cov, rz=depth/2-cov, br=.016;
    for(const sx of [-1,1]) for(const sz of [-1,1])
      mesh(rebarG,cylinder(8),mr,[sx*rx,height/2,sz*rz],[br,height-.12,br]);
    const ties=Math.max(4,Math.round(height*3));
    for(let k=0;k<ties;k++) {
      const y=.14+(k/(ties-1))*(height-.28);
      for(const sz of [-1,1]) { const b=mesh(rebarG,cylinder(6),ms,[0,y,sz*rz],[br*.65,rx*2,br*.65]); b.rotation.z=Math.PI/2; }
      for(const sx of [-1,1]) { const b=mesh(rebarG,cylinder(6),ms,[sx*rx,y,0],[br*.65,rz*2,br*.65]); b.rotation.x=Math.PI/2; }
    }
  }
  return {parts, update:(_,__,t,state)=>set(state.pour), anchors:{mid:()=>vec([0,height/2,0]), top:()=>vec([0,height,0]), base:()=>vec([0,0,0])}};
}
export function siteProp(root,n) {
  const kind=n.kind??'worker';
  if(kind==='worker') {
    const vest=material(n.color??'#f59e0b',{roughness:.6,metalness:.05});
    const pants=material('#2c3a47',{roughness:.75,metalness:.05});
    const skin=material('#e2b89b',{roughness:.7,metalness:0});
    const hat=material('#facc15',{roughness:.3,metalness:.1});
    // Legs, torso with high-vis vest, arms, head + safety hard hat (~1.75m tall)
    for(const sx of [-.09,.09]) mesh(root,cylinder(10),pants,[sx,.42,0],[.068,.84,.068]);
    chamferBox(root,[0,1.08,0],[.34,.52,.19],vest,.04);
    for(const sx of [-.22,.22]) {
      const arm=mesh(root,cylinder(8),vest,[sx,1.04,.02],[.05,.46,.05]);
      arm.rotation.z=sx>0?-.14:.14;
    }
    mesh(root,new T.SphereGeometry(.115,12,10),skin,[0,1.48,0]);
    const dome=mesh(root,new T.SphereGeometry(.128,12,8,0,Math.PI*2,0,Math.PI*.55),hat,[0,1.51,0]);
    dome.castShadow=true;
    mesh(root,cylinder(14),hat,[0,1.52,.03],[.145,.022,.16]);
    if(n.pose==='shovel') {
      const handle=mesh(root,cylinder(8),surfaceMaterial('wood','#a8794d'),[.30,.72,.14],[.02,1.35,.02]);
      handle.rotation.x=.22;
      chamferBox(root,[.30,.12,.28],[.22,.24,.03],material('#4b5563',{metalness:.7,roughness:.35}),.005);
    }
    contact(root,[0,.005,0],[.56,.56],.65);
    return {anchors:{head:()=>vec([0,1.62,0])}};
  }
  if(kind==='tree') return landscapeTree(root,n);
  if(kind==='crane') return towerCrane(root,n);
  if(kind==='excavator') return excavator(root,n);
  if(kind==='excavation') {
    const [w,h,d]=n.size??[5.5,1.4,4.2];
    const soil=surfaceMaterial('soil',n.color??'#ffffff',2.5,2);
    const blind=concreteMaterial('#c7c3b8');
    // Surrounding earth rim + lean concrete blinding bed at bottom of pit
    chamferBox(root,[0,0,0],[w+1.8,.16,d+1.8],soil,.03);
    chamferBox(root,[0,-h/2,0],[w-.3,.14,d-.3],blind,.02);
    // Four stepped earthen pit walls
    const wt=.9;
    chamferBox(root,[0,-h/2,-d/2-wt/2],[w+wt*2,h,wt],soil,.03);
    chamferBox(root,[0,-h/2,d/2+wt/2],[w+wt*2,h,wt],soil,.03);
    chamferBox(root,[-w/2-wt/2,-h/2,0],[wt,h,d],soil,.03);
    chamferBox(root,[w/2+wt/2,-h/2,0],[wt,h,d],soil,.03);
    return {anchors:{bed:()=>vec([0,-h/2+.1,0])}};
  }
  throw Error(`unknown site_prop kind ${kind}`);
}

// Reusable architectural/site primitives. All shapes are local to their rig.
function lineBox(p,a,b,width,depth,mat) {
  const m=box(p,[0,0,0],[width,depth,1],mat);
  place(m,vec(a),vec(b));m.position.lerp(vec(b),.5);return m;
}
function tapered(p,a,b,r0,r1,mat) {
  const v=vec(b).sub(vec(a));
  const m=mesh(p,new T.CylinderGeometry(r1,r0,1,7),mat,vec(a).lerp(vec(b),.5).toArray(),[1,v.length(),1]);
  m.quaternion.setFromUnitVectors(Y,v.normalize());return m;
}
const organicCrowns=[];
function landscapeTree(root,n) {
  const bark=surfaceMaterial('wood','#76604b',1,2), palette=['#425d43','#59754a','#718957','#4f714e','#80945a'];
  const leaf=palette.map((c,i)=>material(n.color??c,{roughness:.78+i*.04,metalness:0}));
  const soil=surfaceMaterial('soil','#e1d4bc'), curb=concreteMaterial('#b9b4a5');
  const planter=group(root,'curbed-planter');
  box(planter,[0,.095,0],[1.27,.19,1.27],soil);
  for(const sign of [-1,1]) {
    box(planter,[0,.115,sign*.66],[1.43,.23,.10],curb);
    box(planter,[sign*.66,.115,0],[.10,.23,1.22],curb);
  }
  const bole=group(root,'trunk-and-boughs');
  tapered(bole,[0,.185,0],[.05,1.38,-.026],.105,.060,bark);
  tapered(bole,[.05,1.38,-.026],[-.08,2.34,.03],.060,.020,bark);
  const crowns=group(root,'foliage-clusters');
  for(let i=0;i<12;i++) {
    const ang=i*2.39996323, rad=.60+.31*Math.sin(i*2.63)**2;
    const x=Math.cos(ang)*rad,z=Math.sin(ang)*rad,y=1.94+i*.079;
    if(i%2===0) {
      const elbow=[x*.49,y-.21,z*.48];
      tapered(bole,[.026,1.30+i*.057,0],elbow,.038,.025,bark);
      tapered(bole,elbow,[x,y-.16,z],.025,.014,bark);
    }
    if(!organicCrowns[i]) {
      const patch=new T.IcosahedronGeometry(1,2), p=patch.attributes.position;
      for(let j=0;j<p.count;j++) {
        const x=p.getX(j),y=p.getY(j),z=p.getZ(j),q=1+.13*Math.sin(x*11+y*7+i)*Math.cos(y*12-z*9);
        p.setXYZ(j,x*q,y*q,z*q);
      }
      patch.computeVertexNormals();organicCrowns[i]=patch;
    }
    const k=.48+.14*Math.sin(i*15.77)**2;
    const m=mesh(crowns,organicCrowns[i],leaf[i%leaf.length],[x,y,z],[k*1.19,k*.74,k]);
    m.rotation.y=ang;
  }
  contact(root,[0,.007,0],[1.8,1.8],.70);
  return {anchors:{top:()=>vec([0,3.22,0])}};
}
function cab(p,x,y,z,w,h,d,frame,accent) {
  const g=group(p,'operator-cab');g.position.set(x,y,z);
  const glass=glazing(.47), seat=material('#272d31',{metalness:0,roughness:.88});
  box(g,[0,.045,0],[w,.09,d],frame);
  box(g,[0,h-.04,0],[w+.065,.08,d+.055],accent);
  for(const a of [-1,1]) for(const b of [-1,1]) box(g,[a*(w/2-.025),h/2,b*(d/2-.025)],[.05,h,.05],frame);
  const pane=new T.PlaneGeometry();
  for(const k of [-1,1]) {
    const side=mesh(g,pane,glass,[0,h*.54,k*(d/2-.018)],[w-.09,h-.18,1]);side.castShadow=side.receiveShadow=false;
    box(g,[w*.11,h*.54,k*(d/2-.017)],[.035,h-.11,.036],frame);
    box(g,[0,h*.32,k*(d/2-.013)],[w-.045,.045,.04],frame);
    const end=mesh(g,pane,glass,[k*(w/2-.013),h*.54,0],[d-.08,h-.18,1]);end.rotation.y=Math.PI/2;
    end.castShadow=end.receiveShadow=false;
  }
  box(g,[-w*.15,h*.25,0],[w*.43,.12,d*.54],seat);
  box(g,[-w*.34,h*.44,0],[.09,h*.42,d*.53],seat).rotation.z=.13;
  box(g,[w*.27,h*.34,0],[w*.21,.12,d*.63],frame);
  return g;
}
function towerCrane(root,n) {
  const h=n.height??14,jib=n.span??11,tail=jib*.37,base=.50;
  const yellow=surfaceMaterial('steel',n.color??'#f9bd39'), dark=material('#303940',{roughness:.42,metalness:.70});
  const ballast=concreteMaterial('#bcb8ae'), hss=(g,a,b,w,m=yellow)=>lineBox(g,a,b,w,w,m);
  const mast=group(root,'four-sided-mast'), width=Math.min(.54,h*.08), bays=Math.min(17,Math.max(3,Math.round(h/1.25)));
  const corners=[[-width,-width],[width,-width],[width,width],[-width,width]];
  chamferBox(root,[0,base/2,0],[width*4.7,base,width*4.7],ballast,.034);
  for(const [x,z] of corners) hss(mast,[x,base,z],[x,h+base,z],.11);
  for(let k=0;k<4;k++) {
    const face=group(mast,`mast-face-${k}`), [x,z]=corners[k],[xx,zz]=corners[(k+1)%4];
    for(let i=0;i<=bays;i++) {
      const y=base+h*i/bays;
      hss(face,[x,y,z],[xx,y,zz],.052);
      if(i<bays) hss(face,[i%2?xx:x,y,i%2?zz:z],[i%2?x:xx,y+h/bays,i%2?z:zz],.049);
    }
  }
  const slew=group(root,'slewing-assembly');slew.position.set(0,h+base,0);rest(slew);
  const ring=mesh(slew,new T.CylinderGeometry(width*1.26,width*1.26,.15,20),dark,[0,.105,0]);ring.name='slewing-ring';
  for(let i=0;i<14;i++) {
    const a=i*Math.PI/7,r=width*1.27;
    box(slew,[Math.sin(a)*r,.102,Math.cos(a)*r],[width*.16,.075,width*.105],yellow).rotation.y=a;
  }
  const cabG=cab(slew,.45,.18,width+.30,.80,.82,.64,dark,yellow);
  function lattice(name,length,sign) {
    const g=group(slew,name), q=Math.min(.31,jib*.07), panels=Math.min(12,Math.max(3,Math.ceil(length/1.10)));
    const at=(i,k)=>[sign*length*i/panels,k===2?.78:.27,k===2?0:(k===0?-q:q)];
    for(let k=0;k<3;k++) hss(g,at(0,k),at(panels,k),.074);
    for(let i=0;i<=panels;i++) for(const [a,b] of [[0,1],[0,2],[1,2]]) {
      hss(g,at(i,a),at(i,b),.042);
      if(i<panels) hss(g,at(i,i%2?a:b),at(i+1,i%2?b:a),.042);
    }
  }
  lattice('triangular-main-jib',jib,1);lattice('triangular-counter-jib',tail,-1);
  const rear=group(slew,'counterweight-stack');
  for(let i=0;i<4;i++) chamferBox(rear,[-tail*(.67+i*.078),.60,0],[tail*.070,.76,.74],ballast,.018);
  const apex=[0,Math.min(2.05,jib*.29),0];
  for(const z of [-.34,.34]) hss(slew,[0,.20,z],apex,.094);
  for(const x of [-tail*.90,jib*.61,jib*.95]) rod(slew,apex,[x,.78,0],.014,dark);
  const trolley=group(slew,'rolling-trolley');
  box(trolley,[0,.20,0],[.48,.16,.76],dark);
  for(const x of [-.19,.19]) for(const z of [-.30,.30]) mesh(trolley,cylinder(10),dark,[x,.31,z],[.085,.066,.085]).rotation.x=Math.PI/2;
  const sheave=group(trolley,'pulley-block'), cables=[];
  for(const x of [-.105,.105]) {
    cables.push(rest(mesh(trolley,cylinder(6),dark,[x,0,0],[.012,1,.012])));
    box(sheave,[x,-.017,0],[.048,.20,.28],yellow).rotation.y=Math.PI/2;
  }
  mesh(sheave,cylinder(12),dark,[0,0,0],[.112,.15,.112]).rotation.x=Math.PI/2;
  const hookCurve=new T.CatmullRomCurve3([[0,-.06,0],[0,-.19,0],[-.09,-.31,0],[.014,-.41,0],[.145,-.33,0],[.14,-.24,0]].map(vec));
  mesh(sheave,new T.TubeGeometry(hookCurve,13,.033,7,false),dark).name='curved-forged-hook';
  const local=(o,p)=>root.worldToLocal(o.localToWorld(vec(p)));
  return {update(v,p){
    const u=unit(p), drop=Math.min(h*.77,(.29+.20*Math.sin(u*Math.PI))*h);
    slew.rotation.y=slew.userData.restRot.y+v;
    trolley.position.x=trolley.userData.restPos.x+jib*(.14+.76*u);
    for(const c of cables){c.position.y=c.userData.restPos.y+.20-drop/2;c.scale.y=drop;}
    sheave.position.y=sheave.userData.restPos.y+.20-drop;
  },anchors:{hook:()=>local(sheave,[.015,-.39,0]),cab:()=>local(cabG,[0,.43,.34])}};
}
// Outline in local XY, thickness along Z. Used for cast steel profiles and grousers.
function profilePlate(g,points,depth,m) {
  const geo=new T.ExtrudeGeometry(contour(points),{depth,bevelEnabled:false});geo.translate(0,0,-depth/2);
  return mesh(g,geo,m);
}
function excavator(root,n) {
  const yellow=material(n.color??'#eab044',{roughness:.40,metalness:.36}), dark=material('#333b40',{roughness:.66,metalness:.54});
  const rubber=material('#343536',{roughness:.88,metalness:.10}), chrome=material('#a7bac4',{roughness:.21,metalness:.89});
  const tr=group(root,'crawler-tracks');
  const ellipse=(x,y,a)=>[x+Math.cos(a)*.285,y+Math.sin(a)*.285];
  const path=[...Array.from({length:9},(_,i)=>ellipse(1.07,.29,-Math.PI/2+i*Math.PI/8)),
    ...Array.from({length:9},(_,i)=>ellipse(-1.07,.29,Math.PI/2+i*Math.PI/8))];
  for(const z of [-.74,.74]) {
    const track=group(tr,'track-frame');track.position.z=z;
    profilePlate(track,path,.36,rubber);
    for(let i=0;i<14;i++) for(const y of [.034,.554]) box(track,[(i/13-.5)*2.12,y,0],[.090,.048,.47],dark);
    for(const end of [-1,1]) for(let i=1;i<7;i++) {
      const a=(i/7-.5)*Math.PI, [x,y]=ellipse(end*1.07,.29,end>0?a:a+Math.PI);
      box(track,[x,y,0],[.064,.099,.47],dark).rotation.z=a;
    }
    for(let i=0;i<7;i++) {
      const x=(i/6-.5)*2.13,r=i===0||i===6?.178:.118;
      for(const sign of [-1,1]) mesh(track,cylinder(12),chrome,[x,r+.105,sign*.189],[r,.051,r]).rotation.x=Math.PI/2;
    }
    box(track,[0,.41,0],[1.93,.10,.43],dark);
  }
  mesh(root,cylinder(14),dark,[0,.62,0],[.57,.22,.57]);
  chamferBox(root,[-.22,.84,0],[1.93,.39,1.64],yellow,.055);
  const rear=mesh(root,new T.SphereGeometry(1,16,8),yellow,[-.99,.97,0],[.51,.44,.80]);rear.name='curved-counterweight';
  for(let i=0;i<7;i++) box(root,[-.83+i*.085,1.035,-.824],[.046,.13,.012],dark);
  cab(root,-.17,.97,.43,1.05,1.02,.69,dark,yellow);
  const boom=group(root,'boom'), stick=group(boom,'stick'), bucket=group(stick,'digging-bucket');
  boom.position.set(.53,1.03,-.33);stick.position.set(1.60,1.50,0);bucket.position.set(.73,-1.18,0);
  rest(boom);rest(stick);rest(bucket);
  profilePlate(boom,[[-.10,-.10],[.12,-.16],[.91,1.06],[1.67,1.40],[1.64,1.63],[.73,1.42]],.23,yellow);
  profilePlate(stick,[[-.14,.10],[.10,.09],[.83,-1.25],[.63,-1.31]],.18,yellow);
  const outline=[[-.30,.10],[.12,.12],[.36,-.04],[.41,-.25],[.29,-.43],[-.28,-.48],[-.15,-.32],[-.12,-.16]];
  for(const z of [-.245,.245]) profilePlate(bucket,outline,.045,dark).position.z=z;
  for(let i=1;i<6;i++) lineBox(bucket,[...outline[i],-.24],[...outline[i],.24],.061,.31,dark);
  for(let i=0;i<5;i++) box(bucket,[-.268,-.474,(i-2)*.103],[.168,.056,.068],chrome).name='bucket-tooth';
  for(const [g,r] of [[boom,.127],[stick,.105],[bucket,.092]]) mesh(g,cylinder(12),chrome,[0,0,0],[r,.31,r]).rotation.x=Math.PI/2;
  const link=(g,start,endGroup,end,z)=>{
    const shell=mesh(g,cylinder(10),dark), piston=mesh(g,cylinder(9),chrome);shell.name='hydraulic-barrel';piston.name='chrome-piston';
    const aim=(m,a,b,r)=>{const delta=b.clone().sub(a);m.position.copy(a).lerp(b,.5);m.scale.set(r,delta.length(),r);m.quaternion.setFromUnitVectors(Y,delta.normalize());};
    return ()=>{
      const a=vec([...start,z]),b=g.worldToLocal(endGroup.localToWorld(vec([...end,z]))), c=a.clone().lerp(b,.64);
      aim(shell,a,c,.064);aim(piston,c,b,.033);
    };
  };
  const hydraulics=[...[-.17,.17].map(z=>link(root,[.41,.85],boom,[.74,.99],z)),link(boom,[.93,1.54],stick,[.42,-.54],.14),link(stick,[.47,-.47],bucket,[.14,.09],.085)];
  contact(root,[0,.004,0],[3.2,2.4],.80);
  return {update(v){
    boom.rotation.z=boom.userData.restRot.z+v*.31;stick.rotation.z=stick.userData.restRot.z-v*.43;bucket.rotation.z=bucket.userData.restRot.z+v*.32;
    for(const sample of hydraulics) sample();
  },anchors:{bucket:()=>root.worldToLocal(bucket.localToWorld(vec([-.28,-.48,0])))}};
}

// Mutable render geometry is always sampled from rest; no frame-to-frame integration.
const unit = u => T.MathUtils.clamp(u,0,1);
function fill(mesh,bottom,restY=mesh.position.y) {
  const sy=mesh.scale.y;
  Object.assign(mesh.userData,{concretePour:true,fitY:restY,fitScaleY:sy});
  return u=>{
    u=unit(u);
    mesh.visible=u>0;
    mesh.position.y=bottom+(restY-bottom)*u;
    mesh.scale.y=sy*Math.max(.0001,u);
  };
}
function rod(p,a,b,r,mat) {
  const av=vec(a), bv=vec(b), d=bv.clone().sub(av);
  const m=mesh(p,cylinder(8),mat,av.lerp(bv,.5).toArray(),[r,d.length(),r]);
  m.quaternion.setFromUnitVectors(Y,d.normalize());
  return m;
}
function pipe(p,points,r,mat) {
  return points.slice(1).map((b,i)=>rod(p,points[i],b,r,mat));
}
function optic(color,ior,thickness,transmission=.94) {
  return new T.MeshPhysicalMaterial({color,roughness:.11,ior,thickness,transmission,
    attenuationColor:color,attenuationDistance:2.5});
}
function opticalBox(p,xyz,dims,mat) {
  const m=box(p,xyz,dims,mat);m.castShadow=false;m.receiveShadow=false;
  m.userData.nonOccluding=true;return m;
}
function pool(root,n) {
  const [w,h,d]=n.size??[5,1,2], t=n.thickness??Math.min(.12,w*.12,h*.17,d*.12), level=n.waterLevel??.76;
  const innerW=w-2*t, innerD=d-2*t, wet=(h-t)*level;
  const acrylic=optic('#d7f3f4',1.49,t), water=optic(n.color??'#62d4d2',1.333,wet,.85);
  const ripple=new T.DataTexture(new Uint8Array(64*64*4),64,64);
  for(let y=0;y<64;y++) for(let x=0;x<64;x++) {
    const a=x*Math.PI/32,b=y*Math.PI/32,i=(y*64+x)*4;
    ripple.image.data.set([128+25*Math.sin(2*a+b),128+21*Math.cos(a-3*b),251,255],i);
  }
  ripple.wrapS=ripple.wrapT=T.RepeatWrapping;ripple.repeat.set(2,1);ripple.magFilter=T.LinearFilter;ripple.minFilter=T.LinearFilter;ripple.needsUpdate=true;
  water.normalMap=ripple;water.normalScale.set(.32,.32);
  opticalBox(root,[0,t/2,0],[w,t,d],acrylic);
  for(const sign of [-1,1]) {
    opticalBox(root,[0,(h+t)/2,sign*(d-t)/2],[w,h-t,t],acrylic);
    opticalBox(root,[sign*(w-t)/2,(h+t)/2,0],[t,h-t,innerD],acrylic);
  }
  if(wet>0) opticalBox(root,[0,t+wet/2,0],[innerW*.999,wet,innerD*.999],water);
  else ripple.dispose();
  // Narrow solid edge cues remain legible against alabaster even at a distance.
  const edge=material('#518384',{metalness:.42,roughness:.24});
  for(const z of [-1,1]) box(root,[0,h,z*(d-t)/2],[w,.014,.024],edge);
  const anchors={surface:()=>vec([0,t+wet,0]),ends:()=>vec([w/2,h,0])};
  return {update:(_,__,time)=>ripple.offset.set((time*.11)%1,(-time*.073)%1),anchors};
}
function shore(p,x,y,z,h,metal) {
  box(p,[x,y+.025,z],[.22,.05,.22],metal);
  mesh(p,cylinder(10),metal,[x,y+h*.34,z],[.047,h*.64,.047]);
  const spindle=mesh(p,cylinder(10),metal,[x,y+h*.75,z],[.032,h*.48,.032]);
  mesh(p,cylinder(10),metal,[x,y+h*.60,z],[.072,.09,.072]);
  const plate=rest(box(p,[x,y+h,z],[.22,.052,.21],metal));rest(spindle);
  return amount=>{
    const lift=T.MathUtils.clamp(amount,-h*.2,h*.2);
    plate.position.y=plate.userData.restPos.y+lift;spindle.position.y=spindle.userData.restPos.y+lift;
  };
}
function formwork(root,n) {
  const [w,h,d]=n.size??[3,.3,1.8], mode=n.mode??'slab', sh=n.shoreHeight??1.6;
  const steelMat=material('#526477'), brace=material('#967360',{metalness:.1});
  const panel=n.finish==='steel'?surfaceMaterial('steel','#738391'):surfaceMaterial('wood','#f4d9a5');
  const moves=[],props=[];
  const piece=(xyz,move)=>{const g=new T.Group();root.add(g);moves.push([g,vec(xyz),vec(move)]);return g;};
  for(const sign of [-1,1]) {
    const work=piece([0,0,sign*(d/2+.044)],[0,0,sign*.52]);
    const count=Math.min(10,Math.max(2,Math.ceil(w/.7)));
    for(let i=0;i<count;i++) {
      const x=w*((i+.5)/count-.5);
      box(work,[x,h/2,0],[w/count*.992,h,.082],panel);
      box(work,[x,h/2,sign*.064],[.058,h+.08,.05],brace);
    }
    if(mode==='column') {
      const side=piece([sign*(w/2+.044),0,0],[sign*.52,0,0]);
      box(side,[0,h/2,0],[.082,h,d],panel);
      for(const u of [.22,.55,.84]) box(side,[sign*.06,h*u,0],[.042,.065,d+.16],steelMat);
    }
  }
  if(mode!=='column') {
    const base=piece([0,0,0],[0,-.48,0]);
    box(base,[0,-.045,0],[w,.085,d],panel);
    for(const x of [-w*.34,0,w*.34]) for(const z of [-d*.3,d*.3]) props.push(shore(base,x,-sh,z,sh-.08,steelMat));
  }
  return {update:(extension,progress)=>{
    const u=1-unit(progress);
    for(const adjust of props) adjust(extension);
    for(const [g,rest,delta] of moves) {g.position.copy(rest).addScaledVector(delta,u);g.visible=u<.999;}
  },anchors:{soffit:()=>vec([0,-.09,d/2])}};
}
function stair(root,n) {
  const [w,h,d]=n.size??[1.8,2,4], steps=n.steps??8, landing=n.landing??d*.20;
  const run=d-2*landing, runStep=run/steps, rise=h/steps, waist=Math.min(.19,rise*.83), start=-run/2;
  const shell=new T.Group(), rebar=new T.Group(), forms=new T.Group();root.add(shell,rebar,forms);
  const concrete=concreteMaterial(n.color??'#cac6ba'), bar=material('#415468',{metalness:.69}), splice=material('#e2a43d');
  const pieces=[];
  const pourPiece=(pos,sz)=>{
    const m=box(shell,pos,sz,concrete), bottom=pos[1]-sz[1]/2;
    pieces.push([fill(m,bottom),bottom,sz[1]]);
  };
  const bottomLanding=-d/2+landing/2, upperLanding=d/2-landing/2;
  pourPiece([0,-waist/2,bottomLanding],[w,waist,landing]);
  for(let i=0;i<steps;i++) {
    const top=(i+1)*rise,bottom=i*rise-waist,z=start+(i+.5)*runStep;
    pourPiece([0,(bottom+top)/2,z],[w,top-bottom,runStep]);
  }
  pourPiece([0,h-waist/2,upperLanding],[w,waist,landing]);
  const cover=waist*.30, br=Math.min(.024,waist*.12,w*.045);
  for(const x of [-.39,-.2,0,.2,.39].map(u=>u*w)) {
    pipe(rebar,[[x,-cover,-d*.48],[x,-cover,start],[x,h-cover,-start],[x,h-cover,d*.48]],br,bar);
  }
  for(let i=0;i<=steps;i++) {
    const y=i*rise-cover,z=start+i*runStep;
    rod(rebar,[-w*.44,y,z],[w*.44,y,z],br*.78,bar);
  }
  // Splayed crossing bars at the landing interface; illustrative, not a bar schedule.
  for(const sign of [-1,1]) pipe(rebar,[[sign*w*.42,h-rise*.64,-start-runStep],[-sign*w*.36,h-cover*2,-start+landing*.63]],br,splice);
  const timber=surfaceMaterial('wood','#d3ad78'), props=material('#466074'), backing=material('#78553c');
  const support=group(root,'stair-support'), propBank=group(forms,'shore-bank');
  const soffit=group(forms,'soffit-panels');
  const side=[-1,1].map(sign=>group(forms,sign<0?'left-forms':'right-forms'));
  const clearance=.010, board=.055, foot=-waist-.65, supportMat=concreteMaterial('#bdbab1');
  const approach=landing*.92;
  // Independent permanent bearing seats, separated from removable plywood.
  box(support,[0,-waist*.66,-d/2-approach/2],[w*1.37,waist*1.32,approach],supportMat).name='lower-floor';
  box(support,[0,h-waist*.66,d/2+approach/2],[w*1.36,waist*1.32,approach],supportMat).name='upper-floor';
  box(support,[0,foot-.04,0],[w*1.33,.08,d+approach*2],supportMat).name='foundation';
  for(const [z,y] of [[-d/2+landing*.12,-waist],[d/2-landing*.12,h-waist]]) {
    const seatDepth=landing*.20, depth=Math.min(.24,landing*.2);
    box(support,[0,y-depth/2,z],[w*1.08,depth,seatDepth],supportMat).name='landing-bearing';
    const height=y-depth-foot;
    for(const x of [-w*.36,w*.36]) chamferBox(support,[x,foot+height/2,z],[w*.15,height,seatDepth*.94],supportMat,.012).name='bearing-column';
  }
  const adjustable=[];
  for(let i=0;i<steps;i++) {
    const z=start+(i+.5)*runStep,y=i*rise-waist;
    box(soffit,[0,y-clearance-board/2,z],[w+.11,board,runStep*.995],timber).name='soffit-board';
    for(const [index,sign] of [-1,1].entries()) {
      const x=sign*(w/2+clearance+board/2);
      box(side[index],[x,y+(rise+waist)*.5,z],[board,rise+waist+.014,runStep*.995],timber).name='side-board';
      if(i%2===0) box(side[index],[x+sign*.047,y+rise*.5,z],[.04,rise+waist+.08,runStep*.22],backing);
    }
    if(i%2===0) for(const x of [-w*.3,w*.3]) {
      const length=y-clearance-board-.025-foot;
      adjustable.push([shore(propBank,x,foot,z,length,props),length]);
    }
  }
  for(const [z,y] of [[bottomLanding,-waist],[upperLanding,h-waist]]) {
    // Leave the permanent seat unobstructed at the outer edge of each landing.
    box(soffit,[0,y-clearance-board/2,z+(z<0?1:-1)*landing*.115],[w+.11,board,landing*.76],timber).name='soffit-board';
  }
  const phase=(u,a,b)=>T.MathUtils.smoothstep(u,a,b);
  return {parts:{shell,rebar,formwork:forms,support},update:(_,progress,t,state)=>{
    const waterline=-waist+(h+waist)*unit(state.pour);
    for(const [set,bottom,thick] of pieces) set((waterline-bottom)/thick);
    const u=1-unit(progress);
    for(const [set,length] of adjustable) set(-length*.20*phase(u,0,.27));
    const sideOut=phase(u,.24,.61), down=phase(u,.48,.82), remove=phase(u,.68,1), shoreOut=phase(u,.73,1);
    for(let i=0;i<side.length;i++) {
      const g=side[i], sign=i===0?-1:1;
      g.position.set(g.userData.restPos.x+sign*(sideOut*.18+remove*w*1.25),g.userData.restPos.y-down*.24,g.userData.restPos.z);
      g.visible=u<1;
    }
    soffit.position.set(soffit.userData.restPos.x+remove*w*1.50,soffit.userData.restPos.y-down*.14,soffit.userData.restPos.z);
    propBank.position.set(propBank.userData.restPos.x-shoreOut*w*1.48,propBank.userData.restPos.y,propBank.userData.restPos.z);
    soffit.visible=propBank.visible=u<1;
  },anchors:{lower:()=>vec([0,0,-d/2]),upper:()=>vec([0,h,d/2]),splice:()=>vec([0,h-.045,-start+landing*.23])}};
}
function bearing(root,n) {
  const [w,h,d]=n.size??[1.7,.44,1.15], [ux,,uz]=n.axis??[1,0,0], axis=vec([ux,0,uz]).normalize();
  const steelMat=material('#68788c',{metalness:.70,roughness:.24}), rubber=material('#222c36',{metalness:0,roughness:.88});
  const ptfe=material('#f0e9d6',{metalness:0,roughness:.28}), bronze=material('#a77639',{metalness:.66});
  const slide=group(root,'sliding-counterface');
  chamferBox(root,[0,h*.08,0],[w,h*.16,d],steelMat);
  for(let i=0;i<5;i++) {
    chamferBox(root,[0,h*(.19+i*.105),0],[w*.79,h*.086,d*.77],i%2===0?rubber:steelMat,.012);
  }
  box(root,[0,h*.714,0],[w*.79,h*.067,d*.77],ptfe);
  box(slide,[0,h*.79,0],[w*.91,h*.09,d*.87],bronze);
  chamferBox(slide,[0,h*.91,0],[w*.92,h*.18,d*.88],steelMat,.022);
  for(const x of [-w*.43,w*.43]) for(const z of [-d*.41,d*.41]) mesh(root,cylinder(6),steelMat,[x,h*.185,z],[.052,h*.075,.052]);
  const vectors=group(root,'vectors'), vectorRig=group(vectors,'slip-vector-rig');
  vectorRig.position.y=h*1.43;rest(vectorRig);
  const arrows=[-1,1].map(sign=>{const g=new T.Group();vectorRig.add(g);return arrow(g,{direction:axis.clone().multiplyScalar(sign).toArray(),length:w*.48,radius:w*.026,style:'pro',color:'#00a69b'});});
  vectors.traverse(o=>{o.userData.ignoreFit=true;});
  return {parts:{vectors},update:(v,p,t)=>{
    slide.position.copy(slide.userData.restPos).addScaledVector(axis,v);
    for(const a of arrows) a.update(0,p,t);
  },anchors:{plate:()=>slide.position.clone().add(vec([0,h,0])),joint:()=>vec([0,h*.747,d*.385])}};
}
function glassPanel(root,n) {
  const [w,h,d]=n.size??[2,2.2,.055], frame=material('#505d67',{metalness:.77,roughness:.27}), pad=material('#dbab60',{metalness:.41});
  const bead=Math.min(.065,w*.08,h*.08), pane=optic(n.color??'#b9e3e7',1.52,d);
  opticalBox(root,[0,h/2,0],[w-2*bead,h-2*bead,d],pane);
  for(const x of [-1,1]) box(root,[x*(w-bead)/2,h/2,0],[bead,h,d*2.2],frame);
  box(root,[0,bead/2,0],[w,bead,d*2.3],frame);
  const headPart=group(root,'head'), head=group(headPart,'deflection-head-rig');
  const gap=n.headGap??.11, mode=n.headMode??'legacy';
  if(mode!=='legacy') {
    // The slab, channel, brackets and slab-side anchors share one rigid moving assembly.
    // The lite and the glazing shoe intentionally do not inherit that motion.
    const concrete=surfaceMaterial('concrete','#d3cbbd',1.6,1);
    chamferBox(head,[0,h+gap+bead+.14,-.06],[w+.18,.28,d*8.6],concrete,.012).name='head-concrete';
    for(const x of [-w*.35,0,w*.35]) {
      box(head,[x,h+gap+bead+.007,0],[.16,.018,d*2.9],frame).name='slab-bracket';
      for(const z of [-d*1.06,d*1.06]) mesh(head,cylinder(6),frame,[x,h+gap+bead-.012,z],[.016,.026,.016]).name='slab-anchor';
    }
  }
  box(head,[0,h+gap+bead/2,0],[w+.14,bead,d*3.8],frame);
  for(const z of [-1,1]) box(head,[0,h+gap-bead, z*d*1.69],[w+.14,bead*2.6,bead*.55],frame);
  for(const x of [-w*.32,w*.32]) {
    // Two rails and end blocks leave an actual open slot around the moving fastener.
    const z=d*2.05;
    if(mode!=='fixed') {
      const railHeight=mode==='sliding'?bead*3.3:bead*2.6;
      for(const dx of [-bead*.42,bead*.42]) box(head,[x+dx,h+gap-bead,z],[bead*.26,railHeight,.02],pad);
      for(const dy of [-railHeight*.47,railHeight*.47]) box(head,[x,h+gap-bead+dy,z],[bead*1.10,bead*.25,.02],pad);
    } else box(head,[x,h+gap-bead,z],[bead*1.12,bead*1.6,.02],frame).name='rigid-bracket';
    // Sliding mode uses a glazing-side captive pin, not a slab-side anchor.
    const bolt=mesh(mode==='fixed'?head:root,cylinder(6),frame,[x,mode==='fixed'?h+gap-bead:h-.028,z+.025],[bead*.28,.031,bead*.28]);
    bolt.name=mode==='fixed'?'rigid-fastener':'glazing-pin'; bolt.rotation.x=Math.PI/2;
  }
  const cracks=group(root,'cracks');
  const center=[w*.14,h*(mode==='fixed'?.88:.64),d*.5], unitSize=Math.min(w,h), segments=[];
  const glassMargin=.012;
  const add=(a,b,t0,t1)=>{
    // Stop the fracture at the actual glass edge, not across the head channel.
    const clip=([x,y])=>[T.MathUtils.clamp(x,-w/2+bead+glassMargin,w/2-bead-glassMargin),
      T.MathUtils.clamp(y,bead+glassMargin,h-bead-glassMargin)];
    if(mode!=='legacy') [a,b]=[clip(a),clip(b)];
    if(Math.hypot(a[0]-b[0],a[1]-b[1])>1e-6) segments.push([a,b,t0,t1]);
  };
  const spokes=[];
  for(let i=0;i<11;i++) {
    const angle=i*2*Math.PI/11+.11+.10*Math.sin(i*3.7), radius=unitSize*(.28+.064*Math.sin(i*7.93));
    const at=(f,jiggle)=>[center[0]+Math.cos(angle+jiggle)*radius*f,center[1]+Math.sin(angle+jiggle)*radius*f];
    const points=[[...center],at(.19,.05),at(.39,-.06),at(.62,.037),at(.81,-.032),at(1,.024)];
    const delay=i*.012;
    for(let j=1;j<points.length;j++) add(points[j-1],points[j],delay+(j-1)*.11,delay+j*.11);
    for(const [j,turn] of [[2,-.20],[3,.20]]) {
      const p=at(j*.18+.23,turn*.8);
      add(points[j],p,delay+.23+j*.07,delay+.37+j*.07);
      add(p,at(j*.17+.34,turn),delay+.37+j*.07,delay+.49+j*.07);
    }
    spokes.push(points);
  }
  for(let i=0;i<spokes.length;i++) for(const j of [1,2,3]) {
    if(j===3&&i%3===0) continue;
    const a=spokes[i][j],b=spokes[(i+1)%spokes.length][j], dx=b[0]-a[0],dy=b[1]-a[1];
    const elbow=[a[0]+dx*.42+dy*.14,a[1]+dy*.42-dx*.14];
    add(a,elbow,.39+j*.09,.53+j*.09);add(elbow,b,.53+j*.09,.67+j*.09);
  }
  const ribbon=(name,color,opacity,width,z)=>{
    const geo=new T.BufferGeometry(), pos=new T.BufferAttribute(new Float32Array(segments.length*18),3).setUsage(T.DynamicDrawUsage);
    geo.setAttribute('position',pos);
    const m=mesh(cracks,geo,new T.MeshBasicMaterial({color,opacity,transparent:true,depthWrite:false,side:T.DoubleSide,forceSinglePass:true,toneMapped:false}));
    m.name=name;m.castShadow=m.receiveShadow=false;m.userData.helper=true;m.frustumCulled=false;
    return crack=>{
      let j=0;m.visible=crack>0;
      for(const [a,b,start,end] of segments) {
        const u=unit((crack-start)/(end-start));if(u<=0) continue;
        const dx=b[0]-a[0],dy=b[1]-a[1],k=unitSize*width/Math.hypot(dx,dy), nx=-dy*k,ny=dx*k;
        const x=a[0]+dx*u,y=a[1]+dy*u;
        pos.setXYZ(j++,a[0]+nx,a[1]+ny,z);pos.setXYZ(j++,a[0]-nx,a[1]-ny,z);pos.setXYZ(j++,x-nx,y-ny,z);
        pos.setXYZ(j++,a[0]+nx,a[1]+ny,z);pos.setXYZ(j++,x-nx,y-ny,z);pos.setXYZ(j++,x+nx,y+ny,z);
      }
      geo.setDrawRange(0,j);pos.needsUpdate=true;
    };
  };
  const halo=ribbon('stress-halo','#ad3149',.56,.005,d*.5+.003);
  const white=ribbon('fracture-specular','#fbffee',.98,.00175,d*.5+.004);
  return {parts:{head:headPart,cracks},update:(v,p,t,state)=>{
    head.position.y=head.userData.restPos.y+v;
    halo(state.crack);white(state.crack);
  },anchors:{impact:()=>vec(center),slot:()=>root.worldToLocal(head.localToWorld(vec([w*.32,h+gap-bead,d*2.05+.018])))}};
}
function arcArrow(root,n) {
  const r=n.radius??1, angle=n.angle??Math.PI*1.55, start=n.startAngle??0, q=n.thickness??.032;
  const normal=vec(n.axis??[0,1,0]).normalize(), basis=vec(Math.abs(normal.x)<.9?[1,0,0]:[0,0,1]);
  basis.addScaledVector(normal,-basis.dot(normal)).normalize();const ortho=normal.clone().cross(basis);
  const xy=u=>basis.clone().multiplyScalar(r*Math.cos(start+angle*u)).addScaledVector(ortho,r*Math.sin(start+angle*u));
  const mat=material(n.color??roles[n.role]??'#cc3754',{metalness:.2,emissive:n.color??roles[n.role]??'#cc3754',emissiveIntensity:.21});
  const N=48, curve=new T.Curve();curve.getPoint=(u,target=new T.Vector3())=>target.copy(xy(u));
  const tube=new T.TubeGeometry(curve,N,q,6,false), body=mesh(root,tube,mat);
  const tip=mesh(root,new T.ConeGeometry(q*2.7,q*7,8),mat);
  body.castShadow=tip.castShadow=false;
  return {update:(v,p)=>{
    const u=unit(p), a=start+angle*u;
    tube.setDrawRange(0,Math.floor(u*N)*36);
    tip.position.copy(xy(u));tip.visible=u>0;
    tip.quaternion.setFromUnitVectors(Y,basis.clone().multiplyScalar(-Math.sin(a)).addScaledVector(ortho,Math.cos(a)).multiplyScalar(Math.sign(angle)));
  },anchors:{start:()=>xy(0),end:(v,p)=>xy(unit(p))}};
}
function diagram(root,n) {
  const a=vec(n.a), b=vec(n.b), normal=vec(n.axis??[0,-1,0]).normalize();
  const mat=new T.MeshBasicMaterial({color:n.color??'#2855bb'}), wash=mat.clone();
  wash.side=T.DoubleSide;wash.transparent=true;wash.opacity=.23;wash.depthWrite=false;
  const thick=n.thickness??.035, h=n.height??.75, total=36;
  const xyz=new T.BufferAttribute(new Float32Array(total*18),3), geom=new T.BufferGeometry();geom.setAttribute('position',xyz);
  const patch=mesh(root,geom,wash);patch.frustumCulled=false;patch.castShadow=false;
  const point=(u,amplitude)=>a.clone().lerp(b,u).addScaledVector(normal,amplitude*4*u*(1-u));
  const rail=Array.from({length:total},()=>mesh(root,cylinder(8),mat,[0,0,0],[thick,1,thick]));
  for(const m of rail) m.castShadow=false;
  return {update:(v,p)=>{
    const amp=h+v, progress=unit(p);
    for(let i=0;i<total;i++) {
      const u=i/total,z=(i+1)/total, m=rail[i];m.visible=u<progress;if(!m.visible) continue;
      const r=Math.min(z,progress), x=point(u,amp), y=point(r,amp), d=y.clone().sub(x);
      m.position.copy(x).lerp(y,.5);m.scale.y=d.length();m.quaternion.setFromUnitVectors(Y,d.normalize());
      const c=a.clone().lerp(b,u), e=a.clone().lerp(b,r);
      [c,x,y,c,y,e].forEach((q,j)=>xyz.setXYZ(i*6+j,q.x,q.y,q.z));
    }
    xyz.needsUpdate=true;geom.setDrawRange(0,Math.ceil(progress*total)*6);
  },anchors:{start:()=>a.clone(),peak:v=>point(.5,h+v),end:(v,p)=>point(unit(p),h+v)}};
}


// ---- v8 Lookdev, Checkerboard Studio, Color-Coded Focus & Non-Clipping Annotations ----
export const focusRoles = Object.freeze({
  danger: '#e11d48',
  warning: '#f59e0b',
  solution: '#10b981',
  tension: '#0ea5e9',
  accent: '#d4942a',
});

export function checkerFloor(radius = 14, opts = {}) {
  const {
    tiles = 24,
    colorA = '#ebe7de',
    colorB = '#dfd9cd',
    lineColor = 'rgba(110, 122, 132, 0.16)',
    opacity = 0.88,
    drafting = false,
  } = opts;
  let mat;
  if (typeof document !== 'undefined') {
    const size = 512;
    const c = document.createElement('canvas');
    c.width = size; c.height = size;
    const ctx = c.getContext('2d');
    const step = size / 8;
    for (let y = 0; y < 8; y++) {
      for (let x = 0; x < 8; x++) {
        ctx.fillStyle = ((x + y) & 1) === 0 ? colorA : colorB;
        ctx.fillRect(x * step, y * step, step, step);
      }
    }
    ctx.strokeStyle = lineColor;
    ctx.lineWidth = drafting ? 1.6 : 1.0;
    for (let i = 0; i <= 8; i++) {
      const p = i * step;
      ctx.beginPath(); ctx.moveTo(p, 0); ctx.lineTo(p, size); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(0, p); ctx.lineTo(size, p); ctx.stroke();
    }
    if (drafting) {
      ctx.strokeStyle = 'rgba(92, 108, 120, 0.26)';
      ctx.lineWidth = 2.0;
      ctx.strokeRect(0, 0, size, size);
    }
    const tex = new T.CanvasTexture(c);
    tex.wrapS = tex.wrapT = T.RepeatWrapping;
    const rep = Math.max(2, Math.round(tiles / 4));
    tex.repeat.set(rep, rep);
    tex.colorSpace = T.SRGBColorSpace;
    // Soft radial alpha fade so the studio floor blends smoothly into the background
    const ac = document.createElement('canvas');
    ac.width = 256; ac.height = 256;
    const actx = ac.getContext('2d');
    const g = actx.createRadialGradient(128, 128, 28, 128, 128, 126);
    g.addColorStop(0, 'rgba(255,255,255,1)');
    g.addColorStop(0.68, 'rgba(255,255,255,0.92)');
    g.addColorStop(1, 'rgba(255,255,255,0)');
    actx.fillStyle = g;
    actx.fillRect(0, 0, 256, 256);
    const alphaMap = new T.CanvasTexture(ac);
    mat = new T.MeshBasicMaterial({
      map: tex, alphaMap, transparent: true, opacity, depthWrite: false, fog: false,
    });
  } else {
    mat = new T.MeshBasicMaterial({
      color: colorB, transparent: true, opacity: opacity * 0.5, depthWrite: false, fog: false,
    });
  }
  const m = new T.Mesh(new T.PlaneGeometry(radius * 4.2, radius * 4.2), mat);
  m.rotation.x = -Math.PI / 2;
  m.castShadow = false;
  m.receiveShadow = false;
  m.renderOrder = -3;
  m.userData.helper = true;
  m.userData.ignoreFit = true;
  return m;
}

export function pulseEmissive(target, colorOrRole = 'danger', t = 0, opts = {}) {
  const { speed = 2.2, min = 0.18, max = 0.78, tintMix = 0.42 } = opts;
  const hex = focusRoles[colorOrRole] ?? colorOrRole;
  const col = new T.Color(hex);
  const wave = 0.5 + 0.5 * Math.sin(t * speed * Math.PI * 2);
  const strength = T.MathUtils.lerp(min, max, wave);
  const apply = m => {
    if (!m.isMesh || !m.material) return;
    const mat = m.material;
    if (!m.userData._v8BaseColor && mat.color) m.userData._v8BaseColor = mat.color.clone();
    if (mat.color && m.userData._v8BaseColor) {
      mat.color.copy(m.userData._v8BaseColor).lerp(col, strength * tintMix);
    }
    if (mat.emissive) {
      mat.emissive.copy(col);
      mat.emissiveIntensity = strength;
    }
  };
  if (target.isMesh) apply(target);
  else target.traverse?.(apply);
  return strength;
}

export function floatingPin(parent, opts = {}) {
  const {
    pos = [0, 3, 0],
    anchor = [0, 1.5, 0],
    color = focusRoles.tension,
    scale = 0.45,
    bobAmp = 0.08,
    stemRadius = 0.018,
  } = opts;
  const grp = new T.Group();
  grp.userData.ignoreFit = true;
  grp.userData.helper = true;
  parent.add(grp);

  const a = vec(anchor), p = vec(pos);
  const mat = new T.MeshStandardMaterial({
    color, roughness: 0.24, metalness: 0.16, emissive: color, emissiveIntensity: 0.22,
  });
  const stemMat = new T.MeshStandardMaterial({
    color: '#334155', roughness: 0.4, metalness: 0.5, transparent: true, opacity: 0.72,
  });

  // Contact dot at target surface
  const dot = new T.Mesh(new T.SphereGeometry(scale * 0.18, 14, 12), mat);
  dot.position.copy(a);
  dot.castShadow = false;
  grp.add(dot);

  // Leader stem connecting surface anchor to floating pin tip
  const delta = p.clone().sub(a);
  const len = Math.max(0.05, delta.length());
  const stem = new T.Mesh(new T.CylinderGeometry(stemRadius, stemRadius, len, 10), stemMat);
  stem.position.copy(a).lerp(p, 0.5);
  stem.quaternion.setFromUnitVectors(Y, delta.clone().normalize());
  stem.castShadow = false;
  grp.add(stem);

  // Floating pin head well outside geometry
  const headGrp = new T.Group();
  headGrp.position.copy(p);
  const tip = new T.Mesh(new T.ConeGeometry(scale * 0.34, scale * 0.78, 18), mat);
  tip.rotation.x = Math.PI;
  tip.position.y = scale * 0.39;
  const ball = new T.Mesh(new T.SphereGeometry(scale * 0.42, 20, 16), mat);
  ball.position.y = scale * 0.96;
  const ring = new T.Mesh(new T.TorusGeometry(scale * 0.22, scale * 0.045, 10, 20), new T.MeshBasicMaterial({ color: '#ffffff' }));
  ring.position.set(0, scale * 0.96, scale * 0.36);
  headGrp.add(tip, ball, ring);
  headGrp.traverse(m => { m.castShadow = false; m.receiveShadow = false; m.userData.ignoreFit = true; });
  grp.add(headGrp);

  return {
    group: grp,
    update(t = 0) {
      headGrp.position.y = p.y + Math.sin(t * 2.6) * bobAmp;
    },
    anchor: () => headGrp.position.clone().add(new T.Vector3(0, scale * 1.45, 0)),
  };
}

export function offsetArcRibbon(parent, opts = {}) {
  const {
    center = [0, 0, 0],
    radius = 5.2,
    y = 3.0,
    startAngle = -0.35,
    endAngle = 2.1,
    width = 0.38,
    thickness = 0.08,
    color = focusRoles.danger,
    segments = 40,
  } = opts;
  const grp = new T.Group();
  grp.userData.ignoreFit = true;
  grp.userData.helper = true;
  parent.add(grp);

  const cx = center[0], cz = center[2];
  const mat = new T.MeshStandardMaterial({
    color, roughness: 0.30, metalness: 0.12, emissive: color, emissiveIntensity: 0.24, side: T.DoubleSide,
  });
  const pts = [];
  for (let i = 0; i <= segments; i++) {
    const a = T.MathUtils.lerp(startAngle, endAngle, i / segments);
    pts.push(new T.Vector3(cx + Math.cos(a) * radius, y, cz + Math.sin(a) * radius));
  }
  const curve = new T.CatmullRomCurve3(pts);
  const tube = new T.Mesh(new T.TubeGeometry(curve, segments, Math.max(thickness, width * 0.28), 10, false), mat);
  tube.castShadow = false; tube.receiveShadow = false;
  grp.add(tube);

  const head = new T.Mesh(new T.ConeGeometry(width * 0.62, width * 1.35, 16), mat);
  head.castShadow = false; head.receiveShadow = false;
  grp.add(head);

  const setPose = (progress = 1, t = 0) => {
    const p = T.MathUtils.clamp(progress, 0.02, 1);
    const totalIdx = tube.geometry.index ? tube.geometry.index.count : 0;
    if (totalIdx) tube.geometry.setDrawRange(0, Math.floor((totalIdx / 6) * p) * 6);
    const tipPos = curve.getPoint(p);
    const tan = curve.getTangent(p).normalize();
    head.position.copy(tipPos).addScaledVector(tan, width * 0.25);
    head.quaternion.setFromUnitVectors(Y, tan);
    head.visible = progress > 0.02;
    tube.visible = progress > 0.02;
    mat.emissiveIntensity = 0.18 + 0.16 * (0.5 + 0.5 * Math.sin(t * 3.0));
  };
  setPose(1, 0);
  return { group: grp, update: setPose };
}

export function build(root,n) {
  const m=()=>material(n.color??steel);
  switch(n.type) {
    case 'group':return {};
    case 'box': case 'slab': {
      const size=n.size??[3,.24,2], mat=n.finish?surfaceMaterial(n.finish,n.color):n.type==='slab'?concreteMaterial(n.color??concrete):m();
      const body=n.bevel?chamferBox(root,[0,0,0],size,mat,n.bevel):box(root,[0,0,0],size,mat);
      const set=fill(body,-size[1]/2);
      let progress=1;
      return {update:(_,__,t,state)=>{progress=unit(state.pour);set(progress);},
        anchors:n.type==='slab'?{top:()=>vec([0,size[1]*(progress-.5),0])}:undefined};
    }
    case 'pool':return pool(root,n);
    case 'stair':return stair(root,n);
    case 'bearing':return bearing(root,n);
    case 'formwork':return formwork(root,n);
    case 'glass_panel':return glassPanel(root,n);
    case 'arc_arrow':return arcArrow(root,n);
    case 'diagram':return diagram(root,n);
    case 'member': {const b=member(root,n.a,n.b,n,m(),n.deform);return {update:a=>b.update(a),anchors:{mid:a=>b.point(.5,a),start:a=>b.point(0,a),end:a=>b.point(1,a)}};}
    case 'building':return building(root,n);
    case 'truss':return truss(root,n,material(n.color??gold));
    case 'bracing':return bracing(root,n);
    case 'connection':return connection(root,n);
    case 'rebar_block':return rebarBlock(root,n);
    case 'arrow':return arrow(root,n);
    case 'flow':return flow(root,n);
    case 'dimension':return dimension(root,n);
    case 'wall':return wall(root,n);
    case 'column':return column(root,n);
    case 'site_prop':return siteProp(root,n);
    default:throw Error(`unknown node type ${n.type}`);
  }
}
// ============================================================================
// VE Technical v9 — Studio-Grade PBR Materials, True Architectural Geometry
// Builders, Collision-Free Elevated Flows, and Deterministic Auto-Framing
// ============================================================================

function makeV9Tex(kind, size = 256) {
  if (typeof document === 'undefined') return null;
  const key = `v9_${kind}_${size}`;
  if (texCache.has(key)) return texCache.get(key);
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = size;
  const c = canvas.getContext('2d');
  let seed = 41333 + kind.length * 9973;
  const rand = () => { seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0; return (seed >>> 8) / 16777216; };

  if (kind === 'concrete_arch_map' || kind === 'concrete_arch_bump') {
    const isBump = kind === 'concrete_arch_bump';
    const im = c.createImageData(size, size);
    for (let y = 0; y < size; y++) {
      const band = Math.sin((y / size) * Math.PI * 6) * 4;
      for (let x = 0; x < size; x++) {
        const i = (y * size + x) * 4;
        const fine = (rand() - 0.5) * 18;
        const micro = Math.sin(x * 0.08 + y * 0.05) * 3.5;
        if (isBump) {
          const v = Math.max(0, Math.min(255, Math.round(145 + fine * 1.4 + micro)));
          im.data[i] = im.data[i + 1] = im.data[i + 2] = v;
        } else {
          const base = 220 + band + micro + fine * 0.65;
          im.data[i] = Math.max(0, Math.min(255, Math.round(base + 3)));
          im.data[i + 1] = Math.max(0, Math.min(255, Math.round(base)));
          im.data[i + 2] = Math.max(0, Math.min(255, Math.round(base - 6)));
        }
        im.data[i + 3] = 255;
      }
    }
    c.putImageData(im, 0, 0);
    // Board-form architectural seams + subtle tie-cone dots
    c.strokeStyle = isBump ? 'rgba(65,65,65,0.55)' : 'rgba(135,130,122,0.28)';
    c.lineWidth = 1.5;
    for (let k = 1; k <= 3; k++) {
      const yy = (k * size) / 4;
      c.beginPath(); c.moveTo(0, yy); c.lineTo(size, yy); c.stroke();
    }
    c.beginPath(); c.moveTo(size * 0.5, 0); c.lineTo(size * 0.5, size); c.stroke();
    c.fillStyle = isBump ? 'rgba(45,45,45,0.65)' : 'rgba(128,123,115,0.34)';
    for (const py of [size * 0.125, size * 0.375, size * 0.625, size * 0.875]) {
      for (const px of [size * 0.25, size * 0.75]) {
        c.beginPath(); c.arc(px, py, 2.2, 0, Math.PI * 2); c.fill();
      }
    }
  } else if (kind === 'rebar_rib') {
    c.fillStyle = '#787878';
    c.fillRect(0, 0, size, size);
    c.strokeStyle = '#ececec';
    c.lineWidth = Math.max(3, size * 0.045);
    const step = size / 10;
    for (let y = -size; y < size * 2; y += step) {
      c.beginPath(); c.moveTo(0, y); c.lineTo(size, y + size * 0.22); c.stroke();
    }
    // Longitudinal mill rib
    c.fillStyle = '#dcdcdc';
    c.fillRect(0, 0, size * 0.06, size);
    c.fillRect(size * 0.5, 0, size * 0.06, size);
  } else if (kind === 'brushed_steel') {
    const im = c.createImageData(size, size);
    for (let y = 0; y < size; y++) {
      const streak = (rand() - 0.5) * 26;
      for (let x = 0; x < size; x++) {
        const i = (y * size + x) * 4;
        const v = Math.max(0, Math.min(255, Math.round(188 + streak + (rand() - 0.5) * 8)));
        im.data[i] = im.data[i + 1] = im.data[i + 2] = v;
        im.data[i + 3] = 255;
      }
    }
    c.putImageData(im, 0, 0);
  } else if (kind === 'arch_wood') {
    c.fillStyle = '#b98856';
    c.fillRect(0, 0, size, size);
    for (let y = 0; y < size; y++) {
      const wave = Math.sin(y * 0.14) * 8 + (rand() - 0.5) * 14;
      c.fillStyle = `rgb(${Math.round(182 + wave)},${Math.round(132 + wave * 0.78)},${Math.round(84 + wave * 0.55)})`;
      c.fillRect(0, y, size, 1);
    }
    c.strokeStyle = 'rgba(72,44,20,0.28)';
    c.lineWidth = 1.5;
    for (let k = 1; k < 4; k++) {
      const yy = (k * size) / 4;
      c.beginPath(); c.moveTo(0, yy); c.lineTo(size, yy); c.stroke();
    }
  }

  const t = new T.CanvasTexture(canvas);
  t.wrapS = t.wrapT = T.RepeatWrapping;
  if (kind === 'concrete_arch_map' || kind === 'arch_wood') t.colorSpace = T.SRGBColorSpace;
  texCache.set(key, t);
  return t;
}

export function archConcreteMaterial(color = '#ded9cf', rx = 2, ry = 2) {
  const map = repeatTex(makeV9Tex('concrete_arch_map', 256), rx, ry);
  const bump = repeatTex(makeV9Tex('concrete_arch_bump', 256), rx, ry);
  return new T.MeshStandardMaterial({
    color,
    map,
    bumpMap: bump,
    bumpScale: 0.02,
    roughnessMap: bump,
    roughness: 0.88,
    metalness: 0.02,
    envMapIntensity: 0.65,
  });
}

export function rebarSteelMaterial(color = '#55606c') {
  const rib = repeatTex(makeV9Tex('rebar_rib', 128), 1, 6);
  return new T.MeshStandardMaterial({
    color,
    bumpMap: rib,
    bumpScale: 0.028,
    roughness: 0.34,
    metalness: 0.84,
    envMapIntensity: 1.25,
  });
}

export function brushedSteelMaterial(color = '#3b4856', opts = {}) {
  const grain = repeatTex(makeV9Tex('brushed_steel', 128), 2, 2);
  return new T.MeshStandardMaterial({
    color,
    bumpMap: grain,
    bumpScale: 0.012,
    roughnessMap: grain,
    roughness: 0.32,
    metalness: 0.82,
    envMapIntensity: 1.35,
    ...opts,
  });
}

export function archWoodMaterial(color = '#d2a16e', rx = 2, ry = 2) {
  const map = repeatTex(makeV9Tex('arch_wood', 256), rx, ry);
  return new T.MeshStandardMaterial({
    color,
    map,
    bumpMap: map,
    bumpScale: 0.014,
    roughness: 0.62,
    metalness: 0.04,
    envMapIntensity: 0.72,
  });
}

export function archGlassMaterial(opts = {}) {
  const { color = '#c4e0ee', opacity = 0.32 } = opts;
  const mat = glazing(opacity);
  mat.color.set(color);
  mat.roughness = 0.09;
  mat.metalness = 0.18;
  mat.envMapIntensity = 1.65;
  return mat;
}

/**
 * True cylindrical deformed steel rebar cage with rounded closed TubeGeometry stirrups.
 * Never uses BoxGeometry for rebar!
 */
export function rebarCage(parent, opts = {}) {
  const {
    length = 4.0,
    width = 0.36,
    height = 0.48,
    topBars = 3,
    bottomBars = 3,
    barRadius = 0.024,
    stirrupCount = 12,
    stirrupRadius = 0.014,
    diagonals = false,
    color = '#586472',
    stirrupColor = '#475361',
  } = opts;
  const grp = new T.Group();
  grp.name = 'rebarCage';
  parent.add(grp);

  const barMat = rebarSteelMaterial(color);
  const stirMat = brushedSteelMaterial(stirrupColor, { roughness: 0.36, metalness: 0.80 });
  const barGeo = new T.CylinderGeometry(barRadius, barRadius, length, 10);
  barGeo.rotateZ(Math.PI / 2);

  const hw = Math.max(0.06, width / 2 - barRadius * 1.4);
  const hh = Math.max(0.06, height / 2 - barRadius * 1.4);
  const bars = [];

  const addRow = (count, y) => {
    for (let i = 0; i < count; i++) {
      const z = count === 1 ? 0 : T.MathUtils.lerp(-hw, hw, i / (count - 1));
      const m = new T.Mesh(barGeo, barMat);
      m.position.set(0, y, z);
      m.castShadow = true;
      m.receiveShadow = true;
      grp.add(m);
      bars.push(m);
    }
  };
  addRow(topBars, hh);
  addRow(bottomBars, -hh);

  // Rounded closed stirrup loop via CatmullRomCurve3 + TubeGeometry
  const r = Math.min(0.04, hw * 0.35, hh * 0.35);
  const loopPts = [
    new T.Vector3(0, -hh - barRadius, -hw - barRadius + r),
    new T.Vector3(0, -hh - barRadius, hw + barRadius - r),
    new T.Vector3(0, -hh - barRadius + r, hw + barRadius),
    new T.Vector3(0, hh + barRadius - r, hw + barRadius),
    new T.Vector3(0, hh + barRadius, hw + barRadius - r),
    new T.Vector3(0, hh + barRadius, -hw - barRadius + r),
    new T.Vector3(0, hh + barRadius - r, -hw - barRadius),
    new T.Vector3(0, -hh - barRadius + r, -hw - barRadius),
  ];
  const stirCurve = new T.CatmullRomCurve3(loopPts, true, 'catmullrom', 0.25);
  const stirGeo = new T.TubeGeometry(stirCurve, 28, stirrupRadius, 8, true);

  const stirrups = [];
  for (let i = 0; i < stirrupCount; i++) {
    const x = stirrupCount === 1 ? 0 : T.MathUtils.lerp(-length / 2 + 0.14, length / 2 - 0.14, i / (stirrupCount - 1));
    const m = new T.Mesh(stirGeo, stirMat);
    m.position.x = x;
    m.castShadow = true;
    grp.add(m);
    stirrups.push(m);
  }

  const diagMeshes = [];
  if (diagonals) {
    const diagMat = rebarSteelMaterial('#735f4d');
    const a1 = new T.Vector3(-length * 0.44, -hh, -hw * 0.65);
    const b1 = new T.Vector3(length * 0.44, hh, hw * 0.65);
    const a2 = new T.Vector3(-length * 0.44, -hh, hw * 0.65);
    const b2 = new T.Vector3(length * 0.44, hh, -hw * 0.65);
    for (const [p0, p1] of [[a1, b1], [a2, b2]]) {
      const d = p1.clone().sub(p0);
      const g = new T.CylinderGeometry(barRadius * 0.92, barRadius * 0.92, d.length(), 10);
      const m = new T.Mesh(g, diagMat);
      m.position.copy(p0).lerp(p1, 0.5);
      m.quaternion.setFromUnitVectors(Y, d.normalize());
      m.castShadow = true;
      grp.add(m);
      diagMeshes.push(m);
    }
  }

  const update = (progress = 1, t = 0, focusHex = null, focusStrength = 0) => {
    const p = T.MathUtils.clamp(progress, 0, 1);
    const barP = T.MathUtils.clamp(p * 1.4, 0.001, 1);
    for (const m of bars) {
      m.scale.x = barP;
      m.visible = p > 0.01;
    }
    stirrups.forEach((m, idx) => {
      const thresh = 0.15 + (idx / Math.max(1, stirrups.length)) * 0.72;
      m.visible = p >= thresh;
    });
    for (const m of diagMeshes) m.visible = p > 0.55;
    if (focusHex && focusStrength > 0) {
      const col = new T.Color(focusHex);
      const wave = 0.5 + 0.5 * Math.sin(t * 2.4 * Math.PI * 2);
      const em = focusStrength * (0.28 + 0.52 * wave);
      barMat.emissive.copy(col); barMat.emissiveIntensity = em;
      stirMat.emissive.copy(col); stirMat.emissiveIntensity = em * 0.65;
    } else {
      barMat.emissiveIntensity = 0;
      stirMat.emissiveIntensity = 0;
    }
  };
  return { group: grp, bars, stirrups, update };
}

/**
 * Bolted steel column strengthening jacket: 4 corner L-angles + horizontal batten plates + hex bolts.
 */
export function steelJacket(parent, opts = {}) {
  const {
    width = 0.56,
    depth = 0.56,
    height = 3.0,
    angleSize = 0.10,
    angleThick = 0.022,
    strapCount = 6,
    strapHeight = 0.09,
    strapThick = 0.018,
    boltRadius = 0.014,
    color = '#3b4a59',
    boltColor = '#c2ccd6',
  } = opts;
  const grp = new T.Group();
  grp.name = 'steelJacket';
  parent.add(grp);

  const steelMat = brushedSteelMaterial(color);
  const boltMat = brushedSteelMaterial(boltColor, { roughness: 0.24, metalness: 0.90 });
  const hw = width / 2 + 0.012, hd = depth / 2 + 0.012;

  // 4 corner L-angles (two perpendicular flange plates per corner for crisp silhouette)
  const cornerPieces = [];
  for (const sx of [-1, 1]) {
    for (const sz of [-1, 1]) {
      const cg = new T.Group();
      const fx = new T.Mesh(new T.BoxGeometry(angleSize, height, angleThick), steelMat);
      fx.position.set(sx * (hw - angleSize / 2 + angleThick * 0.5), 0, sz * (hd + angleThick * 0.5));
      const fz = new T.Mesh(new T.BoxGeometry(angleThick, height, angleSize), steelMat);
      fz.position.set(sx * (hw + angleThick * 0.5), 0, sz * (hd - angleSize / 2 + angleThick * 0.5));
      fx.castShadow = fz.castShadow = true;
      cg.add(fx, fz);
      grp.add(cg);
      cornerPieces.push(cg);
    }
  }

  // Horizontal batten straps + hex bolt arrays on all 4 faces
  const boltGeoX = new T.CylinderGeometry(boltRadius, boltRadius, 0.032, 6);
  boltGeoX.rotateZ(Math.PI / 2);
  const boltGeoZ = new T.CylinderGeometry(boltRadius, boltRadius, 0.032, 6);
  boltGeoZ.rotateX(Math.PI / 2);

  const straps = [];
  for (let i = 0; i < strapCount; i++) {
    const y = strapCount === 1 ? 0 : T.MathUtils.lerp(-height * 0.44, height * 0.44, i / (strapCount - 1));
    const sg = new T.Group();
    sg.position.y = y;
    const front = new T.Mesh(new T.BoxGeometry(width + angleThick * 2.4, strapHeight, strapThick), steelMat);
    front.position.z = hd + angleThick + strapThick * 0.45;
    const back = front.clone(); back.position.z = -front.position.z;
    const right = new T.Mesh(new T.BoxGeometry(strapThick, strapHeight, depth + angleThick * 2.4), steelMat);
    right.position.x = hw + angleThick + strapThick * 0.45;
    const left = right.clone(); left.position.x = -right.position.x;
    [front, back, right, left].forEach(m => { m.castShadow = true; sg.add(m); });

    // 2 hex bolts per corner on front/back & left/right straps
    for (const sx of [-1, 1]) {
      for (const sz of [-1, 1]) {
        const bz = new T.Mesh(boltGeoZ, boltMat);
        bz.position.set(sx * (hw - angleSize * 0.45), 0, sz * (hd + angleThick + strapThick + 0.008));
        const bx = new T.Mesh(boltGeoX, boltMat);
        bx.position.set(sx * (hw + angleThick + strapThick + 0.008), 0, sz * (hd - angleSize * 0.45));
        sg.add(bz, bx);
      }
    }
    grp.add(sg);
    straps.push(sg);
  }

  const update = (progress = 1, t = 0, focusHex = null, focusStrength = 0) => {
    const p = T.MathUtils.clamp(progress, 0, 1);
    const angleP = T.MathUtils.clamp(p * 1.45, 0.001, 1);
    for (const cg of cornerPieces) {
      cg.scale.y = angleP;
      cg.position.y = -height * 0.5 * (1 - angleP);
      cg.visible = p > 0.01;
    }
    straps.forEach((sg, idx) => {
      const thresh = 0.22 + (idx / Math.max(1, straps.length)) * 0.65;
      sg.visible = p >= thresh;
    });
    if (focusHex && focusStrength > 0) {
      const col = new T.Color(focusHex);
      const wave = 0.5 + 0.5 * Math.sin(t * 2.2 * Math.PI * 2);
      steelMat.emissive.copy(col);
      steelMat.emissiveIntensity = focusStrength * (0.20 + 0.45 * wave);
    } else {
      steelMat.emissiveIntensity = 0;
    }
  };
  return { group: grp, update };
}

/**
 * Collision-free elevated 3D load-flow spline with sculpted arrowheads guaranteed above surfaceY + clearance.
 */
export function elevatedFlow(parent, opts = {}) {
  const {
    points = [[0, 0, 0], [2, 0, 0]],
    surfaceY = null,
    clearance = 0.28,
    color = focusRoles.load,
    tubeRadius = 0.042,
    headCount = 4,
    headScale = 0.22,
    speed = 0.45,
    showStandoffs = true,
  } = opts;
  const grp = new T.Group();
  grp.userData.ignoreFit = true;
  grp.userData.helper = true;
  parent.add(grp);

  const lifted = points.map(([x, y, z]) => {
    const safeY = surfaceY !== null ? Math.max(y, surfaceY + clearance) : y;
    return new T.Vector3(x, safeY, z);
  });
  const curve = new T.CatmullRomCurve3(lifted);
  const railMat = new T.MeshStandardMaterial({
    color,
    roughness: 0.28,
    metalness: 0.14,
    emissive: color,
    emissiveIntensity: 0.28,
    transparent: true,
    opacity: 0.88,
  });
  const tube = new T.Mesh(new T.TubeGeometry(curve, 36, tubeRadius, 10, false), railMat);
  tube.castShadow = false;
  tube.receiveShadow = false;
  grp.add(tube);

  // Optional crisp standoff pins projecting down to surfaceY so 3D height is crystal clear
  if (showStandoffs && surfaceY !== null) {
    const pinMat = new T.MeshBasicMaterial({ color, transparent: true, opacity: 0.45 });
    for (const u of [0.05, 0.5, 0.95]) {
      const pt = curve.getPoint(u);
      const h = pt.y - surfaceY;
      if (h > 0.04) {
        const stem = new T.Mesh(new T.CylinderGeometry(0.01, 0.01, h, 8), pinMat);
        stem.position.set(pt.x, surfaceY + h * 0.5, pt.z);
        grp.add(stem);
      }
    }
  }

  const headMat = new T.MeshStandardMaterial({
    color,
    roughness: 0.20,
    metalness: 0.18,
    emissive: color,
    emissiveIntensity: 0.45,
  });
  const headGeo = new T.ConeGeometry(headScale * 0.52, headScale * 1.45, 14);
  const heads = [];
  for (let i = 0; i < headCount; i++) {
    const h = new T.Mesh(headGeo, headMat);
    h.castShadow = false;
    grp.add(h);
    heads.push(h);
  }

  const update = (progress = 1, t = 0) => {
    const p = T.MathUtils.clamp(progress, 0, 1);
    grp.visible = p > 0.02;
    const totalIdx = tube.geometry.index ? tube.geometry.index.count : 0;
    if (totalIdx) tube.geometry.setDrawRange(0, Math.floor((totalIdx / 6) * p) * 6);
    heads.forEach((h, idx) => {
      const u = ((idx / headCount) + t * speed) % 1;
      h.visible = u <= p && p > 0.05;
      if (!h.visible) return;
      const pos = curve.getPoint(u);
      const tan = curve.getTangent(u).normalize();
      h.position.copy(pos);
      h.quaternion.setFromUnitVectors(Y, tan);
    });
    headMat.emissiveIntensity = 0.36 + 0.24 * (0.5 + 0.5 * Math.sin(t * 4.5));
  };
  update(1, 0);
  return { group: grp, update };
}

/**
 * Architectural macro cutaway of slab-edge + aluminum U-channel head track + double glazing.
 * Supports animated 'rigid' (slab creep crushes glass with branching cracks) vs 'sliding' (deflection-head slip joint).
 */
export function glazingHeadDetail(parent, opts = {}) {
  const {
    width = 2.6,
    slabHeight = 0.44,
    slabDepth = 0.72,
    glassHeight = 1.65,
    mode = 'rigid',
  } = opts;
  const grp = new T.Group();
  grp.name = `glazingHead_${mode}`;
  parent.add(grp);

  const concMat = archConcreteMaterial('#dbd5cb', 2, 1);
  const alumMat = brushedSteelMaterial('#2f3842', { roughness: 0.28, metalness: 0.85 });
  const boltMat = brushedSteelMaterial('#c7d0d9', { roughness: 0.22, metalness: 0.92 });
  const rubberMat = new T.MeshStandardMaterial({ color: '#1b2026', roughness: 0.82, metalness: 0.05 });
  const foamMat = new T.MeshStandardMaterial({ color: '#e6b85c', roughness: 0.88, metalness: 0.02 });
  const glassFaceMat = archGlassMaterial({ color: '#bce0f0', opacity: 0.40 });
  const glassEdgeMat = new T.MeshStandardMaterial({ color: '#5fa4b8', roughness: 0.14, metalness: 0.25, transparent: true, opacity: 0.82 });

  // Moving upper assembly (concrete slab + bolted U-channel head track)
  const upper = new T.Group();
  grp.add(upper);

  const slab = chamferBox(upper, [0, slabHeight / 2 + 0.14, 0], [width, slabHeight, slabDepth], concMat, 0.022);
  slab.castShadow = slab.receiveShadow = true;

  // Aluminum head U-channel (deeper pocket in sliding mode)
  const pocketDepth = mode === 'sliding' ? 0.24 : 0.12;
  const chTop = new T.Mesh(new T.BoxGeometry(width * 0.94, 0.032, 0.24), alumMat);
  chTop.position.set(0, 0.14 - 0.016, 0);
  const chFront = new T.Mesh(new T.BoxGeometry(width * 0.94, pocketDepth, 0.026), alumMat);
  chFront.position.set(0, 0.14 - pocketDepth / 2, 0.107);
  const chBack = chFront.clone();
  chBack.position.z = -0.107;
  upper.add(chTop, chFront, chBack);

  // Anchor bolts into slab soffit
  for (const bx of [-width * 0.34, 0, width * 0.34]) {
    const bolt = new T.Mesh(new T.CylinderGeometry(0.022, 0.022, 0.14, 6), boltMat);
    bolt.position.set(bx, 0.17, 0);
    upper.add(bolt);
  }

  // Acoustic elastomeric gaskets inside U-channel
  const gFront = new T.Mesh(new T.BoxGeometry(width * 0.92, pocketDepth * 0.72, 0.016), rubberMat);
  gFront.position.set(0, 0.14 - pocketDepth * 0.56, 0.072);
  const gBack = gFront.clone(); gBack.position.z = -0.072;
  upper.add(gFront, gBack);

  // Compressible acoustic slip cushion in sliding mode
  const cushion = new T.Mesh(new T.BoxGeometry(width * 0.90, 0.095, 0.088), foamMat);
  cushion.position.set(0, 0.072, 0);
  cushion.visible = mode === 'sliding';
  upper.add(cushion);

  // Stationary lower glazing assembly (double-glazed laminated unit + aluminum mullions)
  const lower = new T.Group();
  grp.add(lower);
  const glassTopY = mode === 'sliding' ? 0.01 : 0.105;
  const gCenterY = glassTopY - glassHeight / 2;
  const paneFront = new T.Mesh(new T.BoxGeometry(width * 0.88, glassHeight, 0.022), glassFaceMat);
  paneFront.position.set(0, gCenterY, 0.028);
  const paneBack = new T.Mesh(new T.BoxGeometry(width * 0.88, glassHeight, 0.022), glassFaceMat);
  paneBack.position.set(0, gCenterY, -0.028);
  const spacerTop = new T.Mesh(new T.BoxGeometry(width * 0.88, 0.024, 0.076), glassEdgeMat);
  spacerTop.position.set(0, glassTopY - 0.012, 0);
  const leftMullion = new T.Mesh(new T.BoxGeometry(0.09, glassHeight + 0.05, 0.16), alumMat);
  leftMullion.position.set(-width * 0.45, gCenterY, 0);
  const rightMullion = leftMullion.clone(); rightMullion.position.x = width * 0.45;
  lower.add(paneFront, paneBack, spacerTop, leftMullion, rightMullion);

  // Organic multi-branch crack network (rigid mode only)
  const crackGroup = new T.Group();
  crackGroup.position.set(0, glassTopY - 0.02, 0.044);
  lower.add(crackGroup);
  const crackMat = new T.MeshBasicMaterial({ color: '#dc2626', transparent: true, opacity: 0.96 });
  const stressMat = new T.MeshBasicMaterial({ color: '#e11d48', transparent: true, opacity: 0.0, side: T.DoubleSide, depthWrite: false });
  const stressHalo = new T.Mesh(new T.CircleGeometry(0.46, 28), stressMat);
  stressHalo.position.set(0, -0.08, -0.002);
  crackGroup.add(stressHalo);

  const crackSegs = [];
  const branches = [
    [[0, 0], [-0.14, -0.18], [-0.36, -0.44], [-0.58, -0.78]],
    [[0, 0], [0.16, -0.22], [0.38, -0.52], [0.64, -0.84]],
    [[0, 0], [-0.04, -0.28], [0.08, -0.62], [-0.06, -0.96]],
    [[-0.14, -0.18], [-0.42, -0.26], [-0.72, -0.42]],
    [[0.16, -0.22], [0.46, -0.28], [0.76, -0.48]],
    [[-0.36, -0.44], [-0.22, -0.72], [-0.34, -1.04]],
    [[0.38, -0.52], [0.24, -0.82], [0.36, -1.08]],
  ];
  branches.forEach((pts, bi) => {
    for (let i = 0; i < pts.length - 1; i++) {
      const a = new T.Vector3(pts[i][0], pts[i][1], 0);
      const b = new T.Vector3(pts[i + 1][0], pts[i + 1][1], 0);
      const d = b.clone().sub(a);
      const seg = new T.Mesh(new T.BoxGeometry(0.020, d.length(), 0.008), crackMat);
      seg.position.copy(a).lerp(b, 0.5);
      seg.quaternion.setFromUnitVectors(Y, d.normalize());
      seg.visible = false;
      crackGroup.add(seg);
      crackSegs.push({ seg, thresh: 0.25 + (i / pts.length) * 0.52 + (bi % 3) * 0.05 });
    }
  });

  // Status indicator bar (crimson pinch in rigid mode vs calm emerald in sliding mode)
  const statusMat = new T.MeshStandardMaterial({
    color: mode === 'sliding' ? focusRoles.solution : focusRoles.danger,
    emissive: mode === 'sliding' ? focusRoles.solution : focusRoles.danger,
    emissiveIntensity: 0.4,
    roughness: 0.3,
  });
  const indicator = new T.Mesh(new T.BoxGeometry(width * 0.88, 0.022, 0.024), statusMat);
  indicator.position.set(0, 0.14 - pocketDepth - 0.018, 0.112);
  upper.add(indicator);

  const update = (creep = 0, t = 0) => {
    const c = T.MathUtils.clamp(creep, 0, 1);
    const drop = c * 0.085;
    upper.position.y = -drop;
    if (mode === 'sliding') {
      cushion.scale.y = Math.max(0.28, 1 - c * 0.65);
      cushion.position.y = 0.072 - (1 - cushion.scale.y) * 0.04;
      crackGroup.visible = false;
      statusMat.emissiveIntensity = 0.32 + 0.18 * (0.5 + 0.5 * Math.sin(t * 3.0));
    } else {
      crackGroup.visible = c > 0.20;
      crackSegs.forEach(({ seg, thresh }) => { seg.visible = c >= thresh; });
      stressMat.opacity = c > 0.20 ? Math.min(0.42, (c - 0.20) * 0.55) * (0.75 + 0.25 * Math.sin(t * 7.0)) : 0;
      statusMat.emissiveIntensity = c > 0.18 ? 0.55 + 0.45 * (0.5 + 0.5 * Math.sin(t * 8.0)) : 0.25;
    }
  };
  update(0, 0);
  return {
    group: grp,
    anchors: {
      joint: () => new T.Vector3(0, 0.06, 0.14),
      impact: () => new T.Vector3(0, glassTopY - 0.12, 0.08),
    },
    update,
  };
}

/**
 * Unmistakable semantic highlight + ghost-dissolve rig for narrated structural elements (e.g. corner column).
 */
export function cornerHighlightRig(parent, opts = {}) {
  const {
    size = [0.52, 3.0, 0.52],
    pos = [0, 1.5, 0],
    color = focusRoles.danger,
  } = opts;
  const grp = new T.Group();
  grp.position.fromArray(pos);
  grp.userData.ignoreFit = true;
  parent.add(grp);

  const edgeGeo = new T.EdgesGeometry(new T.BoxGeometry(size[0] + 0.06, size[1] + 0.04, size[2] + 0.06));
  const lineMat = new T.LineBasicMaterial({ color, transparent: true, opacity: 0.95 });
  const cage = new T.LineSegments(edgeGeo, lineMat);
  grp.add(cage);

  const haloMat = new T.MeshBasicMaterial({
    color,
    transparent: true,
    opacity: 0.22,
    depthWrite: false,
    side: T.DoubleSide,
  });
  const halo = new T.Mesh(new T.BoxGeometry(size[0] + 0.05, size[1] + 0.03, size[2] + 0.05), haloMat);
  halo.castShadow = false;
  grp.add(halo);

  const update = (strength = 1, t = 0, speed = 3.2) => {
    const s = T.MathUtils.clamp(strength, 0, 1);
    grp.visible = s > 0.02;
    if (!grp.visible) return;
    const wave = 0.5 + 0.5 * Math.sin(t * speed * Math.PI * 2);
    lineMat.opacity = s * (0.45 + 0.55 * wave);
    haloMat.opacity = s * (0.10 + 0.24 * wave);
  };
  return { group: grp, update };
}

/**
 * Deterministic 9:16 auto-framing camera helper from any Object3D, array of Object3Ds, or Box3.
 * Guarantees narrated hero elements sit 100% inside the safe zone with zero edge cropping.
 */
export function frameBox(camera, targetOrBox, opts = {}) {
  const {
    azimuth = 32,
    elevation = 16,
    fov = 30,
    padding = [0.08, 0.18, 0.08, 0.22],
    zoom = 1.0,
    offset = [0, 0, 0],
  } = opts;
  const box = new T.Box3();
  if (targetOrBox?.isBox3) {
    box.copy(targetOrBox);
  } else {
    const list = Array.isArray(targetOrBox) ? targetOrBox : [targetOrBox];
    for (const obj of list) {
      if (!obj) continue;
      obj.updateMatrixWorld(true);
      box.expandByObject(obj);
    }
  }
  if (box.isEmpty()) return;
  const a = T.MathUtils.degToRad(azimuth);
  const e = T.MathUtils.degToRad(elevation);
  const n = new T.Vector3(Math.sin(a) * Math.cos(e), Math.sin(e), Math.cos(a) * Math.cos(e));
  const right = new T.Vector3().crossVectors(new T.Vector3(0, 1, 0), n).normalize();
  const up = new T.Vector3().crossVectors(n, right);
  const c = box.getCenter(new T.Vector3()).add(new T.Vector3(...offset));
  const ty = Math.tan(T.MathUtils.degToRad(fov / 2));
  const tx = ty * camera.aspect;
  const [l, tPad, r, b] = padding;
  const halfX = (1 - l - r) * tx;
  const halfY = (1 - tPad - b) * ty;
  const cx = (l - r) * tx;
  const cy = (b - tPad) * ty;
  let d = 0.2;
  for (const x of [box.min.x, box.max.x]) {
    for (const y of [box.min.y, box.max.y]) {
      for (const z of [box.min.z, box.max.z]) {
        const v = new T.Vector3(x, y, z).sub(c);
        const vz = v.dot(n);
        d = Math.max(
          d,
          vz + Math.abs(v.dot(right) + cx * vz) / halfX,
          vz + Math.abs(v.dot(up) + cy * vz) / halfY,
          vz + camera.near * 2
        );
      }
    }
  }
  d = (d * 1.03) / Math.max(0.35, zoom);
  camera.position.copy(c).addScaledVector(n, d).addScaledVector(right, -cx * d).addScaledVector(up, -cy * d);
  camera.lookAt(camera.position.clone().sub(n));
  camera.fov = fov;
  camera.far = Math.max(260, d + box.getSize(new T.Vector3()).length() * 3);
  camera.updateProjectionMatrix();
  camera.updateMatrixWorld();
}
