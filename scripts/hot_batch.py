#!/usr/bin/env python3
"""Hard gates for multi-topic hot-board production batches."""
import argparse, json, sys, hashlib, re, subprocess
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from topic_sources import normalize_source, source_label

ROOT=Path(__file__).resolve().parents[1]
SPACE=ROOT/'workspace'

def fail(msg):
    print('FAIL  '+msg)
    return False

def load(path):
    if not path.is_file(): raise ValueError('缺文件 '+str(path))
    return json.loads(path.read_text(encoding='utf-8'))

def batch(name):
    if not name or '/' in name or '..' in name: raise ValueError('批次名必须是单层目录')
    p=SPACE/'batches'/name
    if not p.is_dir(): raise ValueError('批次不存在 '+name)
    return p

def check(name):
    b=batch(name)
    errors=[]
    try:
        pool=load(b/'docs/热点选题池.json')
        scripts=load(b/'docs/film/scripts.json')
        evidence=load(b/'docs/film/evidence.json')
        preflight=load(b/'docs/film/preflight.json')
    except (OSError,ValueError,json.JSONDecodeError) as e:
        print('FAIL  '+str(e)); return 2
    candidates=pool.get('candidates')
    try:
        batch_source = normalize_source(pool.get('source', 'douyin'))
    except ValueError as exc:
        print('FAIL  '+str(exc)); return 1
    if not isinstance(candidates,list) or not 5<=len(candidates)<=10:
        errors.append('热点候选必须是 5–10 个，当前 '+str(len(candidates) if isinstance(candidates,list) else '无效'))
    ids=[x.get('id') for x in candidates] if isinstance(candidates,list) else []
    if len(set(ids))!=len(ids) or any(not isinstance(x,str) or not x for x in ids): errors.append('候选 id 重复或为空')
    script_ids=[x.get('id') for x in scripts] if isinstance(scripts,list) else []
    if script_ids!=ids: errors.append('独立脚本 id 必须按候选池逐条对应，候选=%s 脚本=%s'%(ids,script_ids))
    if preflight.get('expected')!=len(ids): errors.append('preflight.expected 必须等于候选数')
    if pool.get('production_count')!=len(ids): errors.append('production_count 必须等于候选数，禁止单选降级')
    if not isinstance(evidence,dict): errors.append('film/evidence.json 必须是按 id 索引的对象')
    for i,c in enumerate(candidates):
        vid=c.get('id')
        if vid not in evidence: errors.append(vid+' 缺热点证据')
        else:
            e=evidence[vid]
            for k in ('kind','platform','term','value','scope','at','url','proof'):
                if not e.get(k): errors.append(vid+' 证据缺 '+k)
            try:
                candidate_source = normalize_source(c.get('source_key') or c.get('platform') or batch_source, allow_all=False)
                evidence_source = normalize_source(e.get('source_key') or e.get('platform'), allow_all=False)
            except ValueError as exc:
                errors.append(vid+' 证据平台无效：'+str(exc))
                candidate_source = evidence_source = None
            if batch_source != 'all' and candidate_source != batch_source:
                errors.append(vid+' 候选平台与批次 source 不一致')
            if candidate_source and evidence_source != candidate_source:
                errors.append(vid+' 证据平台与候选平台不一致')
            proof=b/e.get('proof','')
            if not proof.is_file(): errors.append(vid+' 证据快照不存在 '+str(e.get('proof')))
            else:
                try:
                    snap=load(proof)
                    row=snap
                    for key in e.get('row',[]): row=row[key] if isinstance(row,dict) else row[int(key)]
                    if e.get('term') not in json.dumps(row,ensure_ascii=False) or e.get('value') not in json.dumps(row,ensure_ascii=False):
                        errors.append(vid+' 证据 term/value 与快照行不一致')
                except Exception as ex: errors.append(vid+' 证据快照不可读 '+str(ex))
        d=b/'docs/videos'/vid
        if not d.is_dir(): errors.append(vid+' 缺独立任务目录')
    if errors:
        for e in errors: print('FAIL  '+e)
        print('热点候选  %d/%d  · 独立任务 %d/%d'%(len(candidates),len(candidates),sum(x in script_ids for x in ids),len(ids)))
        return 1
    print('PASS  热点候选 %d/%d  · 独立任务 %d/%d'%(len(ids),len(ids),len(script_ids),len(ids)))
    if batch_source == 'all':
        detail = '全网多源'
    else:
        detail = source_label(batch_source)
    print(f'PASS  每条都有{detail}榜单证据、独立目录和脚本，未发生单选降级')
    return 0

