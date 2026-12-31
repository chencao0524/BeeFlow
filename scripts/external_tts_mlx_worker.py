#!/usr/bin/env python3
"""Host-side generic Qwen3-TTS worker. Model and voice generation stay outside the sandbox."""
from __future__ import annotations
import argparse, datetime as dt, hashlib, json, os, subprocess as sp, tempfile, time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = 'beeflow.external-tts-mlx/1'
LEGACY_SCHEMA = 'beeflow.pm-tts-mlx/1'
MODEL_ID = 'Qwen3-TTS-12Hz-1.7B-Base-8bit'
DEFAULT_PYTHON = ROOT.parent / 'BeeModel/var/environments/media-gen-legacy/audio/tts2.venv/bin/python'
DEFAULT_MODEL = Path('/Volumes/Model/models/hub/models--mlx-community--Qwen3-TTS-12Hz-1.7B-Base-8bit/snapshots/e7dd0585652209fa0d7783659aad4e8a324de11c')
DEFAULT_QUEUE = ROOT / 'workspace/.runtime/pm-tts-mlx/jobs'


def now(): return dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')
def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
    return h.hexdigest()
def atomic_json(path: Path, value: Any):
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile('w',encoding='utf-8',dir=path.parent,prefix='.'+path.name+'.',delete=False) as f:
        tmp=Path(f.name); json.dump(value,f,ensure_ascii=False,indent=2); f.write('\n'); f.flush(); os.fsync(f.fileno())
    os.replace(tmp,path)
def inside(root: Path, value: str, must=False):
    if not isinstance(value,str) or not value or Path(value).is_absolute(): raise ValueError('路径必须是项目相对路径')
    raw=root/value; path=raw.resolve()
    if root not in path.parents and path != root: raise ValueError('路径越过项目根目录')
    if raw.is_symlink(): raise ValueError('worker 拒绝符号链接输入')
    if must and not path.is_file(): raise ValueError('文件不存在 '+value)
    return path
def check_sha(path, expected):
    if not isinstance(expected,str) or len(expected)!=64 or sha(path)!=expected: raise ValueError('输入 SHA-256 不匹配 '+str(path))
def probe(py):
    code="import json,mlx.core as mx; print(json.dumps({'metal_available':bool(mx.metal.is_available()),'device':str(mx.default_device()),'info':mx.device_info()},ensure_ascii=False))"
    p=sp.run([str(py),'-B','-c',code],capture_output=True,text=True,timeout=45)
    if p.returncode: raise RuntimeError('MLX 设备探测失败: '+(p.stderr.strip() or 'unknown error'))
    try: out=json.loads(p.stdout.strip().splitlines()[-1])
    except (ValueError,IndexError) as e: raise RuntimeError('MLX 设备探测返回无效结果') from e
    if out.get('metal_available') is not True or not str(out.get('device','')).startswith('Device(gpu'): raise RuntimeError('宿主机没有可用的 Metal GPU: '+json.dumps(out,ensure_ascii=False))
    return out

