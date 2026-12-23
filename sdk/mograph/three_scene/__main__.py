"""Scene selftests and QA contact sheet (also available as `mograph.pro scene-sheet`)."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys

from . import HERE, TechnicalRenderer, make_renderer


def sheet(path, out=None, times='auto'):
    import cv2
    import numpy as np
    r = make_renderer(path, .5)
    if not isinstance(r, TechnicalRenderer):
        raise ValueError('scene-sheet requires a technical_explainer spec')
    if times == 'auto':
        starts = [s['t'] for s in r.cfg['shots']] + [r.duration]
        ts = [(a+b)/2 for a,b in zip(starts,starts[1:])]
    else:
        ts = [float(t) for t in times.split(',')]
    if len(ts)>80 or any(not 0<=t<r.duration for t in ts):
        raise ValueError('give at most 80 sample times within the edit')
    cols = 4 if len(ts) == 12 else min(5,len(ts))
    w,h,band = r.W,r.H,31
    result = np.full((((len(ts)+cols-1)//cols)*(h+band),cols*w,3),28,np.uint8)
    rows = []
    try:
        for k,t in enumerate(ts):
            frame,info = r.render(t)
            x,y=(k%cols)*w,(k//cols)*(h+band)
            result[y:y+h,x:x+w] = frame
            cv2.putText(result,f"{t:05.2f}  {info['shot']}",(x+9,y+h+22),cv2.FONT_HERSHEY_SIMPLEX,.44,(222,241,244),1,cv2.LINE_AA)
            rows.append({'t':t,**info})
        backend=r.browser.backend
    finally:
        r.close()
    out=Path(out or Path(path).resolve().parent/'out'/'scene_sheet.png')
    out.parent.mkdir(parents=True,exist_ok=True)
    if not cv2.imwrite(str(out),result):
        raise OSError(f'could not write {out}')
    data=dict(width=w,height=h,backend=backend,frames=rows)
    out.with_suffix('.anchors.json').write_text(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
    for row in rows:
        for issue in row['warnings']:
            print(f"{row['t']:.2f}s {row['shot']}: {issue}")
    print(f'{out} ({backend})')
    return int(any(row['warnings'] for row in rows))


def selftest():
    from .captions import card_y, chunks
    def words(text):
        return [{'w':w,'t':i*.25,'end':(i+1)*.25} for i,w in enumerate(text.split())]
    persian = words('وتر بدون مهار، کمانش جانبی می‌کند. بادبند افقی، حرکت جانبی را محدود می‌کند.')
    result = list(chunks(persian))
    assert [w for c in result for w in c] == persian and all(3 <= len(c) <= 6 for c in result)
    assert any(c[-1]['w']=='می‌کند.' and result[i+1][0]['w']=='بادبند' for i,c in enumerate(result[:-1]))
    assert list(chunks(words('صفحه جدا شد مهره آن را بست'), [{'t':0},{'t':.75}]))[0][-1]['w']=='شد'
    y,warning = card_y(788,68,1000,.55,.78)
    assert warning and y+34 <= 739
    assert not card_y(680,68,1000,1,.78)[1]
    y, warning = card_y(704,68,1000,.02,.78)
    assert not warning and y+34 <= 739
    print('Python selftests: 2 pass (Persian grouping + card gutter)',flush=True)
    return subprocess.run(['node','--test',str(HERE/'selftest.mjs')]).returncode


def main():
    from ..engine_registry import warn_if_legacy
    warn_if_legacy('three_scene', stderr=True)
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('cmd',choices=['selftest','sheet'])
    p.add_argument('spec',nargs='?')
    p.add_argument('-o','--out')
    p.add_argument('--t',default='auto')
    a=p.parse_args()
    if a.cmd=='selftest':
        return selftest()
    if not a.spec:
        p.error('sheet needs a spec')
    return sheet(a.spec,a.out,a.t)


if __name__=='__main__':
    sys.exit(main())
