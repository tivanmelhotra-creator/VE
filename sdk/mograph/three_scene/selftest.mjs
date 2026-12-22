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
  const a=meshes(skins[0]).find(m=>!m.userData.appearance.transparent).material,z=meshes(skins[1]).find(m=>!m.userData.appearance.transparent).material;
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

test('v3 kinetic easings, stress heatmap, peel-away and live 3D clipping planes',()=>{
  assert.ok(sample([[0,0],[1,1,'out_back']],.7)>1.0);
  near(sample([[0,0],[1,1,'in_out_cubic']],.5),.5);
  const cfg=scene([{id:'blk',type:'rebar_block',size:[2,1,2]}],{
    tracks:{
      'blk.concrete':{clipAxis:[0,0,-1],clipOffset:[[0,2],[1,0]],peel:[[0,0],[1,.5]]},
      'blk.rebar':{stress:[[0,0],[1,1]]}
    }
  });
  validate({version:3,shots:[cfg]});
  const r=buildShot(cfg,9/16); r.set(.5);
  const concMesh=r.nodes.get('blk').root.children[0].children[0];
  assert.ok(concMesh.material.clippingPlanes && concMesh.material.clippingPlanes.length===1);
  near(concMesh.material.clippingPlanes[0].constant,1);
  assert.ok(r.nodes.get('blk').root.children[0].position.z>0);
});
test('v3 flow load-path, stiffened plate girder, bottom-chord truss buckling and fit zoom',()=>{
  const cfg={
    id:'v3test',t:0,
    camera:{fit:{node:'g',azimuth:[[0,25],[2,45,'in_out_cubic']],elevation:16,zoom:[[0,1],[2,1.8,'out_cubic']],offset:[0,.5,0]}},
    nodes:[
      {id:'g',type:'group'},
      {id:'tr',type:'truss',parent:'g',span:5,height:1.2,panels:4,deformTarget:'bottom',deform:{kind:'buckling',axis:[0,0,1]}},
      {id:'pg',type:'member',parent:'g',a:[0,0,0],b:[4,0,0],profile:'i',width:.4,depth:.5,wall:.05,stiffeners:4,deform:{kind:'cantilever_bending'}},
      {id:'fl',type:'flow',points:[[-2,1.2,0],[0,1.2,0],[2,1.2,0]],count:6,role:'tension',speed:.5}
    ],
    tracks:{tr:{value:[[0,0],[1,.5]]},pg:{value:[[0,0],[1,.3]]},fl:{progress:[[0,0],[1,1]]}}
  };
  validate({version:3,shots:[cfg]});
  const r=buildShot(cfg,9/16);
  r.set(0); const d0=r.camera.position.length();
  r.set(2); const d2=r.camera.position.length();
  assert.ok(d2<d0,'camera.fit zoom moves camera closer');
  r.set(1);
  near(r.anchors.get('tr.bottom')().z,.5);
  near(r.anchors.get('tr.top')().z,0);
  assert.ok(r.nodes.get('pg').root.children.length>=6,'plate girder includes web stiffeners');
});

test('v4 architectural detail, pro chevron flow, 3D dimension bracket and cinematography shot presets', () => {
  const cfg = {
    version: 4,
    shots: [{
      id: 'arch', t: 0,
      studio: { preset: 'arch_editorial', grid: true },
      camera: { fit: { node: 'bld', preset: 'hero_establishing', azimuth: [[0, 32], [2, 16, 'in_out_cubic']] } },
      nodes: [
        { id: 'bld', type: 'building', span: 6, depth: 4.5, stories: 4, cantilever: 2.5, transfer: 2, detail: 'architectural', scaleFigure: true },
        { id: 'dim', type: 'dimension', a: [3, 4.8, 2.3], b: [5.5, 4.8, 2.3], offset: [0, .6, 0] },
        { id: 'vec', type: 'arrow', direction: [1, 0, 0], style: 'pro', role: 'tension', position: [0, 5, 2.5] },
        { id: 'chv', type: 'flow', style: 'chevron', rail: true, role: 'compression', points: [[0, 4.5, 2.4], [5, 4.5, 2.4]], count: 6 }
      ],
      tracks: {
        dim: { progress: [[0, 0], [1.5, 1, 'out_cubic']] },
        chv: { progress: [[0, 0], [1, 1]] }
      }
    }]
  };
  validate(cfg);
  const shot = buildShot(cfg.shots[0], 9/16);
  shot.set(0);
  assert.equal(shot.camera.fov, 28);
  assert.ok(shot.anchors.has('bld.cantileverTip'));
  assert.ok(shot.anchors.has('bld.roof'));
  assert.ok(shot.anchors.has('dim.mid'));
  assert.ok(shot.nodes.get('bld').root.children.length >= 3);
  shot.set(1.5);
  assert.ok(shot.anchors.get('dim.mid')().y > 5.0);
});

