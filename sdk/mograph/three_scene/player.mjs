import * as T from 'three';
import {RoomEnvironment} from '/RoomEnvironment.js';
import {buildShot} from './scene.mjs';

function dispose(shot) {
  shot.s.traverse(o=>{
    if(o.isLight) o.shadow?.dispose();
    if(o.geometry) o.geometry.dispose();
    if(o.material) {
      if(o.material.normalMap?.isDataTexture) o.material.normalMap.dispose();
      o.material.dispose();
    }
  });
}
export function initialize(cfg,w,h,plugin) {
  if(plugin && typeof plugin.build!=='function') throw Error('custom module must export build(root,node,api)');
  const r=new T.WebGLRenderer({antialias:true, alpha:false, preserveDrawingBuffer:true});
  r.setSize(w,h,false);r.setClearAlpha(1);
  r.shadowMap.enabled=true;r.shadowMap.type=T.PCFSoftShadowMap;
  r.localClippingEnabled=true;
  // Quarter-pixel count for transmission, independent of final frame dimensions.
  r.transmissionResolutionScale=.5;
  r.toneMapping=T.ACESFilmicToneMapping;r.toneMappingExposure=1.04;
  const pmrem=new T.PMREMGenerator(r), room=new RoomEnvironment();
  const environment=pmrem.fromScene(room,.035,.1,100,{size:128});
  room.dispose();pmrem.dispose();
  let i=-1, shot;
  const gl=r.getContext();
  const ext=gl.getExtension('WEBGL_debug_renderer_info');
  const backend=ext?gl.getParameter(ext.UNMASKED_RENDERER_WEBGL):gl.getParameter(gl.RENDERER);
  window.veFrame=t=>{
    let j=cfg.shots.findLastIndex(s=>s.t<=t);
    j=Math.max(0,j);
    const def=cfg.shots[j];
    if(i!==j) {if(shot) dispose(shot); shot=buildShot(def,w/h,cfg.shadowSize??(cfg.version>=9?1024:512),plugin);shot.s.environment=environment.texture;i=j;}
    if(gl.isContextLost()) throw Error('SwiftShader context lost');
    r.toneMappingExposure=def.studio?.exposure??1.04;
    shot.set(t-def.t);r.render(shot.s,shot.camera);
    const anchors=shot.projectAnchors(w,h,t-def.t);
    return {id:def.id, anchors, image:r.domElement.toDataURL('image/jpeg',.97).split(',')[1]};
  };
  return backend;
}
