"""Local cue/cut intersections. Reads an annotated edit, writes JSON to stdout."""
import argparse
from collections import Counter
import json, math
from pathlib import Path

def need(ok, msg):
    if not ok:
        raise ValueError(msg)

def number(x):
    return type(x) in (float, int) and math.isfinite(x)

def audit(doc):
    fps=doc['fps']
    need(number(fps) and fps>0,'fps must be positive and finite')
    cuts=doc['cuts']
    need(isinstance(cuts,list) and cuts,'empty cut list')
    prev=0
    for c in cuts:
        need(type(c['a']) is int and type(c['b']) is int and c['a']==prev<c['b'],'cuts must partition the timeline in frames')
        faces=c.get('faces')
        need(faces is None or (isinstance(faces,list) and all(isinstance(s,str) and s.strip() for s in faces) and len(faces)==len(set(faces))),'faces must be a list of distinct role names or null')
        prev=c['b']
    lines=doc['lines']
    need(isinstance(lines,list) and lines,'empty cue list')
    out=[]; total=Counter(); flags=[]; prior=None; last_end=0
    for i,row in enumerate(lines,1):
        s,e,role=row['s'],row['e'],row['role']
        need(number(s) and number(e) and 0<=s<e<=prev/fps+1e-6,'cue time outside edit')
        need(isinstance(role,str) and role.strip(),'missing role')
        need(type(row.get('off',False)) is bool,'off must be boolean')
        need(prior is None or s>=prior['s'],'cues must be sorted by start time')
        coverage=Counter()
        pieces=[]
        for j,c in enumerate(cuts,1):
            a=max(s,c['a']/fps);b=min(e,c['b']/fps)
            if b-a<=1e-9:continue
            faces=c.get('faces')
            if row.get('off'): what='offscreen'
            elif faces is None: what='unknown'
            elif not faces: what='insert'
            elif role not in faces: what='other'
            elif len(faces)>1: what='shared'
            else: what='speaker'
            coverage[what]+=b-a
            total[what]+=b-a
            pieces.append(dict(shot=j,s=round(a,6),e=round(b,6),view=what,faces=faces))
        need(pieces and abs(sum(coverage.values())-(e-s))<1e-5,'cue not covered')
        onset=pieces[0]['view']
        whole=onset if len(coverage)==1 else 'mixed'
        notes=[]
        if 'unknown' in coverage:notes.append('verify_annotation')
        if s<last_end-1e-6:notes.append('overlap_heard_together')
        if not row.get('off'):
            if whole=='other':notes.append('only_other_face')
            elif onset=='other':notes.append('starts_on_other')
            if prior and prior['role']!=role and prior['whole']==whole=='other' and role in prior['pieces'][-1]['faces'] and prior['role'] in pieces[0]['faces']:
                notes.append('both_turns_reversed')
        if notes:flags.append(dict(n=i,at=round(s,5),notes=notes))
        prior=dict(n=i,role=role,s=s,e=e,first=onset,whole=whole,pieces=pieces)
        out.append(prior);last_end=max(last_end,e)
    return dict(cues=out,review=flags,seconds_by_cue={k:round(v,5) for k,v in total.items()},whole=dict(Counter(o['whole'] for o in out)))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('input',type=Path)
    f=p.parse_args().input
    try:
        doc=json.loads(f.read_text(encoding='utf-8-sig'))
        print(json.dumps(audit(doc),ensure_ascii=False,indent=2))
    except (KeyError,TypeError,ValueError,OSError) as err:
        p.error(str(err))