test('v5 architectural PBR finishes, masonry wall, RC column, and construction site_prop kit', () => {
  const cfg = {
    version: 5,
    shots: [{
      id: 'site', t: 0,
      studio: { preset: 'arch_editorial', grid: true },
      camera: { fit: { node: 'bld', preset: 'hero_establishing' } },
      nodes: [
        { id: 'bld', type: 'building', detail: 'architectural', scaleFigure: true, trees: true },
        { id: 'w1', type: 'wall', width: 4, height: 2.8, thickness: .24, finish: 'brick', rebar: true, position: [-5, 0, 0] },
        { id: 'c1', type: 'column', height: 3.4, width: .45, shape: 'round', finish: 'concrete', rebar: true, baseplate: true, position: [-3, 0, 2] },
        { id: 'cr', type: 'site_prop', kind: 'crane', height: 14, span: 10, position: [7, 0, -3] },
        { id: 'ex', type: 'site_prop', kind: 'excavator', position: [6, 0, 3] },
        { id: 'wk', type: 'site_prop', kind: 'worker', pose: 'shovel', position: [3, 0, 4] },
        { id: 'pit', type: 'site_prop', kind: 'excavation', size: [4, 1.2, 3], position: [0, -1, 6] }
      ],
      tracks: {
        cr: { value: [[0, 0], [2, 0.5]], progress: [[0, 0.2], [2, 0.8]] },
        ex: { value: [[0, 0], [2, 1]] },
        'w1.shell': { clipOffset: [[0, 2], [2, 0]], clipAxis: [-1, 0, 0] }
      }
    }]
  };
  validate(cfg);
  const shot = buildShot(cfg.shots[0], 9/16);
  shot.set(0);
  shot.set(1.5);
  assert.ok(shot.anchors.has('cr.hook'));
  assert.ok(shot.anchors.has('w1.face'));
  assert.ok(shot.anchors.has('c1.top'));
  assert.ok(shot.anchors.has('pit.bed'));
});

const orthoCam={ortho:true,position:[[0,[0,1,10]]],target:[[0,[0,1,0]]],orthoHeight:[[0,4]]};
const v6=(nodes,extra={})=>scene(nodes,{camera:orthoCam,...extra});
const shot6=(nodes,extra)=>{const def=v6(nodes,extra);validate({version:6,shots:[def]});return buildShot(def,9/16);};
const entry=(s,id)=>s.nodes.get(id).root;
const meshes=g=>{const result=[];g.traverse(o=>{if(o.isMesh)result.push(o);});return result;};

test('v6 rejects impossible vessel, stair and track inputs and validates orthographic schema',()=>{
  for(const [n,pattern] of [
    [{type:'pool',size:[2,1,1],thickness:.5},/shell limits/],
    [{type:'stair',size:[2,1,2],landing:1},/stair run/],
    [{type:'bearing',axis:[0,1,0]},/horizontal/],
    [{type:'diagram',a:[0,0,0],b:[0,0,0]},/distinct/],
    [{type:'arc_arrow',angle:0},/angle/],
    [{type:'glass_panel',crack:1.1},/crack/],
    [{type:'group',cladding:'terra'},/unknown/],
  ]) assert.throws(()=>shot6([{id:'n',...n}]),pattern);
  assert.throws(()=>shot6([{id:'n',type:'slab'}],{tracks:{n:{crack:[[0,0]]}}}),/unsupported/);
  assert.throws(()=>shot6([],{camera:{...orthoCam,fov:[[0,26]]}}),/orthographic/);
});

test('v6 orthographic fit and off-centre raycast keep geometry and anchors consistent',()=>{
  const size=[3,4,2], pad=[.05,.2,.13,.29];
  const r=shot6([{id:'n',type:'box',size}],{camera:{ortho:true,fit:{node:'n',preset:'axonometric',padding:pad}}});
  r.set(0);assert.equal(r.camera.isOrthographicCamera,true);
  for(const x of [-1.5,1.5])for(const y of [-2,2])for(const z of [-1,1]) {
    const p=project(vec([x,y,z]),r.camera,100,100);assert.ok(p.visible&&p.x>=5&&p.x<=87&&p.y>=20&&p.y<=71);
  }
  const blocker=shot6([{id:'b',type:'box',position:[.54,1,0],size:[.09,.4,1]}],{
    anchors:{behind:{point:[.54,1,-1]},beside:{point:[.42,1,-1]}},cards:[{anchor:'behind'},{anchor:'beside'}]});
  blocker.set(0);const xy=blocker.projectAnchors(360,640,0);
  assert.equal(xy.behind.occluded,true);assert.equal(xy.beside.occluded,false);
});

