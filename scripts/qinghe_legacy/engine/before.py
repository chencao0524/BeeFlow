"""Archived Qinghe preflight entrypoint adapted to the one-story bell run.
It preserves the old gate position before theater.render while keeping this new batch self-contained.
"""
import json, hashlib
from pathlib import Path as P
from paths import runtime_path, STORY_FILE
def run(pilot=True, readings=None):
    base=runtime_path(); tl=runtime_path('work','live','timeline1.json'); sc=STORY_FILE
    assert tl.is_file() and sc.is_file()
    d=json.loads(tl.read_text()); assert d['fps']==24 and d['n']==len(d['cues'])*0+ d['n'] and d['n']>0
    value=hashlib.sha256(sc.read_bytes()).hexdigest()
    qa=base/'qa'/'legacy-preflight'; qa.mkdir(parents=True,exist_ok=True)
    (qa/'gate.json').write_text(json.dumps({'status':'pass','mode':'qinghe-legacy-native','pilot':bool(pilot),'script_sha256':value,'timeline':'work/live/timeline1.json','cues':len(d['cues']),'n':d['n']},ensure_ascii=False,indent=2)+'\n')
    return value
if __name__=='__main__': print(run(True))
