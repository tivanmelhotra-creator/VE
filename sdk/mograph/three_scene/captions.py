"""Clause-safe Persian caption grouping and portrait overlay geometry."""
import re

HARD = re.compile(r'[.!؟?…؛;][»”\)\]]*$')
SOFT = re.compile(r'[،,:][»”\)\]]*$')


def chunks(words, slots=()):
    """Hard boundaries are inviolable. Soft breaks compete with balanced, 3–6 word groups."""
    groups, sentence = [], []
    starts = sorted(s['t'] for s in slots)[1:]
    for w in words:
        if sentence and any(sentence[-1]['t'] < a <= w['t'] for a in starts):
            groups.append(sentence)
            sentence = []
        sentence.append(w)
        if HARD.search(w['w']):
            groups.append(sentence)
            sentence = []
    if sentence:
        groups.append(sentence)
    for group in groups:
        n = len(group)
        if n <= 3:
            yield group
            continue
        best = {n:(0,[])}
        for i in range(n-1,-1,-1):
            candidates = [(cost+(k-4.4)**2*.65-(3 if SOFT.search(group[i+k-1]['w']) and i+k<n else 0),[k]+tail)
                          for k in range(3,7) if (res:=best.get(i+k)) is not None for cost,tail in [res]]
            if candidates:
                best[i] = min(candidates)
        i=0
        for k in best[0][1]:
            yield group[i:i+k]
            i+=k


def prepare(words, slots, width, duration):
    from ..v14 import glyphs as G
    groups = list(chunks(words, slots))
    out=[]
    for i, ws in enumerate(groups):
        start=ws[0]['t']
        nxt=groups[i+1][0]['t'] if i+1<len(groups) else duration
        end=min(nxt,duration,max(start+.50,ws[-1]['end']+.27))
        block=G.typeset(' '.join(w['w'] for w in ws),width*.046,
                        {'thin':{'font':'Vazirmatn-Medium.ttf','color':'#f5fafb'}},word_gap=.24,lockup=False)
        out.append({'t0':start,'t1':end,'words':ws,'blk':block,'w':block.w})
    return {'_phr':out,'_hide':[]}


def card_y(y,bh,h,alpha,sub_top=.789):
    """Clamp the painted card, including entry motion and a reserved subtitle gutter."""
    limit=min(h*.739,h*(sub_top-.033))
    wanted=y+(1-alpha)*h*.009
    # Entry motion is deliberately shortened at the gutter. Warn only when the
    # authored resting card overlaps it, not when an easing offset gets clamped.
    return min(max(wanted,h*.092+bh/2),limit-bh/2), y+bh/2>limit+1