test('v6 concrete keeps its base and rest framing while pouring and curing all five builders',()=>{
  for(const n of [{type:'box',size:[1,2,1]}, {type:'slab'},{type:'column',shape:'round',rebar:true,baseplate:true},
    {type:'wall',finish:'concrete',rebar:true},{type:'stair',steps:7}]) {
    const r=shot6([{id:'n',...n,cure:0}],{camera:{ortho:true,fit:{node:'n'}}, tracks:{n:{pour:[[0,0],[1,.33],[2,1]],cure:[[0,0],[1,0],[2,1]]}}});
    const all=meshes(entry(r,'n')), concrete=all.filter(m=>m.userData.concretePour), other=all.filter(m=>!m.userData.concretePour);
    r.set(0);assert.ok(concrete.length>0&&concrete.every(m=>!m.visible));
    const frame=r.camera.projectionMatrix.clone();r.set(1);assert.ok(frame.equals(r.camera.projectionMatrix));
    assert.ok(concrete.some(m=>m.visible));assert.ok(other.every(m=>m.visible));assert.ok(concrete[0].material.color.g>concrete[0].material.color.r);
    const m=concrete.find(m=>m.visible), wetBottom=m.position.y-(m.userData.fitY-(n.type==='box'||n.type==='slab'?-m.userData.fitScaleY/2:0));
    const partialScale=m.scale.y;
    r.set(2);assert.ok(concrete.every(m=>m.visible)); assert.ok(m.scale.y>=partialScale);
    near(m.position.y,m.userData.fitY);near(m.material.roughness,m.userData.appearance.roughness);
    if(n.type==='column'||n.type==='wall') near(m.position.y*(partialScale/m.scale.y),wetBottom+m.userData.fitY);
    r.set(0);assert.ok(concrete.every(m=>!m.visible));
  }
});

test('v6 slab top stays on the fill surface and adjustable shoring keeps its feet planted',()=>{
  const r=shot6([{id:'slab',type:'slab',size:[2,.4,1]},
    {id:'forms',type:'formwork',mode:'slab',finish:'steel',shoreHeight:1.8}],{
    tracks:{slab:{pour:[[0,0],[1,1]]},forms:{value:[[0,0],[1,.17]]}}});
  const y=()=>r.anchors.get('slab.top')().y;
  r.set(0);near(y(),-.2);
  const props=entry(r,'forms').children.at(-1).children;
  const foot=props[1].position.y, head=props[5].position.y;
  r.set(.5);near(y(),0);
  r.set(1);near(y(),.2);near(props[1].position.y,foot);near(props[5].position.y,head+.17);
});

test('v6 water, bearing, forms, glazing and diagram sample posed geometry and moving anchors',()=>{
  const r=shot6([
    {id:'p',type:'pool',size:[3,1,2],thickness:.1,waterLevel:.5}, {id:'b',type:'bearing',axis:[0,0,1]},
    {id:'f',type:'formwork',mode:'column'}, {id:'g',type:'glass_panel'},
    {id:'a',type:'arc_arrow',angle:-Math.PI,radius:2}, {id:'d',type:'diagram',a:[-1,0,0],b:[1,0,0],height:1}],{
    tracks:{b:{value:[[0,0],[1,.3]]},f:{progress:[[0,0],[1,1]]},g:{value:[[0,0],[1,-.08]],crack:[[0,0],[1,1]]},
      a:{progress:[[0,0],[1,.5]]},d:{progress:[[0,0],[1,.5]],value:[[0,0],[1,.5]]}}});
  const at=id=>r.anchors.get(id)();r.set(0);
  const water=meshes(entry(r,'p')).find(m=>m.material.ior===1.333), slot=at('g.slot'), cracks=meshes(entry(r,'g')).filter(m=>m.userData.helper);
  near(at('p.surface').y,.55);assert.equal(water.material.transmission,.85);near(water.material.normalMap.offset.x,0);
  assert.ok(cracks.every(m=>!m.visible));assert.ok(entry(r,'f').children.every(g=>!g.visible));
  r.set(1);near(water.material.normalMap.offset.x,.11);near(at('b.plate').z,.3);near(at('g.slot').y,slot.y-.08);
  assert.ok(cracks.every(m=>m.visible));assert.ok(entry(r,'f').children.every(g=>g.visible));
  near(at('a.end').x,0);near(at('a.end').z,2);near(at('d.end').y,-1.5);near(at('d.peak').y,-1.5);
  r.set(0);near(at('g.slot').y,slot.y);near(at('b.plate').z,0);
});

