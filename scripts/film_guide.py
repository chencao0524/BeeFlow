"""Provider-neutral shot records. A plan never renders or uploads anything."""
import argparse
import hashlib
import json
import os
from fractions import Fraction
from pathlib import Path
import subprocess as sp
import tempfile
import time
from datetime import datetime

ROOT = Path(__file__).resolve().parents[1]
MODES = {
    'first': ('first',),
    # Audio-conditioned image-to-video. The audio is an input condition for
    # the host GPU worker, not a replacement for the final course sound track.
    'first-audio': ('first', 'audio'),
    'first-last': ('first', 'last'),
    'motion-first': ('first', 'motion'),
    'motion-first-last': ('first', 'motion', 'last'),
}
# Providers are trusted code in BeeFlow. A manifest cannot supply programs or URLs.
PROVIDERS = {
    'local-ltx': dict(modes=tuple(MODES), engine='ltx-2.5-mlx-q8-fixed', online=False),
    # The host worker owns MLX and the model environment. BeeFlow only writes
    # a signed-by-hash job manifest and optionally waits for its receipt.
    'external-ltx-mlx': dict(modes=('first', 'first-audio'), engine='ltx-2.5-mlx-q8-fixed', online=False),
    'bundle': dict(modes=tuple(MODES), engine='manifest-only', online=False),
}

def check(ok, msg):
    if not ok:
        raise ValueError(msg)

