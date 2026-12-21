import test from 'node:test';
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {createInterface} from 'node:readline';
import * as T from 'three';
import {arrow, bracing, connection, deformShape, glazing, member, material, profileGeometry, truss, vec} from './kit.mjs';
import {buildShot, project, sample, validate, fitCamera} from './scene.mjs';

const camera={position:[[0,[0,2,10]],[1,[2,2,10],'smoother']],target:[[0,[0,2,0]]],fov:[[0,42],[1,40]]};
const scene=(nodes=[],extra={})=>({id:'test',t:0,camera,nodes,...extra});
const near=(x,y)=>assert.ok(Math.abs(x-y)<1e-5,`${x} != ${y}`);

test('keyframe easing, step boundaries and strict validation',()=>{
  assert.deepEqual(sample([[0,[0,2]],[4,[4,6],'linear']],2),[2,4]);
  assert.equal(sample([[0,42],[1,12,'step']],.999999),42);
  assert.equal(sample([[0,42],[1,12,'step']],1),12);
  assert.throws(()=>validate({version:1,shots:[scene([{id:'typo',type:'arrow',lenght:2}])]}),/unknown key/);
  assert.throws(()=>validate({version:1,shots:[scene([],{camera:{...camera,fov:[[1,30],[0,30]]}})]}),/unordered/);
  assert.throws(()=>validate({version:1,shots:[scene([{id:'b',type:'box',size:[1,1,-1]}])]}),/invalid/);
});
test('profile meshes include hollow HSS and parameterized channels',()=>{
  const profiles=['solid','hss','i','channel','angle'].map(profile=>profileGeometry({profile,width:.6,depth:.35,wall:.04}));
  const pos=profiles.map(g=>(g.computeBoundingBox(),g.attributes.position.count));
  assert.ok(pos[1]>pos[0]); assert.equal(new Set(pos).size,5);
  profiles.forEach(g=>{near(g.boundingBox.max.x,.3);near(g.boundingBox.max.y,.175);near(g.boundingBox.max.z,1);});
});
test('deformable sections return to rest; truss web endpoints follow the chord',()=>{
  const root=new T.Group(), opt={profile:'hss',width:.18};
  const beam=member(root,[-2,0,0],[2,0,0],opt,material('#ffcc60'),{kind:'flexure'});
  const snapshot=()=>Array.from(beam.m.geometry.attributes.position.array);
  const rest=snapshot();beam.update(.61);near(beam.point(.5,.61).y,-.61);
  near(beam.point(1,.61).y,0);assert.notDeepEqual(snapshot(),rest);beam.update(0);assert.deepEqual(snapshot(),rest);
  for(const pattern of ['warren','pratt','howe']) {
    const g=new T.Group(), b=truss(g,{pattern,panels:4,deform:{kind:'buckling'}},material('#ddaa44'));
    assert.equal(g.children.length,12-(pattern==='warren'?0:1));
    b.update(.8);near(b.anchors.top(.8).z,.8);
    const end=g.children[5].localToWorld(vec([0,0,1]));assert.ok(end.z>0);
    b.update(0);near(g.children[5].localToWorld(vec([0,0,1])).z,0);
  }
});
test('arrows, bracing assembly and hardware clamps are replayable',()=>{
  const g=new T.Group(), a=arrow(g,{role:'uplift',direction:[1,0,0],length:2,pulse:.1,frequency:1});
  a.update(0,1,.25);near(g.localToWorld(vec([0,2.2,0])).x,2.2);
  near(g.children[1].position.y+g.children[1].scale.y/2,2.2);
  a.update(0,0,0);assert.ok(g.children.every(m=>!m.visible));
  const t=bracing(new T.Group(),{panels:3});
  t.update(0,.18);assert.equal(t.members.filter(m=>m.visible).length,2);
  t.update(0,1);assert.equal(t.members.filter(m=>m.visible).length,7);
  t.update(0,0);assert.equal(t.members.filter(m=>m.visible).length,0);
  const root=new T.Group(), base=connection(root,{});
  base.update(.2,0);near(base.anchors.gap(.2).y-base.anchors.foundation().y,.2);
  const groups=root.children.filter(m=>m.isGroup), lifted=groups[0].position.y;
  base.update(0,1);near(lifted-groups[0].position.y,.2);
  near(groups[1].position.y,groups[0].position.y+.13);
  near(base.anchors.bolt(0,0).y-base.anchors.bolt(0,1).y,.20);
});
test('story X-rays isolate shared materials and keep opaque depth',()=>{
  const cfg=scene([{id:'tower',type:'building',stories:2}],{tracks:{'tower.facade-1':{opacity:[[0,1],[1,.3],[2,0]]}}});
  validate({version:1,shots:[cfg]});
  const b=buildShot(cfg,9/16);b.set(1);
  const skins=b.nodes.get('tower').root.children[2].children;
  const a=skins[0].children[0].children[1].material,z=skins[1].children[0].children[1].material;
  near(a.opacity,1);near(z.opacity,.3);assert.equal(a.depthWrite,true);assert.equal(z.depthWrite,false);
  b.set(2);assert.equal(skins[1].visible,false);assert.equal(skins[0].visible,true);
  b.set(0);near(z.opacity,1);assert.equal(z.depthWrite,true);
});
test('projection honors camera, group hierarchy and deforming member anchors',()=>{
  const cfg=scene([{id:'g',type:'group',position:[1,2,0]},{id:'beam',type:'member',parent:'g',a:[-1,0,0],b:[1,0,0],deform:{kind:'flexure'}}],
    {anchors:{center:{point:[0,2,0]},behind:{point:[0,2,20]}},tracks:{beam:{value:[[0,0],[1,.5]]}}});
  const r=buildShot(cfg,9/16), at=t=>{r.set(t);return project(r.anchors.get('beam.mid')(),r.camera,360,640);};
  const a=at(0),b=at(1);assert.ok(b.y>a.y);assert.deepEqual(at(0),a);
  assert.deepEqual(project(r.anchors.get('center')(),r.camera,360,640),{x:180,y:320,visible:true});
  assert.equal(project(r.anchors.get('behind')(),r.camera,360,640).visible,false);
});
test('custom scene hook can create animated Three.js meshes and named anchors',()=>{
  const cfg=scene([{id:'custom',type:'script',params:{r:.3}}]);
  const plugin={build(root,n,{THREE,kit}){
    const m=kit.mesh(root,new THREE.SphereGeometry(n.params.r),kit.material('#aa33aa'));
    return {update:(_a,_b,t)=>{m.position.y=t;},anchors:{center:()=>m.position.clone()}};
  }};
  const r=buildShot(cfg,9/16,512,plugin);r.set(.4);near(r.anchors.get('custom.center')().y,.4);
});
test('actual SwiftShader pixels are identical after out-of-order shots', {timeout:45000},async ()=>{
  const tool=spawn(process.execPath,[fileURLToPath(new URL('./worker.mjs',import.meta.url))],{stdio:['pipe','pipe','inherit']});
  const lines=createInterface({input:tool.stdout})[Symbol.asyncIterator]();
  const send=async o=>{tool.stdin.write(JSON.stringify(o)+'\n');const l=await lines.next();assert.ok(!l.done);
    const r=JSON.parse(l.value);assert.ok(!r.error,r.error);return r;};
  try {
    const s=scene([{id:'box',type:'box',size:[2,2,2],position:[0,2,0],color:'#de9432'}],
      {tracks:{box:{position:[[0,[0,2,0]],[1,[1,2,0]]]}}});
    const shots=[s,{...s,id:'cut',t:1.2,nodes:[{id:'other',type:'connection'}],tracks:{}},
      {...s,id:'no-ibl',t:2,studio:{ibl:0}}];
    const init=await send({cmd:'init',config:{version:1,shots,shadowSize:256},w:144,h:256});assert.match(init.backend,/swiftshader/i);
    const a=await send({cmd:'render',t:.15}),b=await send({cmd:'render',t:.9}),c=await send({cmd:'render',t:1.3});
    assert.notEqual(a.image,b.image);assert.equal(c.id,'cut');assert.equal(a.anchors.box.visible,true);
    const noIBL=await send({cmd:'render',t:2.15});
    assert.notEqual(noIBL.image,a.image,'procedural environment changes actual material pixels');
    assert.deepEqual(await send({cmd:'render',t:.15}),a);
  } finally {
    tool.stdin.end();
    const exited=await new Promise(resolve=>tool.once('close',resolve));
    assert.equal(exited,0);
  }
});