test('v6 each facade preset builds premium components; eccentric sway leaves the base planted',()=>{
  for(const cladding of ['timber','terracotta','travertine','bronze']) {
    const r=shot6([{id:'b',type:'building',stories:3,cladding,cm:[-.7,.5],cr:[.7,-.5]}],{
      tracks:{b:{sway:[[0,[0,0]],[1,[.2,.1]]],torsion:[[0,0],[1,.28]]}}});
    const at=id=>r.anchors.get('b.'+id)();r.set(0);
    const mass=at('cm'),rigid=at('cr'), floor0=entry(r,'b').children[1].children.find(o=>o.isGroup);
    assert.ok(meshes(entry(r,'b')).some(m=>m.material.emissive?.getHexString()==='ffce89'||m.material.emissive?.r>.5));
    r.set(1);near(at('cr').x-rigid.x,.2);near(at('cr').z-rigid.z,.1);near(at('cm').distanceTo(at('cr')),mass.distanceTo(rigid));near(floor0.position.length(),0);
    assert.notDeepEqual(at('cm').toArray(),mass.clone().add(vec([.2,0,.1])).toArray());r.set(0);near(at('cm').distanceTo(mass),0);
  }
});

test('v6 SwiftShader sees every moving primitive and replays exact pixels across cuts', {timeout:60000},async()=>{
  const moving=[
    [{type:'box',size:[1,1,1],position:[0,1,0]},'pour',0,1],
    [{type:'column',height:1.8,position:[0,0,0]},'pour',0,1],
    [{type:'wall',height:1.6,width:1.4,finish:'concrete'},'pour',.2,1],
    [{type:'slab',size:[1,.5,1],position:[0,1,0]},'cure',0,1],
    [{type:'stair',size:[1,1,2]},'pour',0,1],
    [{type:'formwork',size:[1,.4,1],position:[0,1,0]},'progress',0,1],
    [{type:'bearing',position:[0,.6,0]},'value',-.2,.3],
    [{type:'glass_panel',size:[1.6,1.9,.07]},'crack',0,1],
    [{type:'arc_arrow',position:[0,1,0],axis:[0,0,1],radius:.7},'progress',0,1],
    [{type:'diagram',a:[-.8,1.4,0],b:[.8,1.4,0]},'progress',0,1],
    [{type:'building',cladding:'travertine',stories:2,story:1.28,span:1.7,depth:1.2,cantilever:0,trees:false},'torsion',0,.31],
    [{type:'pool',size:[1.75,.57,.85],position:[0,.9,0]},null],
  ];
  const shots=moving.map(([n,key,a,b],i)=>v6([{id:'n',...n}],{id:`v6-${i}`,t:i*2,
    camera:{...orthoCam,position:[[0,[2.3,2.6,7]]]},studio:{preset:'alabaster',radius:5},tracks:key?{n:{[key]:[[0,a],[1,b]]}}:{}}));
  const tool=spawn(process.execPath,[fileURLToPath(new URL('./worker.mjs',import.meta.url))],{stdio:['pipe','pipe','inherit']});
  const exited=new Promise(resolve=>tool.once('close',resolve));
  const lines=createInterface({input:tool.stdout})[Symbol.asyncIterator]();
  const send=async msg=>{tool.stdin.write(JSON.stringify(msg)+'\n');const line=await lines.next();assert.ok(!line.done);
    const value=JSON.parse(line.value);assert.ok(!value.error,value.error);return value;};
  try {
    const ready=await send({cmd:'init',config:{version:6,shots,shadowSize:256},w:144,h:256});assert.match(ready.backend,/swiftshader/i);
    const frames=[];
    for(const shot of shots) {
      const a=await send({cmd:'render',t:shot.t}),b=await send({cmd:'render',t:shot.t+1});
      assert.notEqual(a.image,b.image,`no visible animation in ${shot.id}`);frames.push(a);
    }
    for(const i of [11,7,4,0]) assert.deepEqual(await send({cmd:'render',t:shots[i].t}),frames[i]);
  } finally {tool.stdin.end();}
  assert.equal(await exited,0);
});

const shot7=(nodes,extra)=>{const def=v6(nodes,extra);validate({version:7,shots:[def]});return buildShot(def,9/16);};
const bounds=o=>new T.Box3().setFromObject(o,true);