def claim(job):
    try: fd=os.open(job/'claim.lock',os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    except FileExistsError: return False
    os.close(fd); return True

def parse(job,root,model):
    r=json.loads((job/'request.json').read_text(encoding='utf-8'))
    if r.get('schema') not in (SCHEMA, LEGACY_SCHEMA) or r.get('provider') not in ('external-tts-mlx','pm-tts-mlx') or r.get('job_id')!=job.name: raise ValueError('job schema、provider 或 job_id 不匹配')
    if r.get('model_id') not in (None, model.name, MODEL_ID): raise ValueError('request 的 model_id 与 worker 配置不匹配')
    ins=r.get('inputs')
    if not isinstance(ins,dict) or 'segments' not in ins or 'ref_audio' not in ins: raise ValueError('需要 segments 和 ref_audio 输入')
    for key in ('segments','ref_audio'):
        item=ins[key]
        if not isinstance(item,dict): raise ValueError('输入格式无效 '+key)
        p=inside(root,item.get('path',''),True); check_sha(p,item.get('sha256'))
    if Path(ins['segments']['path']).suffix.lower()!='.json': raise ValueError('segments 必须是 JSON 文件')
    out=inside(root,r.get('output_dir','')); out.mkdir(parents=True,exist_ok=True)
    return r

RUNNER = r'''import hashlib,json,subprocess,sys
from pathlib import Path
import numpy as np, soundfile as sf
from mlx_audio.tts.utils import load_model
model_path,ref_audio,segments_path,out_dir,temp,maxc=sys.argv[1:7]
out=Path(out_dir); out.mkdir(parents=True,exist_ok=True); temp=float(temp); maxc=float(maxc)
segments=json.loads(Path(segments_path).read_text(encoding='utf-8')); segments=segments.get('segments',segments) if isinstance(segments,dict) else segments
ref24=out/'.pm-ref-24k.wav'; subprocess.run(['ffmpeg','-v','error','-y','-i',ref_audio,'-ar','24000','-ac','1','-c:a','pcm_s24le',str(ref24)],check=True)
ref_text=sys.argv[7] if len(sys.argv)>7 and sys.argv[7] else ''
model=load_model(model_path); all_audio=[]; rows=[]
for i,row in enumerate(segments,1):
    text=row['text'].strip(); cfg=dict(text=text,ref_audio=str(ref24),ref_text=ref_text,lang_code='chinese',temperature=temp,max_tokens=max(200,int(len(text)*maxc)),verbose=False)
    parts=[np.asarray(x.audio).reshape(-1) for x in model.generate(**cfg)]; wav=np.concatenate(parts)
    # A decoder can return a tiny non-empty waveform when generation stopped
    # early. Treat that as a failed segment instead of accepting a truncated
    # sentence. The lower bound is deliberately conservative so natural pauses
    # remain possible while 0.3 s artifacts cannot pass the pipeline.
    min_seconds = max(0.7, len(text) * 0.10)
    if not np.isfinite(wav).all() or len(wav) < int(model.sample_rate * min_seconds):
        raise RuntimeError(f'bad audio segment {i}: {len(wav)/model.sample_rate:.3f}s < {min_seconds:.3f}s')
    peak=float(np.max(np.abs(wav))); wav*=min(1.0,0.92/peak) if peak>0 else 1.0
    seg=out/'segments'/('%02d.wav'%i); seg.parent.mkdir(parents=True,exist_ok=True); sf.write(seg,wav,model.sample_rate,subtype='PCM_24')
    pause=float(row.get('pause_after',0.0)); rows.append({'index':i,'text':text,'seconds':round(len(wav)/model.sample_rate,3),'pause_after':pause,'sha256':hashlib.sha256(seg.read_bytes()).hexdigest()}); all_audio.append(wav)
    if pause: all_audio.append(np.zeros(int(round(pause*model.sample_rate)),dtype=np.float32)
course=np.concatenate(all_audio); sf.write(out/'course.wav',course,model.sample_rate,subtype='PCM_24'); subprocess.run(['ffmpeg','-v','error','-y','-i',str(out/'course.wav'),'-c:a','aac','-b:a','192k',str(out/'course.m4a')],check=True)
(out/'manifest.json').write_text(json.dumps({'voice':sys.argv[8] if len(sys.argv)>8 and sys.argv[8] else 'reference','ref_text':sys.argv[7] if len(sys.argv)>7 else '', 'model':model_path,'sample_rate':model.sample_rate,'segments':rows,'duration':round(len(course)/model.sample_rate,3)},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
'''
# fix a typo-safe runner source before execution
RUNNER = RUNNER.replace("all_audio.append(np.zeros(int(round(pause*model.sample_rate)),dtype=np.float32)", "all_audio.append(np.zeros(int(round(pause*model.sample_rate)),dtype=np.float32))")

def run(job,root,py,model,device):
    if not claim(job): return {'status':'busy','job_id':job.name}
    started=now()
    try:
        r=parse(job,root,model); out=inside(root,r['output_dir']); inputs=r['inputs']; seg=inside(root,inputs['segments']['path'],True); ref=inside(root,inputs['ref_audio']['path'],True)
        if (out/'course.wav').exists(): raise ValueError('输出已存在，请使用新的 job_id')
        atomic_json(job/'status.json',{'status':'running','job_id':job.name,'started':started})
        params=r.get('params',{})
        cmd=[str(py),'-B','-c',RUNNER,str(model),str(ref),str(seg),str(out),str(params.get('temperature',0.72)),str(params.get('max_tokens_per_char',7.0)), str(params.get('ref_text','')), str(params.get('voice_label','reference'))]
        env=dict(os.environ,HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',PYTHONDONTWRITEBYTECODE='1')
        with (job/'worker.log').open('x',encoding='utf-8') as log: p=sp.run(cmd,cwd=root,env=env,stdout=log,stderr=sp.STDOUT)
        if p.returncode or not (out/'course.wav').is_file() or not (out/'course.wav').stat().st_size: raise RuntimeError('TTS 推理失败，见 worker.log')
        receipt={'schema':SCHEMA,'status':'done','job_id':job.name,'provider':'external-tts-mlx','model_id':MODEL_ID,'voice_label':params.get('voice_label','reference'),'started':started,'finished':now(),'output':str((out/'course.wav').relative_to(root)),'output_sha256':sha(out/'course.wav'),'output_m4a':str((out/'course.m4a').relative_to(root)) if (out/'course.m4a').is_file() else None,'ref_audio_sha256':sha(ref),'device':device}
        atomic_json(job/'receipt.json',receipt); atomic_json(job/'status.json',{'status':'done','job_id':job.name,'finished':receipt['finished']}); atomic_json(out/'external-tts-mlx-receipt.json',receipt); atomic_json(out/'pm-tts-mlx-receipt.json',receipt); return receipt
    except Exception as e:
        failed={'schema':SCHEMA,'status':'failed','job_id':job.name,'started':started,'finished':now(),'error':str(e)}; atomic_json(job/'receipt.json',failed); atomic_json(job/'status.json',failed); return failed
    finally:
        try: (job/'claim.lock').unlink()
        except FileNotFoundError: pass

def main(argv=None):
    ap=argparse.ArgumentParser(); ap.add_argument('--root',type=Path,default=ROOT); ap.add_argument('--queue',type=Path,default=DEFAULT_QUEUE); ap.add_argument('--python',dest='python_path'); ap.add_argument('--model',dest='model_path'); ap.add_argument('--poll',type=float,default=2.0); ap.add_argument('--once',action='store_true'); ap.add_argument('--skip-probe',action='store_true'); a=ap.parse_args(argv)
    root=a.root.expanduser().resolve(); py=Path(a.python_path or os.environ.get('BEEFLOW_PM_TTS_PYTHON',DEFAULT_PYTHON)).expanduser(); model=Path(a.model_path or os.environ.get('BEEFLOW_PM_TTS_MODEL',DEFAULT_MODEL)).expanduser().resolve(); queue=a.queue.expanduser().resolve()
    if not py.is_file() or not os.access(py,os.X_OK): raise SystemExit('找不到 TTS Python: '+str(py))
    if not (model/'model.safetensors').is_file(): raise SystemExit('找不到 TTS 模型: '+str(model))
    queue.mkdir(parents=True,exist_ok=True); device=None if a.skip_probe else probe(py); print(json.dumps({'worker':'external-tts-mlx','queue':str(queue),'python':str(py),'model':str(model),'model_id':MODEL_ID,'device':device},ensure_ascii=False),flush=True)
    while True:
        found=False
        for job in sorted(queue.iterdir()):
            if job.is_dir() and (job/'request.json').is_file() and not (job/'receipt.json').is_file(): found=True; result=run(job,root,py,model,device); print(json.dumps(result,ensure_ascii=False),flush=True); break
        if a.once: return 0 if not found or result.get('status')=='done' else 1
        if not found: time.sleep(max(0.2,a.poll))
if __name__=='__main__':
    try: raise SystemExit(main())
    except (ValueError,RuntimeError) as e: raise SystemExit(str(e))
