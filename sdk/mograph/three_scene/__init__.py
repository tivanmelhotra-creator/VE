"""Offline structural scene adapter for the VE pro edit pipeline."""
from __future__ import annotations

import base64
import copy
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
PROFILE = 'technical_explainer'
INSTALL = 'cd sdk/mograph/three_scene && npm ci && npx playwright install --with-deps chromium'


def is_technical(spec):
    return spec.get('meta', {}).get('profile') == PROFILE or 'three_scene' in spec


def read_spec(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def make_renderer(path, scale=1.0):
    spec = read_spec(path)
    if is_technical(spec):
        return TechnicalRenderer(spec, Path(path).resolve().parent, scale=scale)
    from ..v14.compositor import Renderer
    return Renderer(str(path))


def media_path(base, filename):
    p = base / filename
    if not p.is_file():
        raise ValueError(f'file not found: {p}')
    return p.resolve()


def script_path(cfg, base):
    if 'script' not in cfg:
        return None
    p = media_path(base, cfg['script'])
    if not p.is_relative_to(base) or p.suffix != '.mjs':
        raise ValueError('three_scene.script must be a .mjs file inside the spec directory')
    return str(p)


def signature(spec, base):
    """Render cache includes scene code and local inputs, not merely the JSON filename."""
    h = hashlib.sha256()
    for p in sorted(HERE.iterdir()):
        if p.suffix in ('.mjs', '.json', '.py') and p.name != 'selftest.mjs':
            h.update(p.read_bytes())
    for rel in ('Vazirmatn-Bold.ttf', 'Vazirmatn-Medium.ttf'):
        h.update((HERE.parent.parent / 'fonts' / rel).read_bytes())
    if path := script_path(spec['three_scene'], base):
        h.update(Path(path).read_bytes())
    if path := spec.get('source', {}).get('words'):
        h.update(media_path(base, path).read_bytes())
    return h.hexdigest()[:20]


def dimensions(spec):
    m = spec.get('meta', {})
    w, h, fps, dur = m.get('w', 720), m.get('h', 1280), m.get('fps', 30), m.get('duration')
    if (not isinstance(w, int) or not isinstance(h, int) or min(w,h) < 64 or max(w,h) > 2560
            or w % 2 or h % 2 or w*16 != h*9 or not isinstance(fps, (float,int)) or not 1 <= fps <= 60
            or not isinstance(dur,(float,int)) or not 0 < dur <= 600):
        raise ValueError('meta: 9:16 even dimensions (64–2560px), fps 1–60 and duration 0–600s required')
    return w, h, fps, dur


def lines(spec):
    """Narration slots use absolute seconds; estimated words are only for lint/mute drafts."""
    from ..voice import parse_markup
    result = spec.get('subtitles', [])
    if not isinstance(result, list):
        raise ValueError('technical subtitles must be a list of {t,end,text} narration slots')
    last = 0
    for line in result:
        a, b = line['t'], line['end']
        if not (last <= a < b <= spec['meta']['duration']) or not parse_markup(line['text'])[0].strip():
            raise ValueError('subtitle slots must be ordered, non-overlapping, within duration and nonempty')
        last = b
    return result


def slot_words(items):
    from ..voice import _weight_words, parse_markup
    return [dict(w, t=w['t']+s['t'], end=w['end']+s['t']) for s in items
            for w in (s.get('words') or _weight_words(parse_markup(s['text'])[0].split(),s['end']-s['t']))]


def load_timing(spec, base, prepare=True):
    from ..v14.compositor import Timeline, load_words
    items = lines(spec)
    cfg = spec.get('voice') or {}
    vo = spec.get('audio', {}).get('vo')
    words_path = spec.get('source', {}).get('words')
    if cfg and items and not vo and not words_path and prepare:
        vo, words = voice_slots(items, cfg, base, spec['meta']['duration'])
    else:
        vo = str(media_path(base,vo)) if vo else None
        words = load_words(str(media_path(base, words_path))) if words_path else slot_words(items)
    return Timeline([[0.0, spec['meta']['duration']]], words), vo


def voice_slots(items, cfg, base, duration):
    """Use VE local TTS/VAD; preserve shot times by fitting individual slots, never truncating speech."""
    import numpy as np
    from ..voice import SR, _local_tts, _write_wav, synth_line
    from ..models_hub import ensure
    if cfg.get('provider') != 'local':
        raise ValueError('technical voice.provider must be local; use audio.vo for external audio')
    key = hashlib.sha256(json.dumps([items,cfg,duration,'fixed_slots_2'],sort_keys=True).encode()).hexdigest()[:20]
    cache = base / 'out' / 'scene_voice'
    cache.mkdir(parents=True, exist_ok=True)
    wav, meta = cache/f'{key}.wav', cache/f'{key}.json'
    if wav.is_file() and meta.is_file():
        return str(wav), read_spec(meta)
    # Fail explicitly instead of accidentally shipping the upstream draft beep fallback.
    ensure('silero_vad')
    _local_tts(cfg.get('voice'))
    pcm = np.zeros(round(duration*SR), np.float32)
    words = []
    for item in items:
        a, b = item['t'], item['end']
        room = round(b*SR)-round(a*SR)
        try:
            clip, ws = synth_line(item,cfg,'local',str(cache/'lines'),log=lambda _: None)
        except ZeroDivisionError as e:
            raise RuntimeError('Persian TTS returned no audio; install sherpa-onnx==1.12.40') from e
        if not len(clip):
            raise RuntimeError(f'Persian TTS returned empty audio at {a:g}s')
        if len(clip) > room:
            factor = len(clip)/room
            if factor > float(cfg.get('max_tempo',1.55)):
                raise ValueError(f'narration at {a:g}s needs {len(clip)/SR:.2f}s; lengthen the slot or shorten the text')
            # Tempo-only stretch; reuse the same ratio for the VAD-relative word times.
            data = subprocess.run(['ffmpeg','-v','error','-f','f32le','-ar',str(SR),'-ac','1','-i','-',
                                   '-af',f'atempo={factor*1.015:.8f}','-f','f32le','-'],
                                  input=clip.astype('<f4').tobytes(),capture_output=True,check=True).stdout
            stretched = np.frombuffer(data,'<f4')
            if not 0 < len(stretched) <= room:
                raise RuntimeError(f'FFmpeg could not fit narration in the slot at {a:g}s')
            factor = len(clip)/len(stretched)
            clip = stretched
            ws = [dict(w,t=w['t']/factor,end=w['end']/factor) for w in ws]
        idx = round(a*SR)
        pcm[idx:idx+len(clip)] = clip
        words.extend(dict(w,t=w['t']+a,end=w['end']+a) for w in ws)
    with tempfile.TemporaryDirectory(dir=cache) as td:
        tmp = Path(td)
        _write_wav(str(tmp/'vo.wav'),pcm)
        (tmp/'words.json').write_text(json.dumps(words,ensure_ascii=False),encoding='utf-8')
        os.replace(tmp/'vo.wav',wav)
        os.replace(tmp/'words.json',meta)
    return str(wav), words


def resolve_scene(spec, tl):
    cfg = copy.deepcopy(spec['three_scene'])
    for shot in cfg['shots']:
        shot['t'] = tl.resolve(shot['t'])
        def local(v):
            return tl.resolve(v) - shot['t'] if isinstance(v,str) else float(v)
        fit=shot['camera'].get('fit',{})
        fit_tracks=[v for v in (fit.get('azimuth'),fit.get('elevation'),fit.get('zoom')) if isinstance(v,list)]
        if isinstance(fit.get('offset'),list) and fit['offset'] and isinstance(fit['offset'][0],list):
            fit_tracks.append(fit['offset'])
        camera_tracks=[v for k,v in shot['camera'].items() if k in ('position','target','fov','orthoHeight')] + fit_tracks
        node_tracks=[v for tr in shot.get('tracks',{}).values() for name,v in tr.items() if name not in ('clipAxis','peelDir','focusRole','focusColor','focusPulse')]
        for track in camera_tracks + node_tracks:
            for k in track:
                k[0] = local(k[0])
        if 'cards' in shot:
            for c in shot['cards']:
                validate_card(c)
                c['t'] = local(c.get('t',0))
                if 'end' in c:
                    c['end'] = local(c['end'])
                    if c['end'] <= c['t']:
                        raise ValueError('card end must be after start')
    if not cfg['shots'] or cfg['shots'][0]['t'] != 0 or cfg['shots'][-1]['t'] >= tl.duration:
        raise ValueError('first shot must start at 0; last shot must start before duration')
    return cfg


KIND = {'title':('#102636','#f5fafb'), 'tag':('#e5bc58','#152838'), 'note':('#eff5f6','#112637'),
        'warning':('#9e3327','#fff9f5'), 'success':('#006d5e','#f5fffe'), 'caption':('#102636','#f5fafb')}


def validate_card(c):
    unknown = set(c) - {'kind','text','x','y','t','end','anchor','to','offset','size','sfx'}
    if unknown:
        raise ValueError(f'card unknown fields: {sorted(unknown)}')
    if c.get('kind','note') not in KIND or not isinstance(c.get('text'),str) or not c['text'].strip():
        raise ValueError('card needs a known kind and nonempty text')
    if 'to' in c and not c.get('anchor'):
        raise ValueError('card.to requires card.anchor')
    for k in ('anchor','to'):
        if k in c and not isinstance(c[k],str):
            raise ValueError(f'card.{k} must be an anchor ID')
    for k in ('x','y'):
        if k in c and not 0 <= c[k] <= 1:
            raise ValueError(f'card.{k} must be normalized 0–1')
    if 'size' in c and not .015 <= c['size'] <= .10:
        raise ValueError('card.size must be .015–.10 of image width')
    if 'offset' in c and (len(c['offset'])!=2 or not all(-1<=x<=1 for x in c['offset'])):
        raise ValueError('card.offset must be [dx,dy] in normalized coordinates')


def node_check(cfg):
    try:
        p = subprocess.run(['node',str(HERE/'worker.mjs')], input=json.dumps({'cmd':'check','config':cfg})+'\n',
                           capture_output=True,text=True,timeout=30)
    except FileNotFoundError as e:
        raise RuntimeError(f'Node.js is required. Setup: {INSTALL}') from e
    if p.returncode:
        if p.stdout.strip():
            raise ValueError(json.loads(p.stdout)['error'])
        raise RuntimeError(f'Scene dependencies unavailable. Setup: {INSTALL}\n{p.stderr[-1200:]}')


def lint(spec, base):
    try:
        dimensions(spec)
        tl, _ = load_timing(spec,base,prepare=False)
        cfg = resolve_scene(spec,tl)
        script_path(cfg,base)
        node_check(cfg)
        for name in ('music',):
            a = spec.get('audio',{}).get(name) or {}
            if a.get('file'):
                media_path(base,a['file'])
        warnings = []
        if cfg.get('version', 1) >= 8:
            shots = cfg.get('shots', [])
            dur_total = spec['meta']['duration']
            has_closeup = False
            for idx, s in enumerate(shots):
                s_end = shots[idx + 1]['t'] if idx + 1 < len(shots) else dur_total
                s_dur = s_end - s['t']
                cam = s.get('camera', {})
                fit = cam.get('fit', {})
                cam_animated = any(
                    isinstance(v, list) and len(v) >= 2
                    for v in (cam.get('position'), cam.get('target'), cam.get('fov'), cam.get('orthoHeight'),
                              fit.get('azimuth'), fit.get('elevation'), fit.get('zoom'))
                ) or (isinstance(fit.get('offset'), list) and len(fit['offset']) >= 2 and isinstance(fit['offset'][0], list))
                track_animated = any(
                    (name == 'focusPulse' and isinstance(v, (int, float)) and v > 0)
                    or (isinstance(v, list) and len(v) >= 2)
                    for tr in s.get('tracks', {}).values()
                    for name, v in tr.items()
                )
                has_script = any(n.get('type') == 'script' for n in s.get('nodes', []))
                if s_dur >= 3.0 and not cam_animated and not track_animated and not has_script:
                    warnings.append(f'v8 static shot "{s["id"]}" ({s_dur:.1f}s): add live 3D animation or camera motion')
                preset = fit.get('preset')
                zoom_val = fit.get('zoom')
                max_zoom = max((k[1] for k in zoom_val), default=1.0) if isinstance(zoom_val, list) else (zoom_val or 1.0)
                if preset in ('close_up', 'macro_detail', 'cutaway_reveal') or max_zoom >= 1.25 or not fit:
                    has_closeup = True
            if len(shots) >= 4 and not has_closeup:
                warnings.append(f'v8 framing variety: add at least one close_up, macro_detail, or zoom push-in across {len(shots)} shots')
        return [], warnings
    except (TypeError,KeyError,ValueError,AttributeError,RuntimeError,OSError,subprocess.TimeoutExpired) as exc:
        return [f'technical scene: {exc}'], []


class Browser:
    def __init__(self, cfg, w, h, script):
        try:
            self.p = subprocess.Popen(['node',str(HERE/'worker.mjs')],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                                      text=True,encoding='utf-8')
        except FileNotFoundError as e:
            raise RuntimeError(f'Node.js is required. Setup: {INSTALL}') from e
        try:
            self.backend = self.call(cmd='init',config=cfg,w=w,h=h,script=script)['backend']
        except BaseException:
            self.close()
            raise

    def call(self, **data):
        self.p.stdin.write(json.dumps(data,allow_nan=False)+'\n')
        self.p.stdin.flush()
        line = self.p.stdout.readline()
        if not line:
            raise RuntimeError(f'Scene worker exited without a response. Setup: {INSTALL}')
        result = json.loads(line)
        if 'error' in result:
            raise RuntimeError(f"{result['error']}\nScene setup: {INSTALL}")
        return result

    def close(self):
        if not self.p.stdin.closed:
            self.p.stdin.close()
        try:
            self.p.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.p.terminate()
            self.p.wait(timeout=10)
        self.p.stdout.close()


class TechnicalRenderer:
    """Same render/audio/delivery surface as v14, without a source-video or pose tracker."""
    technical = True
    retimed = False

    def __init__(self,spec,base,scale=1):
        from .captions import prepare
        self.spec, self.base = spec, Path(base).resolve()
        self.W,self.H,self.fps,self.duration = dimensions(spec)
        self.W,self.H = (int(x*scale)//2*2 for x in (self.W,self.H))
        self.sfps,self.sn = self.fps, self.fps*self.duration
        self.tl, self.src = load_timing(spec,self.base)
        self.cfg = resolve_scene(spec,self.tl)
        self.script = script_path(self.cfg,self.base)
        self.browser = None
        self.by_shot = {s['id']:s for s in self.cfg['shots']}
        self.cam = SimpleNamespace(shakes=[],keys=[])
        self.layers = []
        for i,s in enumerate(self.cfg['shots']):
            end = self.cfg['shots'][i+1]['t'] if i+1<len(self.cfg['shots']) else self.duration
            for c in s.get('cards',[]):
                self.layers.append({**c, 'type':'scene_card', '_t0':s['t']+c['t'],
                                    '_t1':min(end,s['t']+c.get('end',self.duration)), 'pass':'front'})
        self.subs = prepare(self.tl.words, lines(spec), self.W, self.duration) if self.tl.words else None
        self._blocks = {}

    def close(self):
        if self.browser is not None:
            self.browser.close()
            self.browser = None

    def render(self,t):
        import cairo
        import cv2
        import numpy as np
        from ..v14.compositor import _bgr_to_surface, surface_array
        if self.browser is None:
            self.browser = Browser(self.cfg,self.W,self.H,self.script)
        f = self.browser.call(cmd='render',t=t)
        img = cv2.imdecode(np.frombuffer(base64.b64decode(f['image']),np.uint8),cv2.IMREAD_COLOR)
        surf = _bgr_to_surface(img)
        ctx = cairo.Context(surf)
        info = dict(shot=f['id'],anchors=f['anchors'],warnings=[])
        self.overlay(ctx, self.by_shot[f['id']],t,f['anchors'],info['warnings'])
        return np.ascontiguousarray(surface_array(surf)[:,:,:3]), info

    def overlay(self,ctx,shot,t,anchors,warnings):
        from ..v14 import glyphs as G
        from .captions import card_y
        W,H=self.W,self.H
        phr=next((p for p in self.subs['_phr'] if p['t0']<=t<p['t1']),None) if self.subs else None
        sub_scale=min(1,W*.77/max(1,phr['blk'].w)) if phr else 1
        sub_h=max(W*.083,phr['blk'].h*sub_scale+W*.042) if phr else W*.083
        sub_y=.812*H
        lt=t-shot['t']
        placed=[]
        for c in shot.get('cards',[]):
            if not c['t'] <= lt < c.get('end',math.inf):
                continue
            kind=c.get('kind','note')
            alpha=min(1,max(0,(lt-c['t'])/.18))
            alpha=alpha*alpha*(3-2*alpha)
            if alpha <= 0:
                continue
            x,y=c.get('x',.48)*W,c.get('y',.17 if kind=='title' else .70)*H
            p=q=None
            if name:=c.get('anchor'):
                if name not in anchors:
                    raise ValueError(f"{shot['id']}: script did not emit anchor {name}")
                p=anchors[name]
                if c.get('to') and c['to'] not in anchors:
                    raise ValueError(f"{shot['id']}: script did not emit anchor {c['to']}")
                q=anchors.get(c.get('to'))
                if not p['visible'] or ('to' in c and (q is None or not q['visible'])):
                    warnings.append(f'anchor outside camera: {name}');continue
                for label,point in [(name,p),(c.get('to'),q)]:
                    if point and point.get('occluded'):
                        warnings.append(f'anchor occluded: {label}')
                dx,dy=c.get('offset',[.12,-.06]); x,y=p['x']+dx*W,p['y']+dy*H
                if q:
                    x,y=(p['x']+q['x'])/2+dx*W,(p['y']+q['y'])/2+dy*H
            bg,fg=KIND[kind]
            size=c.get('size',.062 if kind=='title' else .039)*W
            key=(c['text'],size,fg)
            if key not in self._blocks:
                self._blocks[key]=G.typeset(c['text'],size,{'thin':{'font':'Vazirmatn-Bold.ttf','color':fg}},
                                            word_gap=.22,lockup=False)
            block=self._blocks[key]
            scale=min(1,W*.73/max(1,block.w))
            if scale < .80:
                warnings.append(f"long card shrunk: {c['text']}")
            bw,bh=block.w*scale+W*.041, max(block.h*scale+W*.036,size*1.28)
            x=min(max(x,W*.067+bw/2),W*.90-bw/2)
            y,crowds=card_y(y,bh,H,alpha,(sub_y-sub_h/2)/H)
            if crowds:
                warnings.append(f'card crowds subtitle safe zone: {c["text"]}')
            rect=(x-bw/2,y-bh/2,x+bw/2,y+bh/2)
            if any(rect[0]<b[2] and rect[2]>b[0] and rect[1]<b[3] and rect[3]>b[1] for b in placed):
                warnings.append(f"card overlap: {c['text']}")
            placed.append(rect)
            if p:
                self.leader(ctx,p,q,rect,alpha)
            self.pill(ctx,x,y,bw,bh,bg,alpha)
            G.draw_block(ctx,block,x,y,scale=scale,alpha=alpha)
        if phr:
            block=phr['blk']
            self.pill(ctx,W*.483,sub_y,block.w*sub_scale+W*.059,sub_h,'#102636',.97)
            active=max((i for i,w in enumerate(phr['words']) if w['t']<=t),default=-1)
            def accent(g):
                s=G.GS()
                if g.word==active:
                    s.color='#ffd57e'
                return s
            G.draw_block(ctx,block,W*.483,sub_y,motion=accent,scale=sub_scale)
        # Discreet safe-zone footer and shot progress, independent of source footage.
        progress=min(1,max(0,t/self.duration))
        ctx.set_source_rgba(.06,.15,.21,.22);ctx.rectangle(W*.067,H*.868,W*.833,H*.0024);ctx.fill()
        ctx.set_source_rgba(.04,.39,.34,.95);ctx.rectangle(W*.90-W*.833*progress,H*.868,W*.833*progress,H*.0024);ctx.fill()

    def pill(self,ctx,x,y,w,h,bg,alpha):
        self.rounded(ctx,x,y+self.W*.005,w+self.W*.008,h+self.W*.004,'#152637',alpha*.11)
        self.rounded(ctx,x,y,w,h,bg,alpha)

    def rounded(self,ctx,x,y,w,h,bg,alpha):
        from ..v14.glyphs import rgba
        from math import pi
        r=min(h*.29,w/2,h/2)
        for px,py,start in [(x+w/2-r,y-h/2+r,-pi/2),(x+w/2-r,y+h/2-r,0),
                            (x-w/2+r,y+h/2-r,pi/2),(x-w/2+r,y-h/2+r,pi)]:
            ctx.arc(px,py,r,start,start+pi/2)
        ctx.close_path();ctx.set_source_rgba(*rgba(bg)[:3],alpha);ctx.fill()

    def leader(self,ctx,p,q,rect,alpha):
        W=self.W
        ax,ay=p['x'],p['y']
        x0,y0,x1,y1=rect
        tx,ty=((ax+q['x'])/2,(ay+q['y'])/2) if q else (ax,ay)
        eps=.012*W
        if tx<x0 or tx>x1:
            x=x0 if tx<x0 else x1
            y=max(y0+eps,min(y1-eps,ty)); elbow=(x+(.036*W if tx>x1 else -.036*W),y)
        else:
            x=max(x0+eps,min(x1-eps,tx)); y=y0 if ty<(y0+y1)/2 else y1
            elbow=(x,y+(.027*W if y==y1 else -.027*W))
        if not (x0<=tx<=x1 and y0<=ty<=y1):
            ctx.move_to(tx,ty);ctx.line_to(*elbow);ctx.line_to(x,y)
        if q:
            ctx.move_to(ax,ay);ctx.line_to(q['x'],q['y'])
        ctx.set_source_rgba(.97,.99,1,.96*alpha);ctx.set_line_width(W*.007);ctx.stroke_preserve()
        ctx.set_source_rgba(.10,.27,.34,alpha);ctx.set_line_width(W*.0024);ctx.stroke()
        for a,b in [(ax,ay)]+([(q['x'],q['y'])] if q else []):
            ctx.arc(a,b,W*.006,0,math.tau);ctx.fill()