test('v7 eccentric storey columns seat exactly on both slab planes; podium rides the skin',()=>{
  const story=2.1, count=4, cr=[.42,0,-.38], sway=[.53,0,-.31], yaw=.67;
  const s=shot7([{id:'b',type:'building',stories:count,story,cr:[cr[0],cr[2]],span:4,depth:3,cantilever:0,cladding:'timber',trees:false}],
    {tracks:{b:{torsion:[[0,0],[1,yaw]],sway:[[0,[0,0]],[1,[sway[0],sway[2]]]]}}});
  const root=entry(s,'b');s.set(0);
  const vertex=(mesh,i)=>mesh.localToWorld(new T.Vector3().fromBufferAttribute(mesh.geometry.attributes.position,i));
  const samples=Array.from({length:count},(_,f)=>{
    const post=meshes(root.getObjectByName(`posts-${f}-rig`))[0], pos=post.geometry.attributes.position;
    return Array.from({length:pos.count},(_,i)=>[post,i,vertex(post,i)]);
  });
  const pier=root.getObjectByName('stone-corner-pier'), canopy=root.getObjectByName('entrance-canopy');
  const high=Array.from({length:pier.geometry.attributes.position.count},(_,i)=>i)
    .reduce((a,b)=>vertex(pier,a).y>vertex(pier,b).y?a:b);
  const pi=vertex(pier,high), ca=vertex(canopy,0);
  assert.equal(pier.parent.name,'facade-0-rig');assert.equal(canopy.parent,pier.parent);
  s.set(1);
  const slabPose=(p,k)=>p.clone().sub(vec(cr)).applyAxisAngle(vec([0,1,0]),yaw*k/count).add(vec(cr)).addScaledVector(vec(sway),(k/count)**2);
  for(const [f,vs] of samples.entries()) {
    for(const k of [f,f+1]) {
      const plane=k*story+(k===f?.24:0);const onJoint=vs.filter(([, ,p])=>Math.abs(p.y-plane)<1e-6);
      assert.ok(onJoint.length>=4);
      for(const [post,i,p] of onJoint) {
        const rig=root.getObjectByName(`slab-${k}-rig`);
        near(vertex(post,i).distanceTo(rig.localToWorld(p.clone())),0);
        near(vertex(post,i).distanceTo(slabPose(p,k)),0);
      }
    }
  }
  assert.ok(vertex(pier,high).distanceTo(pi)>.01);assert.ok(vertex(canopy,0).distanceTo(ca)>.01);
  s.set(0);near(vertex(pier,high).distanceTo(pi),0);near(vertex(canopy,0).distanceTo(ca),0);
});

test('v7 builders replay absolute transforms with authored peel, clipping and local translation',()=>{
  const nodes=[{id:'b',type:'building',stories:2,cladding:'timber'}, {id:'g',type:'glass_panel'}, {id:'s',type:'bearing'}];
  const cfg={tracks:{b:{torsion:[[0,0],[1,.38]]},'b.facade-0':{peel:[[0,0],[1,.39]],clipOffset:[[0,2],[1,1]]},
    g:{value:[[0,0],[1,-.11]],crack:[[0,0],[1,1]]},'g.head':{position:[[0,[0,0,0]],[1,[.12,.22,0]]]},
    s:{value:[[0,0],[1,.27]]},'s.vectors':{position:[[0,[0,0,0]],[1,[.1,.2,0]]]}}};
  const r=shot7(nodes,cfg), all=nodes.flatMap(n=>meshes(entry(r,n.id)));
  const snap=t=>{r.set(t);return all.map(m=>[...m.matrixWorld.elements,m.material.clippingPlanes?.[0]?.constant,m.geometry.attributes.position.getX(0)]);};
  const sampleA=snap(.61);snap(1);snap(0);assert.deepEqual(snap(.61),sampleA);
  const opts={sway:[.4,-.22],torsion:.46};
  for(const id of ['b','g','s']) {
    const {update}=r.nodes.get(id);update(.21,1,1,{...opts,crack:1});r.s.updateMatrixWorld(true);
    const snapshot=meshes(entry(r,id)).map(m=>[...m.matrixWorld.elements,m.geometry.attributes.position.getX(0)]);
    for(let i=0;i<25;i++) update(.21,1,1,{...opts,crack:1});r.s.updateMatrixWorld(true);
    assert.deepEqual(meshes(entry(r,id)).map(m=>[...m.matrixWorld.elements,m.geometry.attributes.position.getX(0)]),snapshot);
  }
  r.set(1);near(r.anchors.get('g.slot')().y,2.2+.11-.065-.11+.22);
});

test('v7 stripping is opaque, separates plywood from concrete and leaves both permanent seats in contact',()=>{
  const r=shot7([{id:'s',type:'stair',size:[1.7,1.75,3.65],steps:8,landing:.61}],{tracks:{s:{progress:[[0,1],[1,0,'linear']]}}});
  const root=entry(r,'s');r.set(0);
  const shell=root.children[0].children, forms=root.children[2], support=root.getObjectByName('stair-support');
  const bank=root.getObjectByName('shore-bank'), soffit=root.getObjectByName('soffit-panels'), side=root.getObjectByName('right-forms');
  const floor=root.getObjectByName('foundation'), bearings=support.children.filter(m=>m.name==='landing-bearing');
  for(const [part,land] of [[bearings[0],shell[0]],[bearings[1],shell.at(-1)]]) {
    near(bounds(part).max.y,bounds(land).min.y);assert.ok(bounds(part).intersectsBox(bounds(land).expandByScalar(1e-7)));
  }
  for(const m of support.children.filter(m=>m.name==='bearing-column')) near(bounds(m).min.y,bounds(floor).max.y);
  near(bounds(side.children[0]).min.x-bounds(shell[1]).max.x,.010);
  near(bounds(shell[1]).min.y-bounds(soffit.children[0]).max.y,.010);
  const head=bank.children[4], headY=head.position.y;
  r.set(.20);assert.ok(head.position.y<headY);near(side.position.x,0);near(soffit.position.y,0);
  r.set(.62);assert.ok(side.position.x>.1);assert.ok(soffit.position.y<0);assert.ok(meshes(forms).every(m=>m.material.opacity===1));
  r.set(1);assert.ok(forms.children.every(g=>!g.visible));assert.ok(bearings.every(m=>m.visible));
  r.set(0);near(head.position.y,headY);
});