def digest(p):
    h = hashlib.sha256()
    with p.open('rb') as file:
        for block in iter(lambda: file.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()

def save(path, obj):
    with path.open('x', encoding='utf8') as file:
        print(json.dumps(obj, ensure_ascii=False, indent=2), file=file)

def atomic_save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile('w', encoding='utf8', dir=path.parent,
                                     prefix='.'+path.name+'.', delete=False) as file:
        temp=Path(file.name)
        print(json.dumps(obj, ensure_ascii=False, indent=2), file=file)
        file.flush()
        os.fsync(file.fileno())
    os.replace(temp, path)

def media(p, role):
    # The motion plate is silent. No audio input, network or automatic scaling of time.
    cmd = ['ffprobe', '-v', 'error', '-protocol_whitelist', 'file',
           '-count_frames', '-show_entries',
           'stream=codec_type,width,height,nb_read_frames,avg_frame_rate,time_base,codec_name,pix_fmt:'
           'stream_side_data=rotation:frame=best_effort_timestamp',
           '-of', 'json', str(p)]
    r = sp.run(cmd, capture_output=True, text=True)
    check(not r.returncode and not r.stderr.strip(), '媒体读回失败 '+p.name)
    data = json.loads(r.stdout)
    tracks = data['streams']
    check(len(tracks) == 1 and tracks[0]['codec_type'] == 'video', '请使用单画面流的静音预演或单张图片')
    t = tracks[0]
    check(not any(d.get('rotation') for d in t.get('side_data_list', [])), '先将旋转实际写入素材再核机位')
    n = int(t['nb_read_frames'])
    check(n > 0 and n == len(data.get('frames', [])), '媒体未完整解码')
    fmt = t.get('pix_fmt','')
    alpha = fmt in ('rgba','abgr','bgra','argb','pal8') or fmt.startswith(('yuva','gbrap','ya','rgba64','bgra64'))
    if role=='layer':
        check(alpha,'透明层未保留 alpha')
    elif alpha:
        # An opaque RGBA file is fine. Reject transparent foreground props so
        # ffmpeg or PIL cannot accidentally discard the actor and background.
        test = ['ffmpeg','-nostdin','-v','error','-protocol_whitelist','file','-i',str(p),
                '-vf','format=rgba,alphaextract','-pix_fmt','gray','-f','rawvideo','pipe:1']
        with sp.Popen(test, stdout=sp.PIPE) as ff:
            total = 0
            transparent = False
            for block in iter(lambda: ff.stdout.read(1024*1024),b''):
                total += len(block)
                transparent |= block.count(b'\xff') != len(block)
            check(ff.wait()==0 and total==t['width']*t['height']*n and not transparent,
                  '请先将透明层合成为完整画面')
    if role not in ('motion','layer'):
        check(n == 1 and t['codec_name'] in ('png','mjpeg','webp'), '起止帧须是 PNG、JPEG 或 WebP 单图')
    else:
        # Matroska rounds to milliseconds. Allow the nearest tick, never
        # a missing, duplicated, reordered or variable-rate presentation.
        try:
            unit = Fraction(t['time_base'])
            rate = Fraction(t['avg_frame_rate'])
            pts = [int(frame['best_effort_timestamp']) for frame in data['frames']]
        except (KeyError, ValueError, ZeroDivisionError) as err:
            raise ValueError('无法读取预演帧时钟') from err
        check(unit>0 and rate>0 and all(a<b for a,b in zip(pts,pts[1:])), '预演时钟不连续')
        check(all(abs((tick-pts[0])*unit-i/rate) <= unit/2 for i,tick in enumerate(pts)),
              '预演时间戳与恒定帧率不符，请先检查丢帧与变速')
    return dict(width=t['width'], height=t['height'], count=n, codec=t['codec_name'],
                fps=t['avg_frame_rate'] if role in ('motion','layer') else None)

def build(root, spec, inside, token, provider, mode=None):
    check(provider in PROVIDERS, '未知适配器')
    cap = PROVIDERS[provider]
    check(cap.get('online') is False, '此入口仅允许本机执行')
    check(isinstance(spec, dict) and spec.get('schema')=='beeflow.guide/1', '镜头清单版本不符')
    check(set(spec) <= {'schema','shot','inputs','mode','width','height','frames','fps','seed','checks','notes'},
          '清单含未知字段，模型连接配置不放在镜头里')
    requested = spec['mode']
    use = mode if mode is not None else requested
    check(requested in MODES and use in cap['modes'], '输入组合不支持，请明确改试验模式')
    shot = token(spec['shot'])
    check(isinstance(spec.get('notes',''),str), '备注须为文字')
    w,h,n,fps,seed = (spec[k] for k in ('width','height','frames','fps','seed'))
    check(all(type(v) is int and v>0 for v in (w,h,n,fps)) and n>1, '画幅、帧数、帧率必须是正整数')
    check(type(seed) is int and 0<=seed<2**31, '种子必须是非负 31 位整数')
    if provider == 'local-ltx':
        check(w%32==h%32==0 and (n-1)%8==0, '本地模型需要宽高为 32 倍数且帧数为 8k+1，未改时间线')
    checks = spec['checks']
    check(isinstance(checks,list) and checks, '请写清验收的时点与动作')
    for row in checks:
        check(isinstance(row,dict) and set(row)=={'frame','expect'} and
              type(row.get('frame')) is int and 0<=row['frame']<n and
              isinstance(row.get('expect'),str) and row['expect'].strip(), '验收帧越界或缺预期')
    check(any(0 < r['frame'] < n-1 for r in checks), '至少检查一个中间时刻')
    input_set=spec['inputs']
    roles=('prompt',)+MODES[use]
    check(isinstance(input_set,dict) and not set(input_set)-{'prompt','first','last','motion','audio'},'未知素材角色')
    sources={}
    for k in roles:
        check(k in input_set, '缺少 '+k+' 输入，未回退到其他模式')
        entry=input_set[k]
        check(isinstance(entry,dict) and set(entry)=={'path','sha256'} and isinstance(entry['path'],str),
              '每个输入都要指定批次内路径和 SHA-256')
        path=inside(root,entry['path'])
        check(path.is_file() and path.stat().st_size and digest(path)==entry['sha256'], '输入已变化或缺失 '+k)
        row={**entry,'path':str(path.relative_to(root)),'bytes':path.stat().st_size}
        if k=='prompt':
            check(path.suffix=='.txt' and path.stat().st_size<=65536 and path.read_text().strip(), '需要非空本地提示词')
        elif k=='audio':
            check(path.suffix.lower() in ('.wav','.m4a','.mp3','.flac'), 'audio 需要 WAV、M4A、MP3 或 FLAC')
        else:
            info=media(path,k)
            check(info['width']*h==info['height']*w, '素材宽高比与镜头不符，先核机位 '+k)
            if k=='motion':
                check(info['count']==n and Fraction(info['fps'])==fps, '预演帧数或帧率不符，未补帧')
            row.update(info)
        sources[k]=row
    return dict(schema=spec['schema'],shot=shot,mode=use,requested=requested,provider=provider,
        engine=cap['engine'],online=cap['online'],inputs=sources,omitted=sorted(set(input_set)-set(roles)),
        width=w,height=h,frames=n,fps=fps,seed=seed,checks=checks,notes=spec.get('notes',''))

def runtime_env():
    configured=os.environ.get('BEEFLOW_LTX_PYTHON')
    check(configured, '本地 CPU 适配器需要显式配置 BEEFLOW_LTX_PYTHON')
    python=Path(configured).expanduser()
    check(python.is_absolute() and python.is_file(),'找不到本地推理环境，请配置 BEEFLOW_LTX_PYTHON')
    env=dict(os.environ, HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', PYTHONDONTWRITEBYTECODE='1',
             OMP_NUM_THREADS='7', VECLIB_MAXIMUM_THREADS='8', OPENBLAS_NUM_THREADS='1')
    return python,env

def local(root, destination, plan):
    runtime=ROOT/'scripts/film_ltx.py'
    python,env=runtime_env()
    t=time.monotonic()
    with (destination/'local.log').open('x') as log:
        run=sp.run([str(python),'-I','-B','-u',str(runtime),str(destination/'plan.json')],
                   env=env,cwd=root,stdout=log,stderr=sp.STDOUT)
    check(run.returncode==0,'本地运行失败，保留现场，见 '+str((destination/'local.log').relative_to(root)))
    return readback(root,destination,plan,t)

def readback(root,destination,plan,t):
    result=destination/'result.mp4'
    probe=media(result,'motion')
    check((probe['width'],probe['height'],probe['count'],Fraction(probe['fps']))==
          (plan['width'],plan['height'],plan['frames'],plan['fps']), '成片读回规格不符')
    for r in plan['inputs'].values():
        check(digest(root/r['path'])==r['sha256'],'运行中源文件被更改，请复查')
    check(digest(root/plan['brief'])==plan['brief_sha'],'运行时镜头清单已更改')
    check(json.loads((destination/'plan.json').read_text())==plan,'运行时方案已更改')
    observed=json.loads((destination/'observed.json').read_text())
    check(observed['sha256']==digest(result) and
          len(set(observed['decodedBeforeEncode']))==len(observed['decodedBeforeEncode'])==plan['frames'],
          '生成输出或帧数与模型记录不符')
    return dict(status='rendered-unreviewed',video=str(result.relative_to(root)),sha256=digest(result),
                observed=probe,elapsed=round(time.monotonic()-t,3))

def external_job_model_id():
    return os.environ.get('BEEFLOW_LTX_MODEL_ID', 'ltx-2.5-mlx-q8-fixed')

def external_submit(batch,destination,plan,wait_seconds,token):
    """Submit an external MLX job without importing BeeModel into BeeFlow."""
    project=ROOT
    batch_rel=batch.relative_to(project)
    raw_job='external-'+batch.name+'-'+destination.name
    job_id=token(raw_job if len(raw_job)<=91 else raw_job[:76]+'-'+hashlib.sha256(raw_job.encode()).hexdigest()[:14])
    queue=project/'workspace/.runtime/external-ltx-mlx/jobs'/job_id
    check(not queue.exists(),'外部 GPU job 已存在，请换新的运行编号 '+job_id)
    queue.mkdir(parents=True,exist_ok=False)
    inputs={}
    for role,item in plan['inputs'].items():
        if role not in ('prompt','first','audio'):
            check(False,'external-ltx-mlx 当前只支持 prompt、first 和 audio')
        inputs[role]=dict(path=str((batch_rel/Path(item['path'])).as_posix()),sha256=item['sha256'])
    request=dict(schema='beeflow.external-ltx-mlx/1',job_id=job_id,provider='external-ltx-mlx',
                 model_id=external_job_model_id(),inputs=inputs,output_dir=str(destination.relative_to(project)),
                 plan_sha=digest(destination/'plan.json'),
                 params=dict(width=plan['width'],height=plan['height'],frames=plan['frames'],
                             frame_rate=plan['fps'],seed=plan['seed']))
    atomic_save(queue/'request.json',request)
    save(destination/'external-job.json',dict(schema=request['schema'],job_id=job_id,
                                              queue=str(queue.relative_to(project)),request_sha=digest(queue/'request.json')))
    if wait_seconds<=0:
        return dict(status='submitted',online=False,job_id=job_id,
                    job=str(queue.relative_to(project)),review='pending')
    deadline=time.monotonic()+wait_seconds
    while time.monotonic()<deadline:
        receipt=queue/'receipt.json'
        if receipt.is_file():
            result=json.loads(receipt.read_text(encoding='utf8'))
            if result.get('status')!='done':
                raise ValueError('外部 GPU 任务失败，见 '+str((queue/'worker.log').relative_to(project)))
            output=destination/'result.mp4'
            check(output.is_file() and digest(output)==result.get('output_sha256'),'外部 GPU 输出校验失败')
            return dict(status='rendered-unreviewed',online=False,job_id=job_id,
                        video=str(output.relative_to(batch)),sha256=digest(output),
                        external_receipt=str(receipt.relative_to(project)),review='pending')
        status=queue/'status.json'
        if status.is_file():
            item=json.loads(status.read_text(encoding='utf8'))
            if item.get('status')=='failed':
                raise ValueError('外部 GPU 任务失败: '+str(item.get('error','unknown')))
        time.sleep(.5)
    return dict(status='submitted',online=False,job_id=job_id,
                job=str(queue.relative_to(project)),review='pending',wait='timeout')

def execute(a,base,inside,token):
    path=inside(base,a.brief)
    doc=json.loads(path.read_text(encoding='utf8'))
    if a.lock:
        check(a.mode is None, '固定素材时请使用清单本身的模式')
        check(isinstance(doc,dict) and isinstance(doc.get('inputs'),dict), '需要镜头清单和素材路径')
        for k,item in doc['inputs'].items():
            check(isinstance(item,dict) and 'path' in item, '输入需要批次内路径')
            source=inside(base,item['path'])
            check(source.is_file(), '缺素材 '+k)
            sha=digest(source)
            check(item.get('sha256','') in ('',sha), '已有校验值不符，不会覆盖 '+k)
            item['sha256']=sha
    plan=build(base,doc,inside,token,a.provider,a.mode)
    if a.lock:
        check(not plan['omitted'], '固定素材时请只填选定模式的输入')
        output=inside(base,a.lock)
        check(output.suffix=='.json','请指定新的 .json 文件')
        save(output,doc)
        print(json.dumps({'file':a.lock,'sha256':digest(output)},ensure_ascii=False))
        return
    if not a.run:
        print(json.dumps(plan,ensure_ascii=False,indent=2))
        return
    dest=inside(base,'artifacts/runs/'+token(a.run))
    dest.mkdir(parents=True, exist_ok=False)
    plan.update(brief=a.brief,brief_sha=digest(path),started=datetime.now().astimezone().isoformat(),
                planner_sha=digest(Path(__file__)))
    save(dest/'plan.json',plan)
    if a.provider=='bundle':
        final=dict(status='manifest-only',online=False)
    elif a.provider=='local-ltx':
        final=local(base,dest,plan)
    elif a.provider=='external-ltx-mlx':
        final=external_submit(base,dest,plan,a.wait_seconds,token)
    else:
        raise ValueError('此适配器尚无执行入口')
    final.update(plan_sha=digest(dest/'plan.json'),review='pending')
    save(dest/'receipt.json',final)
    print(json.dumps(final,ensure_ascii=False))

def args(group):
    q=group.add_parser('guide',help='核对首帧、动作底片和时点。指定 --run 才能运行模型')
    q.add_argument('batch')
    q.add_argument('brief',help='批次内镜头 JSON')
    q.add_argument('--provider',choices=tuple(PROVIDERS),default='local-ltx')
    q.add_argument('--mode',choices=tuple(MODES),help='明确切换对照条件，清单中的素材仍保留')
    q.add_argument('--wait-seconds',type=int,default=0,help='external-ltx-mlx 等待宿主机 worker 的秒数，0 只提交')
    action=q.add_mutually_exclusive_group()
    action.add_argument('--lock',help='读取素材填入 SHA-256，写入一份新的镜头 JSON，不推理')
    action.add_argument('--run',help='全新的运行编号。bundle 仅出本地清单，local-ltx 实际推理')
    q.set_defaults(run_guide=execute)
    q=group.add_parser('guide-set',help='一次装载，逐条推理。默认只核对整组清单')
    q.add_argument('batch')
    q.add_argument('brief',help='批次内的一组对照镜头 JSON')
    q.add_argument('--run',help='新的组名。每条结果分别保存为 组名-条件名')
    q.set_defaults(run_guide=series)

def series(a,base,inside,token):
    """Validate every take (and every destination) before any model work."""
    source=inside(base,a.brief)
    raw=source.read_bytes()
    doc=json.loads(raw)
    check(isinstance(doc,dict) and set(doc)=={'schema','cases'} and
          doc['schema']=='beeflow.guide-set/1' and isinstance(doc['cases'],list) and doc['cases'],
          '需要版本为 beeflow.guide-set/1 的非空对照清单')
    jobs={}
    names=set()
    for row in doc['cases']:
        check(isinstance(row,dict) and {'id','brief'}<=set(row)<={'id','brief','mode'},
              '每项只填 id、brief 与可选的 mode')
        name=token(row['id'])
        check(name.casefold() not in names,'条件名重复 '+name)
        names.add(name.casefold())
        brief=inside(base,row['brief'])
        content=brief.read_bytes()
        plan=build(base,json.loads(content),inside,token,'local-ltx',row.get('mode'))
        plan.update(brief=str(brief.relative_to(base)),brief_sha=hashlib.sha256(content).hexdigest())
        jobs[name]=plan
    if not a.run:
        print(json.dumps(jobs,ensure_ascii=False,indent=2))
        return
    prefix=token(a.run)
    folder=inside(base,'artifacts/runs/'+prefix)
    targets={k:inside(base,'artifacts/runs/'+token(prefix+'-'+k)) for k in jobs}
    for path in [folder,*targets.values()]:
        check(not path.exists(),'运行目录已存在，请换一组编号 '+path.name)
    worker=ROOT/'scripts/film_ltx_set.py'
    python,env=runtime_env()
    code=digest(Path(__file__))
    folder.mkdir(parents=True,exist_ok=False)
    checked=[]
    for name,plan in jobs.items():
        dest=targets[name]
        dest.mkdir(exist_ok=False)
        plan.update(started=datetime.now().astimezone().isoformat(),planner_sha=code,series=prefix)
        save(dest/'plan.json',plan)
        checked.append(dict(run=dest.name,plan_sha=digest(dest/'plan.json')))
    ticket=folder/'set.json'
    save(ticket,dict(brief=a.brief,brief_sha=hashlib.sha256(raw).hexdigest(),
                     worker_sha=digest(worker),jobs=checked))
    sha=digest(ticket)
    with (folder/'local.log').open('x') as log:
        proc=sp.run([str(python),'-I','-B','-u',str(worker),str(ticket),sha],cwd=base,
                    env=env,stdout=log,stderr=sp.STDOUT)
    check(proc.returncode==0,'本机对照中途停止，已完成的结果保留。见 '+str((folder/'local.log').relative_to(base)))
    check(digest(ticket)==sha and digest(source)==hashlib.sha256(raw).hexdigest(),'运行时对照清单已更改')
    completed=[]
    for row in checked:
        dest=folder.parent/row['run']
        r=json.loads((dest/'receipt.json').read_text())
        check(r['plan_sha']==row['plan_sha']==digest(dest/'plan.json') and
              r['sha256']==digest(dest/'result.mp4') and r['set_sha']==sha,'结果与该条件不符 '+dest.name)
        completed.append(dict(run=dest.name,receipt_sha=digest(dest/'receipt.json'),elapsed=r['elapsed']))
    out=dict(status='rendered-unreviewed',online=False,set_sha=sha,cases=completed)
    save(folder/'receipt.json',out)
    print(json.dumps(out,ensure_ascii=False))