test('bending boundary conditions and moving free-tip anchor',()=>{
  near(deformShape('simple_bending',0),0);near(deformShape('simple_bending',.5),1);near(deformShape('simple_bending',1),0);
  near(deformShape('cantilever_bending',0),0);near(deformShape('cantilever_bending',.5),.3125);
  near(deformShape('cantilever_bending',1),1);
  const r=buildShot(scene([{id:'beam',type:'member',a:[-2,2,0],b:[2,2,0],value:.6,deform:{kind:'cantilever_bending'}}]),9/16);
  r.set(.4);near(r.anchors.get('beam.end')().y,1.4);near(r.anchors.get('beam.start')().y,2);
});
test('portrait fit includes all eight corners of a tall box during orbit',()=>{
  const cam=new T.PerspectiveCamera(37,9/16,.025,260), box=new T.Box3(vec([-3,-.4,-2]),vec([4,16,2]));
  const pad=[.05,.22,.12,.25];
  for(const az of [-52,11,63]) {
    fitCamera(cam,box,az,24,37,pad);
    for(const x of [-3,4])for(const y of [-.4,16])for(const z of [-2,2]) {
      const p=project(vec([x,y,z]),cam,100,100);
      assert.ok(p.visible&&p.x>=5&&p.x<=88&&p.y>=22&&p.y<=75,JSON.stringify(p));
    }
  }
});
test('raycast distinguishes solid blockage, surface contact and transparent glazing',()=>{
  const s=scene([{id:'wall',type:'box',size:[4,4,1],position:[0,2,1]}],
    {anchors:{behind:{point:[0,2,0]},face:{point:[0,2,1.5]}},cards:[{anchor:'behind'},{anchor:'face'}]});
  const r=buildShot(s,9/16);r.set(0);
  const a=r.projectAnchors(360,640,0);
  assert.equal(a.behind.occluded,true);assert.equal(a.face.occluded,false);
  const ghost=buildShot({...s,nodes:[{...s.nodes[0],opacity:.3}]},9/16);ghost.set(0);
  assert.equal(ghost.projectAnchors(360,640,0).behind.occluded,false);
  const pane=glazing();near(pane.opacity,.34);assert.equal(pane.depthWrite,false);assert.equal(pane.transparent,true);
});
test('restraint arrow tip stays on the moving nut for any progress',()=>{
  const s=scene([{id:'base',type:'connection',value:.05,progress:.3},
    {id:'hold',type:'arrow',attach:'base.boltAxis',attachAt:'tip',direction:[0,-1,0],progress:.75,length:.8}],{});
  validate({version:2,shots:[s]});const r=buildShot(s,9/16); r.set(0);
  const tip=r.nodes.get('hold').root.localToWorld(vec([0,.6,0]));
  near(tip.distanceTo(r.anchors.get('base.boltAxis')()),0);
});