test('v7 layered glass fracture grows with bounded draw calls and remains on the front face',()=>{
  const s=shot7([{id:'g',type:'glass_panel',size:[2,2.2,.07]}],{tracks:{g:{crack:[[0,0],[1,1,'linear']]}}});
  const halo=entry(s,'g').getObjectByName('stress-halo'), silver=entry(s,'g').getObjectByName('fracture-specular');
  s.set(0);assert.ok(!halo.visible&&!silver.visible);
  s.set(.4);const partial=silver.geometry.drawRange.count;
  s.set(1);assert.ok(partial>0&&silver.geometry.drawRange.count>partial&&silver.geometry.drawRange.count>600);
  near(halo.geometry.attributes.position.getZ(0),.038);near(silver.geometry.attributes.position.getZ(0),.039);
  assert.ok(silver.material.opacity>halo.material.opacity);assert.equal(silver.material.depthWrite,false);
});

test('v7 site props have open three-dimensional lattice, layered crowns and moving hardware anchors',()=>{
  const r=shot7([{id:'c',type:'site_prop',kind:'crane'},{id:'e',type:'site_prop',kind:'excavator'},{id:'t',type:'site_prop',kind:'tree'}],{
    tracks:{c:{value:[[0,0],[1,.3]],progress:[[0,.2],[1,.8]]},e:{value:[[0,0],[1,.61]]}}});
  r.set(0);
  const c=entry(r,'c'),e=entry(r,'e'),t=entry(r,'t');
  assert.equal(t.getObjectByName('foliage-clusters').children.length,12);assert.equal(t.getObjectByName('curbed-planter').children.length,5);
  const mast=c.getObjectByName('four-sided-mast'), sides=mast.children.filter(o=>o.isGroup);
  assert.equal(sides.length,4);assert.ok(sides.every(g=>g.children.length>8));
  const jib=c.getObjectByName('triangular-main-jib');assert.ok(jib.children.length>25);
  const ray=new T.Raycaster(vec([0,1.06,-.50]),vec([0,0,1]),0,.14);assert.equal(ray.intersectObject(sides[0],true).length,0);
  assert.ok(c.getObjectByName('curved-forged-hook').geometry.isBufferGeometry);
  assert.equal(e.getObjectByName('crawler-tracks').children.length,2);
  assert.equal(meshes(e).filter(m=>m.name==='bucket-tooth').length,5);
  assert.equal(meshes(e).filter(m=>m.name==='chrome-piston').length,4);
  const hook=r.anchors.get('c.hook')(), bucket=r.anchors.get('e.bucket')();r.set(1);
  assert.ok(hook.distanceTo(r.anchors.get('c.hook')())>1);assert.ok(bucket.distanceTo(r.anchors.get('e.bucket')())>.1);
  r.set(0);near(hook.distanceTo(r.anchors.get('c.hook')()),0);near(bucket.distanceTo(r.anchors.get('e.bucket')()),0);
});

test('v7 roof bridge opening is validated against concrete parapet extents',()=>{
  const b={id:'b',type:'building',cladding:'travertine',depth:3,roofOpening:{side:'east',center:.50,width:1.48}};
  const s=shot7([b]);s.set(0);const roof=entry(s,'b').getObjectByName('roof-rig');
  const hit=p=>new T.Raycaster(vec(p),vec([-1,0,0]),0,.5).intersectObject(roof,true).length;
  assert.equal(hit([5,5*2.35+.60,.50]),0);
  assert.ok(hit([5,5*2.35+.60,-.70])>0);
  assert.throws(()=>shot7([{...b,roofOpening:{...b.roofOpening,width:3}}]),/roof opening/);
});