def status(name):
    b=batch(name)
    pool=load(b/'docs/热点选题池.json')
    ids=[x['id'] for x in pool.get('candidates',[])]
    done=0
    for vid in ids:
        d=b/'artifacts/delivery'/vid
        if d.is_dir() and any(d.glob('*.mp4')): done+=1
    print('成片 %d/%d'%(done,len(ids)))
    print('候选与任务 %d/%d'%(len(ids),len(ids)))
    return 0


def production_status(name):
    b=batch(name)
    pool=load(b/'docs/热点选题池.json'); ids=[x['id'] for x in pool.get('candidates',[])]
    def count(fn): return sum(1 for vid in ids if fn(vid))
    def tts(vid):
        jobs=ROOT/'workspace/.runtime/pm-tts-mlx/jobs'
        receipts=sorted(jobs.glob(f'hot-batch-{vid}-tts-v*/receipt.json'), key=lambda p:p.stat().st_mtime, reverse=True)
        for p in receipts:
            try:
                if load(p).get('status')=='done' and load(p).get('output'):
                    return True
            except Exception:
                continue
        return False
    stages={
      'topic_evidence': len(ids) if check(name)==0 else 0,
      'script': count(lambda v:(b/'docs/videos'/v/'script.md').is_file()),
      'preflight': len(ids) if (b/'artifacts/preflight/plan-01/结果.txt').is_file() and '可进入下一步' in (b/'artifacts/preflight/plan-01/结果.txt').read_text(encoding='utf-8') else 0,
      'audio': count(tts),
      'visual': count(lambda v:any((b/'artifacts/runs'/v/'frames').glob('*.png')) if (b/'artifacts/runs'/v/'frames').is_dir() else False),
      'render': count(lambda v:any((b/'artifacts/delivery'/v).glob('*.mp4')) if (b/'artifacts/delivery'/v).is_dir() else False),
      'technical_qa': count(lambda v: (lambda p: p.is_file() and (lambda d: d.get('status', d.get('state')) in ('pass','通过','accept'))(load(p)))(b/'artifacts/qa'/v/'review.json')),
      'creative_qa': 0,
      'delivery': count(lambda v:any((b/'artifacts/delivery'/v).glob('*.mp4')) and any((b/'artifacts/delivery'/v).glob('*封面*.png')) if (b/'artifacts/delivery'/v).is_dir() else False)
    }
    for stage,n in stages.items(): print(f'{stage}: {n}/{len(ids)}')
    if (b/'docs/film/pipeline.json').is_file():
        print('固定流程状态请使用 ./beeflow pipeline status '+name)
    return stages,ids

def production_gate(name,stage):
    stages,ids=production_status(name)
    order=['topic_evidence','script','preflight','audio','visual','render','technical_qa','creative_qa','delivery']
    if stage not in order: print('FAIL  未知阶段 '+stage); return 2
    idx=order.index(stage)
    bad=[s for s in order[:idx+1] if stages.get(s,0)!=len(ids)]
    if bad:
        print('FAIL  阶段门禁未通过：'+'、'.join(bad)); return 1
    print('PASS  '+stage+' 门禁通过 '+str(len(ids))+'/'+str(len(ids))); return 0

