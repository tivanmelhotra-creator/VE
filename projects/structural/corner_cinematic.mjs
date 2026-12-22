// Five-storey architectural study; artistic displacement cues, not structural analysis.
export function build(root, node, {THREE:T, kit:K}) {
  const {beat}=node.params;
  const group=(p,name)=>{const g=new T.Group(); g.name=name; p.add(g); return g;};
  const B=K.box, M=K.material;
  const h=2.45, top=5*h, xEdge=3.85, zEdge=3.45;
  const stone=K.surfaceMaterial('concrete','#aaa499',2,2);
  const pale=K.surfaceMaterial('concrete','#c1b9aa',1.5,1.5);
  const wood=K.surfaceMaterial('wood','#b58a5c',1,2);
  const frame=M('#303a40',{roughness:.48,metalness:.55});
  const wall=M('#a69c8d',{roughness:.9,metalness:0});
  const glow=M('#fff0d1',{emissive:'#ffc985',emissiveIntensity:.8,metalness:0});
  const textile=M('#7a8176',{metalness:0,roughness:.85});
  const glass=K.glazing(.34), rail=K.glazing(.22);
  const cornerConcrete=stone.clone(), teal=M('#116f65'), rebar=M('#516155');
  const solutionSteel=frame.clone();
  const pane=new T.PlaneGeometry();
  const glaze=(p,m,at,w,height)=>{const g=K.mesh(p,pane,m,at,[w,height,1]);g.castShadow=g.receiveShadow=false;return g;};
  const beam=(p,a,b,w,d,m)=>{
    const av=K.vec(a),bv=K.vec(b),dir=bv.clone().sub(av);
    const part=B(p,av.clone().lerp(bv,.5).toArray(),[w,dir.length(),d],m);
    part.quaternion.setFromUnitVectors(new T.Vector3(0,1,0),dir.normalize());
    return part;
  };
  const plinth=group(root,'stone-plinth');
  K.contact(plinth,[0,-.365,0],[12.6,11.5],.85);
  K.chamferBox(plinth,[0,-.18,0],[10.45,.36,9.55],stone,.065);
  const levels=[], reveal=[];
  let cornerColumn, transfer;
  for(let f=0;f<=5;f++) {
    const y=f*h, story=group(root,`level-${f}`); story.position.y=y;
    const deck=group(story,'concrete-slab');
    if(f===1) {
      // Three fixed quadrants and one doubly cantilevered corner, joined at rest.
      B(deck,[0,-.13,-1.95],[8.6,.26,3.90],pale);
      B(deck,[-2.15,-.13,1.95],[4.3,.26,3.90],pale);
      transfer=K.deflectingPlate(deck,[2.15,-.13,1.95],[4.3,.26,3.90],pale,12);
    } else if(f>0) K.chamferBox(deck,[0,-.13,0],[8.60,.26,7.80],pale,.027);
    levels.push(story);
    if(f===5) break;
    const shell=group(story,'envelope'), inside=group(story,'interior');
    const structure=group(story,'columns');
    B(inside,[-.65,1.08,-.65],[2.55,2.16,2.45],wall);
    B(inside,[0,2.17,0],[7.2,.06,6.25],pale);
    for(const z of [-2.25,2.25]) B(inside,[0,2.132,z],[5.95,.024,.11],glow).castShadow=false;
    for(const x of [-2.28,2.28]) {
      B(inside,[x,.18,1.93],[1.18,.34,.51],textile);
      B(inside,[x,.45,1.74],[1.18,.22,.13],textile);
      B(inside,[x,.38,2.46],[.75,.06,.43],wood);
    }
    for(const x of [-3.31,-.22,3.31]) for(const z of [-2.98,-.12,2.98]) {
      if(x===-.22&&z===-.12) continue;
      const c=group(structure,'concrete-post');c.position.set(x,0,z);
      K.chamferBox(c,[0,1.095,0],[.34,2.19,.34],x>0&&z>0&&f===0?cornerConcrete:stone,.018);
      if(x>0&&z>0&&f===0) cornerColumn=c;
    }
    for(let side=0;side<4;side++) {
      const face=group(shell,`elevation-${side}`);
      face.rotation.y=side*Math.PI/2;
      const front=side%2===0, edge=front?zEdge:xEdge, span=front?2*xEdge:2*zEdge, pw=span/4;
      face.position.set(Math.sin(face.rotation.y)*edge,0,Math.cos(face.rotation.y)*edge);
      for(let k=0;k<4;k++) {
        const panel=group(face,`bay-${k}`); panel.position.x=(k-1.5)*pw;
        const target=(side===0&&k>=2)||(side===1&&k<=1);
        if(target) reveal.push({panel,f});
        const cornerLobby=f<2&&target;
        const bottom=cornerLobby?.025:.13, height=2.16-bottom;
        glaze(panel,glass,[0,bottom+height/2,-.049],pw-.034,height);
        for(const x of [-pw/2,0,pw/2]) B(panel,[x,1.085,0],[.05,2.17,.104],frame);
        B(panel,[0,2.14,0],[pw,.065,.12],frame);
        B(panel,[0,bottom,0],[pw,.063,.10],frame);
        if(f>0&&!cornerLobby) {
          const accent=(side+k)%3===0;
          if(accent) for(let i=0;i<5;i++) B(panel,[-pw*.41+i*.058,1.11,.077],[.029,2.04,.078],wood);
          const z=.36;
          glaze(panel,rail,[0,.48,z],pw-.025,.78);
          B(panel,[0,.88,z],[pw,.032,.047],frame);
          B(panel,[-pw/2,.46,z],[.03,.84,.04],frame);
        }
      }
    }
  }
  const roof=group(levels[5],'roof-terrace');
  K.chamferBox(roof,[-1.58,.72,-.56],[3.05,1.48,2.62],stone,.032);
  B(roof,[-1.58,1.49,-.56],[3.17,.13,2.73],pale);
  B(roof,[-1.62,.66,.774],[.70,1.24,.06],frame);
  for(const s of [-1,1]) {
    B(roof,[0,.18,s*3.75],[8.22,.36,.17],pale);
    B(roof,[s*4.03,.18,0],[.17,.36,7.38],pale);
    glaze(roof,rail,[0,.60,s*3.75],8.05,.48);
    glaze(roof,rail,[s*4.03,.60,0],7.45,.48).rotation.y=Math.PI/2;
    B(roof,[0,.86,s*3.75],[8.22,.035,.048],frame);
    B(roof,[s*4.03,.86,0],[.048,.035,7.50],frame);
  }
  for(const x of [.18,3.30]) for(const z of [.45,2.86]) B(roof,[x,.78,z],[.095,1.56,.095],frame);
  for(const z of [.45,2.86]) B(roof,[1.73,1.56,z],[3.26,.115,.115],frame);
  for(let i=0;i<11;i++) B(roof,[.24+i*.30,1.64,1.66],[.065,.084,2.59],wood);
  for(const [x,z] of [[-2.44,2.47],[2.88,-2.42]]) {
    const planter=group(roof,'planter');planter.position.set(x,0,z);
    B(planter,[0,.15,0],[1.04,.30,.80],wall);
    const leaf=M('#758363',{metalness:0,roughness:.89});
    for(let i=0;i<8;i++) K.mesh(planter,new T.IcosahedronGeometry(.21,0),leaf,[.35*Math.sin(i*2.4),.34+.09*Math.cos(i*2.3),.24*Math.cos(i*2.4)],[1,1.2,.84]);
  }
  const location=[3.31,2.19,2.98];
  const yLoad=2.29;
  const corner=(p)=>[3.58,p,3.18];
  const makeFlow=(a,b,c,role)=>{
    const g=group(root,`load-${role}`);
    return {g,...K.build(g,{type:'flow',points:[a,b,c],count:5,radius:.098,speed:.83,style:'chevron',role,rail:true})};
  };
  const paths=[makeFlow([3.71,yLoad,3.62],[-.28,yLoad,3.62],[-.28,.15,3.62],'compression'),
    makeFlow([4.07,yLoad,3.18],[4.07,yLoad,-.12],[4.07,.15,-.12],'load')];
  const pins=[K.floatingPin(roof,{anchor:[-.98,.02,3.03],pos:[-.98,1.40,3.70],color:'#d38619',scale:.34}),
    K.floatingPin(roof,{anchor:[2.62,.02,-2.28],pos:[3.76,1.42,-2.28],color:'#1467a4',scale:.34})];
  const spin=K.offsetArcRibbon(root,{radius:5.98,y:top+1.61,startAngle:-.80,endAngle:2.38,width:.35,color:'#b74736'});
  // Anchored legs with growing cages: dark bars, spaced stirrups, then strengthening steel.
  const cages=group(levels[1],'paired-corner-rebar');
  cages.position.y=.13;
  const rods=[];
  for(const side of [0,1]) {
    const a=side===0?[-1.10,-.31,3.12]:[3.51,-.31,-1.12], tip=[3.51,-.31,3.12];
    for(const y of [-.21,-.51]) for(const k of [-.13,.13]) {
      const offset=p=>[p[0]+(side?k:0),y,p[2]+(side?0:k)];
      const g=group(cages,'longitudinal-bar');g.position.fromArray(offset(a));
      const end=offset(tip).map((v,i)=>v-g.position.getComponent(i));
      beam(g,[0,0,0],end,.049,.049,teal);
      rods.push({g,axis:side?'z':'x'});
    }
    for(let i=0;i<15;i++) {
      const u=(i+.5)/15,x=T.MathUtils.lerp(a[0],tip[0],u),z=T.MathUtils.lerp(a[2],tip[2],u);
      const g=group(cages,'closed-stirrup');g.position.set(x,-.36,z);g.rotation.y=side*Math.PI/2;
      for(const s of [-1,1]) {B(g,[0,s*.18,0],[.037,.047,.39],rebar);B(g,[0,0,s*.18],[.037,.37,.047],rebar);}
      rods.push({g,delay:u,axis:null});
    }
  }
  const jackets=group(root,'column-jackets');
  const jacketsParts=[];
  for(const [x,z] of [[-.22,2.98],[3.31,-.12]]) {
    K.chamferBox(jackets,[x,.073,z],[.67,.14,.67],solutionSteel,.018);
    for(const s of [-1,1]) {
      const g=group(jackets,'steel-jacket-half');
      g.position.set(x,0,z+s*.22);
      B(g,[0,1.10,0],[.46,2.18,.10],teal);
      for(const y of [.27,.75,1.25,1.75,2.12]) B(g,[0,y,s*.02],[.56,.09,.15],solutionSteel);
      jacketsParts.push({g,s,z});
    }
  }
  const braces=group(root,'opposite-face-bracing');
  const xs=[-3.44,-1.71], bz=-3.60;
  const diagonals=[];
  for(const x of xs) B(braces,[x,top/2,bz],[.15,top,.2],solutionSteel);
  for(let f=0;f<5;f++) {
    const low=f*h+.16, high=(f+1)*h-.20;
    for(const x of xs) for(const y of [low,high]) B(braces,[x,y,bz-.067],[.34,.32,.08],solutionSteel);
    for(const [l,r,z] of [[0,1,bz-.17],[1,0,bz-.29]]) {
      const g=group(braces,'diagonal');
      g.position.set(xs[l],low,z);const part=beam(g,[0,0,0],[xs[r]-xs[l],high-low,0],.14,.16,teal);
      diagonals.push({g,part,length:part.scale.y,f});
    }
  }
  const clamp=T.MathUtils.clamp, smooth=(a,b,t)=>T.MathUtils.smootherstep(t,a,b);
  const crush=(x,z,delta,roll)=>{
    const u=clamp(x/4.30,0,1),v=clamp(z/3.90,0,1);
    return -delta*u*u*v*v + roll*u*v*(u-v);
  };
  return {anchors:{corner:()=>K.vec(corner(location[1]))},update:(_,p,t)=>{
    const removal=beat==='intro'?smooth(.35,.98,p):1;
    cornerColumn.visible=removal<.998;
    cornerColumn.scale.y=Math.max(.002,1-removal);
    cornerColumn.position.y=-.08*removal;
    const opened=['load','rebar','jackets'].includes(beat);
    const opening=beat==='load'?smooth(0,.46,p):opened?1:0;
    for(const {panel,f} of reveal) {
      // 20 of 80 envelope bays are affected; the other 60 never change material.
      panel.position.z=opening*(.20+.045*f);
      panel.position.y=-opening*(.80+.16*f);
      panel.scale.setScalar(Math.max(.002,1-opening));
      panel.visible=opening<.999;
    }
    const damp=beat==='torsion'?1:beat==='bracing'?.54*(1-p):0;
    const oscillation=Math.sin(t*3.3)*damp;
    for(let f=1;f<=5;f++) {
      const r=f/5; levels[f].rotation.y=.092*r*oscillation;
      levels[f].position.x=.35*r*r*oscillation;
      levels[f].position.z=-.22*r*r*oscillation;
    }
    const d=beat==='load'? .42*smooth(.10,.82,p)+.055*Math.sin(t*6)*p:beat==='intro'?.08*removal:opened?.23*(1-.65*p):.04;
    transfer.update((x,z)=>crush(x,z,d,d*.65*Math.sin(t*3.2)));
    // Keep a sectioned concrete bed below the exposed cage instead of ghosting the tower.
    transfer.plate.position.y=beat==='rebar'?-.45:-.13;
    transfer.plate.scale.y=beat==='rebar'?.45:1;
    for(const flow of paths) {
      flow.g.visible=beat==='load'||beat==='jackets';
      if(flow.g.visible) flow.update(0,beat==='load'?smooth(.17,.51,p):1,t);
    }
    for(const pin of pins) {pin.group.visible=beat==='torsion';pin.update(t);}
    spin.group.visible=beat==='torsion';spin.update(beat==='torsion'?.35+.65*p:0,t);
    cages.visible=beat==='rebar';
    for(const {g,delay,axis} of rods) {
      const u=axis?smooth(.03,.75,p):smooth(delay*.66,delay*.66+.27,p);
      if(axis) g.scale[axis]=Math.max(.002,u); else {g.visible=u>.005;g.position.y=-.36+.75*(1-u);}
    }
    jackets.visible=beat==='jackets';
    for(const {g,s,z} of jacketsParts) g.position.z=z+s*(.065+.78*(1-smooth(.04,.92,p)));
    braces.visible=beat==='bracing';
    for(const {g,part,length,f} of diagonals) {
      const u=smooth(f*.118,f*.118+.43,p);
      g.visible=u>.004;
      part.scale.y=length*Math.max(.002,u);
      part.position.set(0,length*u/2,0).applyQuaternion(part.quaternion);
    }
  },afterPaint:(t,state)=>{
    for(const g of [cages,jackets,braces]) if(g.visible) K.pulseEmissive(g,'solution',t,{speed:1.45,min:.035,max:.18,tintMix:.25});
    if(beat==='intro'&&state.progress>.28) K.pulseEmissive(cornerColumn,'#ec4828',t,{speed:1.8,min:.06,max:.49});
  }};
}