test('v8 arch_checker studio floor, color-coded pulsing focus, context dim and close_up preset',()=>{
  const cfg={version:8,shots:[{
    id:'v8_focus',t:0,
    studio:{preset:'arch_checker',gridStyle:'checker',gridOpacity:.82},
    camera:{fit:{node:'col',preset:'close_up'}},
    nodes:[
      {id:'col',type:'column',height:3,width:.4,depth:.4,focusRole:'danger',focusPulse:2},
      {id:'ctx',type:'box',size:[2,2,2],position:[3,1,0]}
    ],
    tracks:{
      col:{focus:[[0,1]],focusRole:'solution',focusPulse:2},
      ctx:{dim:[[0,.7]]}
    }
  }]};
  validate(cfg);
  const r=buildShot(cfg.shots[0],9/16);
  const helperMeshes=[];
  r.s.traverse(m=>{if(m.isMesh&&m.userData.helper) helperMeshes.push(m);});
  assert.ok(helperMeshes.length>=1,'arch_checker creates a studio checkerboard floor mesh');
  r.set(.125); // peak of 2Hz sine wave
  const colMesh=meshes(r.nodes.get('col').root)[0];
  const ctxMesh=meshes(r.nodes.get('ctx').root)[0];
  assert.ok(colMesh.material.emissive.g > colMesh.material.emissive.r,'solution focus role emits emerald green');
  r.set(.375); // trough of 2Hz sine wave
  const troughG=colMesh.material.emissive.g;
  r.set(.125);
  assert.ok(colMesh.material.emissive.g > troughG,'focusPulse modulates emissive intensity over time');
  assert.ok(ctxMesh.material.color.r > 0 && ctxMesh.material.opacity === 1,'dim preserves solid context without white-out');
});

test('v8 floatingPin, offsetArcRibbon and pulseEmissive kit helpers stay clean and animatable',async ()=>{
  const kitMod = await import('./kit.mjs');
  const g=new T.Group();
  const pin=kitMod.floatingPin(g,{pos:[0,5,0],anchor:[0,3,0],color:'#2e6ad6'});
  pin.update(.25);
  assert.ok(pin.anchor().y > 5,'floating pin hovers cleanly above anchor');
  assert.equal(pin.group.userData.ignoreFit,true);
  const rib=kitMod.offsetArcRibbon(g,{center:[0,0,0],radius:6,y:4,startAngle:0,endAngle:1.8});
  rib.update(.5,.2);
  assert.equal(rib.group.userData.ignoreFit,true);
  const m=kitMod.box(g,[0,0,0],[1,1,1],kitMod.material('#888888'));
  const s1=kitMod.pulseEmissive(m,'danger',.1,{speed:2});
  const s2=kitMod.pulseEmissive(m,'danger',.35,{speed:2});
  assert.notEqual(s1,s2,'pulseEmissive modulates intensity smoothly');
});

test('v8 SwiftShader renders arch_checker floor and pulsing semantic focus with distinct pixels', {timeout:45000}, async ()=>{
  const tool=spawn(process.execPath,[fileURLToPath(new URL('./worker.mjs',import.meta.url))],{stdio:['pipe','pipe','inherit']});
  const lines=createInterface({input:tool.stdout})[Symbol.asyncIterator]();
  const send=async o=>{tool.stdin.write(JSON.stringify(o)+'\n');const l=await lines.next();assert.ok(!l.done);
    const r=JSON.parse(l.value);assert.ok(!r.error,r.error);return r;};
  try {
    const shot={
      id:'v8_sw',t:0,
      studio:{preset:'arch_checker',gridStyle:'checker',gridOpacity:.85},
      camera:{fit:{node:'col',preset:'close_up'}},
      nodes:[
        {id:'col',type:'column',height:3,width:.5,depth:.5,finish:'concrete'},
        {id:'ctx',type:'box',size:[1.6,1.6,1.6],position:[2.2,.8,0]}
      ],
      tracks:{
        col:{focus:[[0,1]],focusRole:'danger',focusPulse:2},
        ctx:{dim:[[0,.6]]}
      }
    };
    const init=await send({cmd:'init',config:{version:8,shots:[shot],shadowSize:256},w:144,h:256});
    assert.match(init.backend,/swiftshader/i);
    const peak=await send({cmd:'render',t:.125});
    const trough=await send({cmd:'render',t:.375});
    assert.notEqual(peak.image,trough.image,'focusPulse must produce visibly distinct SwiftShader frames');
  } finally {
    tool.stdin.end();
    const exited=await new Promise(resolve=>tool.once('close',resolve));
    assert.equal(exited,0);
  }
});

test('corner plate deforms from rest without translating the support edges', async()=>{
  const {deflectingPlate}=await import('./kit.mjs');
  const {plate,update}=deflectingPlate(new T.Group(),[2,-.12,2],[4,.24,4],material('#dddddd'),4);
  const xyz=plate.geometry.attributes.position;
  const rest=xyz.array.slice();
  update((x,z)=>-x*z/40);
  const moved=xyz.array.slice();
  assert.notDeepEqual(moved,rest);
  for(let i=0;i<xyz.count;i++) if(xyz.getX(i)===-2||xyz.getZ(i)===-2) near(xyz.getY(i),rest[i*3+1]);
  update(()=>0); assert.deepEqual(xyz.array,rest);
  update((x,z)=>-x*z/40); assert.deepEqual(xyz.array,moved);
});