def audio_submit(name, ref_audio, voice_label='reference', selected_video=None):
    """Create one GPU TTS request per video after all planning gates pass."""
    b=batch(name)
    if (b/'docs/film/pipeline.json').is_file():
        ids = [selected_video] if selected_video else [row['id'] for row in load(b/'docs/热点选题池.json').get('candidates', [])]
        for vid in ids:
            gate=subprocess.run([sys.executable,str(ROOT/'scripts/production_pipeline.py'),'gate',name,'pilot','--include-current','--video',vid],cwd=ROOT)
            if gate.returncode != 0:
                print('FAIL  '+vid+' 尚未通过 pilot，未提交该视频 TTS')
                return 1
    elif production_gate(name,'preflight') != 0:
        return 1
    ref=(b/ref_audio).resolve()
    if not ref.is_file() or b not in ref.parents: print('FAIL  参考音频必须是批次内文件'); return 2
    pool=load(b/'docs/热点选题池.json'); scripts=load(b/'docs/film/scripts.json')
    queue=ROOT/'workspace/.runtime/pm-tts-mlx/jobs'; queue.mkdir(parents=True,exist_ok=True)
    def sha(p):
        h=hashlib.sha256(); h.update(p.read_bytes()); return h.hexdigest()
    for row in scripts:
        if selected_video and row['id'] != selected_video:
            continue
        vid=row['id']; run=b/'artifacts/runs'/vid; run.mkdir(parents=True,exist_ok=True)
        seg=run/'segments.json'
        seg.write_text(json.dumps({'segments':[{'text':t,'pause_after':0.35 if i<len(row['groups'])-1 else 0.9} for i,t in enumerate(row['groups'])]},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        existing=sorted(queue.glob(f'hot-batch-{vid}-tts-v*/receipt.json'), key=lambda p:p.stat().st_mtime, reverse=True)
        if any(load(p).get('status')=='done' and load(p).get('output') for p in existing):
            print('SKIP  '+vid+' 已有成功 TTS 回执'); continue
        versions=[]
        for p in existing:
            m=re.search(r'-tts-v(\d+)/receipt\.json$',str(p))
            if m: versions.append(int(m.group(1)))
        version=(max(versions)+1) if versions else 1
        job_id=f'hot-batch-{vid}-tts-v{version}'; job=queue/job_id; job.mkdir(parents=True,exist_ok=True)
        if (job/'receipt.json').is_file(): print('SKIP  '+job_id+' 已有回执'); continue
        req={'schema':'beeflow.external-tts-mlx/1','job_id':job_id,'provider':'external-tts-mlx','model_id':None,
             'inputs':{'segments':{'path':str(seg.relative_to(ROOT)),'sha256':sha(seg)},'ref_audio':{'path':str(ref.relative_to(ROOT)),'sha256':sha(ref)}},
             'output_dir':str((run/'tts-output-v1').relative_to(ROOT)),
             'params':{'temperature':0.72,'max_tokens_per_char':7.0,'ref_text':'','voice_label':voice_label}}
        (job/'request.json').write_text(json.dumps(req,ensure_ascii=False,indent=2)+'\n',encoding='utf-8'); print('SUBMIT '+job_id)
    return 0

def next_stage(name):
    stages,ids=production_status(name)
    order=['topic_evidence','script','preflight','audio','visual','render','technical_qa','creative_qa','delivery']
    for s in order:
        if stages.get(s,0)!=len(ids):
            commands={
              'topic_evidence':f'./beeflow hot-batch check {name}',
              'script':f'./beeflow film preflight {name}',
              'preflight':f'./beeflow film preflight {name} --save plan-01',
              'audio':f'./beeflow hot-batch audio-submit {name} --ref-audio <批次内参考音频>',
              'visual':'按逐条脚本生成 frames/，完成后运行 hot-batch status',
              'render':'合成每条 MP4 并放入 artifacts/delivery/video-xx/',
              'technical_qa':'对每条 MP4 运行 film inspect --verify',
              'creative_qa':'完成静音看、独听和原速合看，写入逐片复核',
              'delivery':f'./beeflow hot-batch status {name}'
            }
            print('NEXT  '+s+'\n'+commands[s]); return 0
    print('DONE  全部阶段通过'); return 0
def main():
    ap=argparse.ArgumentParser()
    sub=ap.add_subparsers(dest='cmd',required=True)
    for cmd in ('check','status','gate','audio-submit','next'):
        p=sub.add_parser(cmd); p.add_argument('batch')
        if cmd=='gate': p.add_argument('stage')
        if cmd=='audio-submit':
            p.add_argument('--ref-audio',required=True)
            p.add_argument('--voice-label',default='reference')
            p.add_argument('--video')
    a=ap.parse_args()
    try:
        if a.cmd=='check': return check(a.batch)
        if a.cmd=='status': production_status(a.batch); return 0
        if a.cmd=='gate': return production_gate(a.batch,a.stage)
        if a.cmd=='audio-submit': return audio_submit(a.batch,a.ref_audio,a.voice_label,a.video)
        return next_stage(a.batch)
    except (OSError,ValueError,json.JSONDecodeError) as e:
        print('FAIL  '+str(e)); return 2
if __name__=='__main__': sys.exit(main())