test('glass slab-side fittings follow downward creep; glazing pins remain independent', async()=>{
  const {build}=await import('./kit.mjs');
  for(const headMode of ['fixed','sliding']) {
    const root=new T.Group();
    const g=build(root,{type:'glass_panel',headMode,size:[1.23,1.69,.053]});
    const hardware=['head-concrete','slab-bracket','slab-anchor',headMode==='fixed'?'rigid-fastener':'glazing-pin'];
    const parts=hardware.map(name=>root.getObjectByName(name));
    const y=parts.map(part=>part.getWorldPosition(new T.Vector3()).y);
    g.update(-.077,0,0,{crack:headMode==='fixed'?1:0});
    parts.forEach((part,i)=>near(part.getWorldPosition(new T.Vector3()).y-y[i],headMode==='sliding'&&i===3?0:-.077));
    assert.equal(g.parts.cracks.children[0].visible,headMode==='fixed');
  }
});

test('cinematic corner cutaway retains 75% of facade bays and assembles by progress',async()=>{
  const kit=await import('./kit.mjs');
  const plugin=await import('../../../projects/structural/corner_cinematic.mjs');
  const root=new T.Group();
  const built=plugin.build(root,{params:{beat:'rebar'}},{THREE:T,kit});
  built.update(0,0,0);
  const bays=[];root.traverse(o=>{if(/^bay-/.test(o.name)) bays.push(o);});
  assert.equal(bays.length,80);
  assert.equal(bays.filter(o=>o.visible).length,60);
  const cage=root.getObjectByName('paired-corner-rebar');
  const rod=cage.getObjectByName('longitudinal-bar');
  const initial=rod.scale.x;
  built.update(0,1,1);assert.ok(rod.scale.x>initial);
  built.update(0,0,0);near(rod.scale.x,initial);
});

test('v9 studio builders: rebarCage, steelJacket, elevatedFlow, glazingHeadDetail, cornerHighlightRig, frameBox', async ()=>{
  const kitMod = await import('./kit.mjs');
  const g = new T.Group();
  const cage = kitMod.rebarCage(g, {length:3.6, width:0.36, height:0.46, diagonals:true});
  cage.update(0.85, 0.5, '#f59e0b', 0.8);
  assert.ok(cage.bars.length === 6 && cage.stirrups.length === 12, 'rebarCage creates cylindrical bars and TubeGeometry stirrups');
  const jacket = kitMod.steelJacket(g, {width:0.55, depth:0.55, height:3.0, strapCount:5});
  jacket.update(1.0, 0.4, '#0284c7', 0.7);
  assert.ok(jacket.group.children.length >= 9, 'steelJacket creates 4 L-angles and bolted batten straps');
  const flow = kitMod.elevatedFlow(g, {points:[[0,1.0,0],[2,1.2,0]], surfaceY:2.2, clearance:0.30});
  flow.update(0.9, 0.6);
  const flowBox = new T.Box3().setFromObject(flow.group);
  assert.ok(flowBox.min.y >= 2.15, 'elevatedFlow never buries arrows below surfaceY');
  const gRigid = kitMod.glazingHeadDetail(g, {mode:'rigid'});
  gRigid.update(0.85, 0.5);
  const gSlide = kitMod.glazingHeadDetail(g, {mode:'sliding'});
  gSlide.update(0.85, 0.5);
  const rig = kitMod.cornerHighlightRig(g, {size:[0.5,3,0.5], pos:[1,1.5,1]});
  rig.update(0.9, 0.2);
  const cam = new T.PerspectiveCamera(30, 9/16, 0.05, 200);
  kitMod.frameBox(cam, jacket.group, {azimuth:32, elevation:16});
  assert.ok(Number.isFinite(cam.position.x) && cam.position.length() > 1, 'frameBox positions camera cleanly');
});

test('v9 SwiftShader renders arch_studio with rebarCage + steelJacket + elevatedFlow', {timeout:45000}, async ()=>{
  const tool=spawn(process.execPath,[fileURLToPath(new URL('./worker.mjs',import.meta.url))],{stdio:['pipe','pipe','inherit']});
  const lines=createInterface({input:tool.stdout})[Symbol.asyncIterator]();
  const send=async o=>{tool.stdin.write(JSON.stringify(o)+'\n');const l=await lines.next();assert.ok(!l.done);
    const r=JSON.parse(l.value);assert.ok(!r.error,r.error);return r;};
  try {
    const shot={
      id:'v9_sw',t:0,
      studio:{preset:'arch_studio',gridOpacity:.78},
      camera:{fit:{node:'col',preset:'close_up'}},
      nodes:[{id:'col',type:'column',height:3,width:.52,depth:.52,finish:'concrete'}]
    };
    const init=await send({cmd:'init',config:{version:9,shots:[shot],shadowSize:256},w:144,h:256});
    assert.match(init.backend,/swiftshader/i);
    const f=await send({cmd:'render',t:.25});
    assert.ok(f.image && f.image.length > 500, 'v9 arch_studio renders valid image');
  } finally {
    tool.stdin.end();
    const exited=await new Promise(resolve=>tool.once('close',resolve));
    assert.equal(exited,0);
  }
});
