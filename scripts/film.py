#!/usr/bin/env python3
"""BeeFlow film planning and evidence. Optional local guide renders, no external calls."""
import argparse
import csv
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
SPACE=ROOT/'workspace'
TEMPLATES=SPACE/'templates/film'

def require(condition, message):
    if not condition:
        raise ValueError(message)

def token(s):
    require(isinstance(s,str) and re.fullmatch(r'[A-Za-z0-9\u3400-\u9fff][A-Za-z0-9_\u3400-\u9fff-]{0,90}',s),
            '名称用汉字、数字、字母、减号或下划线，须以文字或数字开头')
    return s

def inside(base,rel):
    # All filenames here are local workspace paths, never URLs or ffmpeg protocols.
    p=Path(rel)
    require(not p.is_absolute() and '..' not in p.parts and p.parts,'请填批次内相对路径')
    target=base/p
    require(target==target.resolve(),'路径包含符号链接，改用工作区内真实路径')
    return target

def batch(name):
    return inside(SPACE,'batches/'+token(name))

def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):
            h.update(block)
    return h.hexdigest()

def signature(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()

def load(file):
    return json.loads(file.read_text(encoding='utf-8'))

def write(path,obj):
    with path.open('x',encoding='utf-8') as f:
        f.write(obj if isinstance(obj,str) else json.dumps(obj,ensure_ascii=False,indent=2)+'\n')

def day():
    return datetime.datetime.now().astimezone().isoformat(timespec='seconds')

def new_folder(base,dest,render):
    require(not dest.exists(),'目录已存在，请换新的运行编号，原有记录保留')
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent,prefix='.film-') as tmp:
        site=Path(tmp)/'stage'
        site.mkdir()
        render(site)
        require(not dest.exists(),'同名运行已由另一进程建立')
        site.rename(dest)
    print(dest.relative_to(base))

def init(a):
    b=batch(a.batch)
    brief=inside(b,'docs/film/brief.json')
    require(not brief.exists(),'已有 brief.json，保留原稿，请直接编辑或用 --brief 指向新稿')
    if a.example:
        data=load(TEMPLATES/'brief.json')
    else:
        data=load(TEMPLATES/'starter.json')
        for k in ('title','subject','signature','theme'):
            if getattr(a,k):data[k]=getattr(a,k)
    for folder in ('docs/film','artifacts/runs','artifacts/delivery','artifacts/source'):
        inside(b,folder).mkdir(parents=True,exist_ok=True)
    for name,rel in [('handoff.md','handoff.md'),('manifest.csv','artifacts/manifest.csv')]:
        dst=inside(b,rel)
        if not dst.exists():write(dst,(TEMPLATES.parent/name).read_text(encoding='utf-8'))
    write(brief,data)
    print(brief)
    print('改好故事卡后执行 ./beeflow film plan '+a.batch+' --run r01')

def field(o,k):
    s=o.get(k)
    require(isinstance(s,str) and s.strip() and '{{' not in s,'请补全 '+str(o.get('id','故事卡'))+' 的 '+k)
    return s.strip()

def positive(n,what):
    require(type(n) is int and n>0,what+' 应为正整数')
    return n

def check_sheet(s,styles):
    require(isinstance(s,dict) and s.get('version')==1,'故事卡版本应为 1')
    for k in ['title','subject','signature','theme','story','audio']:field(s,k)
    for k in ['width','height','fps','total_frames']:positive(s.get(k),k)
    require(s['width']%2==s['height']%2==0,'画幅的宽高应为偶数')
    shots=s.get('shots')
    require(isinstance(shots,list) and shots,'至少填写一个镜头')
    require(all(isinstance(r,dict) for r in shots),'镜头必须是对象')
    ids=[token(r.get('id')) for r in shots]
    require(len({x.casefold() for x in ids})==len(ids),'镜头编号有重复')
    count=0
    for i,row in enumerate(shots):
        name=row['id']
        count+=positive(row.get('frames'),name+' 帧数')
        for k in ['beat','layout','motion','freeze','cue','medium']:field(row,k)
        require(row['medium'] in styles,name+' 没有此媒介，可在 media.json 添加')
        mode=row.get('mode',styles[row['medium']]['method'])
        require(mode in ('material','performance'),name+' 的 mode 须是 material 或 performance')
        for k in ['subject','signature','look_prompt','motion_prompt','reference','model','seed_note','camera','name','why']:
            if k in row:field(row,k)
        out=row.get('out')
        if i==len(shots)-1:
            require(out is None,'最后一个镜头无需 out')
        else:
            require(isinstance(out,dict),name+' 缺少转场，填写 out.focus / method / before / after')
            field(out,'focus')
            field(out,'method')
            for key in ('before','after'):
                require(type(out.get(key)) is int and out[key]>=0,name+' 的转场帧数无效')
            require(out['after']<=positive(shots[i+1].get('frames'),'下镜帧数'),name+' 的转场超过下镜')
        previous=shots[i-1]['out']['after'] if i else 0
        require(previous+(out or {}).get('before',0)<=row['frames'],name+' 的转场覆盖范围重叠')
        if 'timing' in row:
            beats=row['timing']
            require(isinstance(beats,list) and beats and all(isinstance(t,dict) for t in beats),name+' 缺少动作节拍')
            starts=[t.get('offset') for t in beats]
            require(all(type(n) is int for n in starts) and starts[0]==0 and starts==sorted(set(starts))
                    and starts[-1]<row['frames'],name+' 的动作节拍应从 0 开始顺序递增，且位于镜头内')
            for t in beats:field(t,'action')
    require(count==s['total_frames'],'各镜头合计 %d 帧，计划为 %d 帧'%(count,s['total_frames']))

def compile_plan(s,styles,wording=2):
    require(wording in (1,2),'未知的指令格式')
    check_sheet(s,styles)
    spec={k:s[k] for k in ('title','subject','signature','theme','story','audio','width','height','fps','total_frames')}
    # An empty field and earlier story cards both use the planning prompt.
    if s.get('opening_hook'):
        spec['opening_hook']=field(s,'opening_hook')
    frames=0
    jobs=[]
    scenes=[]
    joins=[]
    dims=[s['width'],s['height']]
    def add(key,kind,text,depends,settings,judge):
        stamp=signature([1,kind,text,depends,settings,judge])
        jobs.append(dict(id=key,kind=kind,instruction=text,needs=depends,recipe=stamp,review=judge))
    for n,shot in enumerate(s['shots']):
        name=shot['id']
        style=styles[shot['medium']]
        actor=shot.get('subject',s['subject'])
        mark=shot.get('signature',s['signature'])
        letter='竖幅' if dims[1]>dims[0] else '横幅' if dims[0]>dims[1] else '方形画幅'
        mode=shot.get('mode',style['method'])
        if wording==1:
            person=actor+'。识别特征为'+mark+'。'
            hold='保持不动的部分包括'+shot['freeze']+'。'
        else:
            def sentence(line):
                line=line.strip()
                return line if line.endswith(('。','！','？','.','?','!')) else line+'。'
            person=sentence(actor)+sentence(mark)
            hold=sentence(shot['freeze'])
        look=shot.get('look_prompt') or '\n'.join([
            letter+'，'+style['name']+'。'+person,
            shot['layout'],style['look'],'画面无字、落款、边框或水印。'])
        directions=['沿用选定的造型和机位。'+shot['motion'],shot.get('camera',''),
            style['hold'] if mode==style['method'] else '按本镜约定动作，保留所有静止区域。',hold]
        action=shot.get('motion_prompt') or '\n'.join(d for d in directions if d or wording==1)
        common=[dims,actor,mark,shot.get('model'),shot.get('seed_note'),shot.get('reference'),shot['medium']]
        add(name+'.look','look',look,[],[common,shot['layout']],style['test'])
        judge=('固定花样。看光泽、吸收和接触是否随材料改变，主体不能突然长出新部件。'
               if mode=='material' else '逐帧看支点、轮廓、数量、道具接触与动作方向。只试一个动作。')
        add(name+'.move',mode,action,[name+'.look'],[common,shot['motion'],shot['freeze'],shot['frames'],s['fps']],judge)
        end=frames+shot['frames']
        scenes.append(dict(shot,start=frames,end=end,mode=mode,label=style['name']))
        if shot.get('out'):
            t=shot['out']
            key=s['shots'][n+1]['id']
            joins.append(dict(id=name+'-'+key+'.join',left=name,right=key,cut=end,
                 start=end-t['before'],end=end+t['after'],focus=t['focus'],method=t['method']))
        frames=end
    for t in joins:
        add(t['id'],'join','跟住'+t['focus']+'。'+t['method'],
            [t['left']+'.move',t['right']+'.move'],[dims,s['fps'],t['cut']-t['start'],t['end']-t['cut']],
            '以正常速度和半速检查两端。前后只能看到一个主轮廓，核对位置、方向、明暗、焦点和音乐落点。')
    jobs.sort(key=lambda j:0 if j['kind']=='look' else 2 if j['kind']=='join' else 1)
    require(len({j['id'].casefold() for j in jobs})==len(jobs),'转场编号冲突，调整镜头编号')
    plan=dict(version=1,brief_sha=signature(s),spec=spec,shots=scenes,joins=joins,jobs=jobs)
    if wording!=1:plan['wording']=wording
    return plan

def review_state(b,plan):
    """An approval binds to one recipe and the actual bytes of all its inputs."""
    rows={}
    choreography={s['id']+'.move':[s.get('camera'),s.get('timing')] for s in plan['shots']}
    for job in plan['jobs']:
        parents=[rows[k] for k in job['needs']]
        deps=[p['id'] for p in parents if p['status']!='accept']
        settings=[job['id'],job['recipe'],[p.get('approved_key') for p in parents]]
        if job['id'] in choreography:settings.append(choreography[job['id']])
        binding=signature(settings)
        file=inside(b,'artifacts/film-reviews/'+binding+'.jsonl')
        state=dict(id=job['id'],kind=job['kind'],key=binding,status='waiting' if deps else 'open',depends=deps)
        if not deps and file.is_file():
            event=json.loads(file.read_text(encoding='utf-8').splitlines()[-1])
            require(event['key']==binding and event['id']==job['id'],'评审记录与任务不符')
            evidence=inside(b,event['path'])
            state.update(status=event['result'],note=event['note'],path=event['path'],run=event['run'])
            if not evidence.is_file() or digest(evidence)!=event['sha256']:
                state['status']='stale'
            elif event['result']=='accept':
                state['approved_key']=signature([binding,event['sha256']])
        rows[job['id']]=state
    return rows

def explain(states,focus=None):
    if focus:
        require(focus in states,'检查点不存在，请查看 film next')
        subset=set()
        def include(name):
            if name not in subset:
                subset.add(name)
                for upstream in states[name]['depends']:include(upstream)
        include(focus)
        states={k:v for k,v in states.items() if k in subset}
    ready=[r for r in states.values() if r['status'] in ('open','revise','stale')]
    accepted=[r['id'] for r in states.values() if r['status']=='accept']
    result=['已核对可沿用 %d 项'%len(accepted)+('，'+'、'.join(accepted) if accepted else '')]
    if ready:
        result+=['建议下一步先试 '+ready[0]['id']]
    elif focus:
        result+=['该检查点的证据仍匹配，可沿用']
    else:
        result+=['造型、动作与接片均有采用记录，可合片后执行 film qa']
    for r in states.values():
        label={'open':'待试','accept':'采用','waiting':'等上游','stale':'证据缺失或已改变','revise':'重试'}[r['status']]
        result.append('%s  %s  %s'%(r['id'],label,'、'.join(r['depends']) or r.get('note','')))
    return '\n'.join(result)

def timing(k,fps):
    return ('%.3f'%(k/fps)).rstrip('0').rstrip('.')

def basic_board(plan):
    o=plan['spec']
    fps=o['fps']
    lines=['# '+o['title']+' · 分镜执行表','',o['theme'],'',
        '**开场文案**　有吸引人的问题就开头抛出。没有自然的问题，用发现或动作引入。','',
        o.get('opening_hook','写下首句、首帧文字或动作、紧接的线索和兑现镜头。没看见封面也要能看懂。'),'',
        '**分镜复核**　前 2 秒为什么留下？前 5 秒看到了哪条线索？标出回答问题的镜头，再写下值得讨论的细节和持续关注的理由。','',
        '**主持人出镜（按需）**　哪一句见到主持人会更亲切？选用时注明台词、视线、手势与进出镜时点。演示需要全屏时让声音接着讲。','',
        '**自然收尾**　最后的动作有结果吗？写下如何回应开场，给动作、尾字和音乐留出时间。关掉循环，原速看到最后一帧。','',
        o['story'],'',o['audio'],'',
        '[单片逐项检查与发布后复盘](短视频检查.md)','',
        '[逐句演绎、结尾回听与水印检查](配音与水印.md)','',
        '[独立封面与发布文案](封面与发布.md)','',
        '%d × %d，%d fps，%d 帧，%s 秒。下列帧号从 0 开始，首尾均计入。'%(
            o['width'],o['height'],fps,o['total_frames'],timing(o['total_frames'],fps)),'']
    for i,sh in enumerate(plan['shots']):
        lines+=['## %02d　%s　%s–%s 秒'%(i+1,sh.get('name',sh['beat']),timing(sh['start'],fps),timing(sh['end'],fps)),
          '',f"第 {sh['start']}–{sh['end']-1} 帧 · {sh['label']} · {sh['beat']}",'',sh['layout'],'',sh['motion'],'']
        for beat in sh.get('timing',[]):
            f=sh['start']+beat['offset']
            lines+=['- 第 %d 帧（%s 秒）　%s'%(f,timing(f,fps),beat['action'])]
        for k,lead in [('camera','运镜'),('why','动作的作用'),('freeze','保持稳定'),('cue','配乐'),('reference','参照')]:
            if sh.get(k):lines+=[f"- **{lead}**　{sh[k]}"]
        if sh.get('out'):
            t=sh['out']
            lines+=['- **接下镜**　跟住'+t['focus']+'。'+t['method']]
        lines+=['']
    return '\n'.join(lines)+'\n'

def sheet_text(b,template):
    # A plan is prepared in a temporary directory and then moved one level up.
    # Resolve links relative to its final location, not that temporary directory.
    destination=b/'artifacts/runs'/'.run'
    def relocate(match):
        target=match.group(1)
        if template.parent==TEMPLATES.parent and target in ('film/配音与水印.md','film/封面与发布.md'):
            target=Path(target).name
        elif not target.startswith(('#','/')) and ':' not in target:
            target=os.path.relpath(template.parent/target,destination)
        return ']('+target+')'
    return re.sub(r'\]\(([^)]+)\)',relocate,template.read_text(encoding='utf-8'))

def video_checklist(b,plan):
    body=sheet_text(b,TEMPLATES.parent/'短视频检查.md')
    return body.replace('# 单条短视频检查','# '+plan['spec']['title']+' · 单条短视频检查',1)

def make_files(d,b,s,styles,plan):
    write(d/'input.json',s)
    write(d/'plan.json',plan)
    write(d/'board.md',basic_board(plan))
    write(d/'短视频检查.md',video_checklist(b,plan))
    for sheet in ('配音与水印.md','封面与发布.md'):
        contents=sheet_text(b,TEMPLATES/sheet)
        write(d/sheet,contents.replace('{{片名}}',plan['spec']['title']))
    write(d/'media.json',{r['medium']:styles[r['medium']] for r in s['shots']})
    write(d/'next-at-creation.txt',explain(review_state(b,plan))+'\n')
    (d/'prompts').mkdir()
    if any(r.get('timing') for r in plan['shots']):
        with (d/'beats.csv').open('x',encoding='utf-8-sig',newline='') as f:
            w=csv.writer(f)
            w.writerow(['shot','frame','seconds','local_offset','action'])
            for shot in plan['shots']:
                for beat in shot.get('timing',[]):
                    frame=shot['start']+beat['offset']
                    w.writerow([shot['id'],frame,timing(frame,s['fps']),beat['offset'],beat['action']])
    with (d/'timeline.csv').open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f)
        w.writerow(['shot','start_frame','end_exclusive','start_seconds','end_seconds','medium','mode','purpose','action','stay','music','focus','transition'])
        for r in plan['shots']:
            j=r.get('out',{})
            w.writerow([r['id'],r['start'],r['end'],timing(r['start'],s['fps']),timing(r['end'],s['fps']),r['label'],r['mode'],
                r['beat'],r['motion'],r['freeze'],r['cue'],j.get('focus',''),j.get('method','')])
    lines=['# 最小试拍单','',
        '先找已有的可用证据。造型只看一张全景和一处原尺寸细节，动作试一次，接片只看两端。每次改一个原因。','',
        '先检查现有镜头的复用标记，在重跑前核验文件与首尾接点。质检报告单独保存。','']
    for job in plan['jobs']:
        kind=job['kind']
        name='prompts/'+job['id']+'.txt'
        write(d/name,job['instruction'].rstrip()+'\n')
        task={'look':'一帧造型','performance':'一次支撑或接触','material':'材质或摄影机测试，固定花样','join':'只试两个镜头的交界'}[kind]
        lines+=['- [ ] ['+job['id']+']('+name+')　'+task+'。'+job['review']]
        if job['needs']:lines+=['  - 先用 '+'、'.join(job['needs'])]
    write(d/'tests.md','\n'.join(lines)+'\n')

def read_plan(b,run):
    root=inside(b,'artifacts/runs/'+token(run))
    data=load(inside(root,'plan.json'))
    source=load(inside(root,'input.json'))
    styles=load(inside(root,'media.json'))
    require(isinstance(data,dict) and data==compile_plan(source,styles,data.get('wording',1)),
            '计划或输入发生变化，请保留旧版并另起运行编号')
    for job in data['jobs']:
        txt=inside(root,'prompts/'+job['id']+'.txt')
        require(txt.is_file() and txt.read_text(encoding='utf-8')==job['instruction'].rstrip()+'\n',
                job['id']+' 的指令与计划不符。将修改写入新故事卡，保留原件并另起运行编号')
    return root,data

def review(a,b,plan,states):
    require(a.stage in states,'检查点不存在，请查看 film next')
    status=states[a.stage]
    require(status['status']!='waiting','先核对上游 '+'、'.join(status['depends']))
    ev=inside(b,a.file)
    require(ev.is_file() and ev.stat().st_size,'需要已有的非空本地证据文件')
    require(a.note.strip(),'填写一条实际观察或重试原因')
    key=status['key']
    rec=dict(id=a.stage,key=key,run=a.run,at=day(),result=a.result,path=a.file,
             sha256=digest(ev),note=a.note)
    ledger=inside(b,'artifacts/film-reviews/'+key+'.jsonl')
    ledger.parent.mkdir(parents=True,exist_ok=True)
    with ledger.open('a',encoding='utf-8') as f:
        f.write(json.dumps(rec,ensure_ascii=False)+'\n')
    print(explain(review_state(b,plan)).splitlines()[1])

def cli(argv=None):
    p=argparse.ArgumentParser(prog='./beeflow film',description='离线分镜、短测试、复用检查和成片复核。默认不调用模型。路径以批次目录为准。')
    group=p.add_subparsers(dest='cmd',required=True)
    audit_tool=SPACE/'docs/film-library/frame-media-review/scripts/audit.py'
    if audit_tool.is_file():
        audit=runpy.run_path(str(audit_tool))
        cmd=group.add_parser('inspect',help='图片与视频逐帧证据，逐条验收回执')
        cmd.add_argument('batch')
        cmd.add_argument('--id',required=True)
        audit['options'](cmd)
    preflight=None
    if (ROOT/'scripts/film_preflight.py').is_file():
        sys.path.insert(0,str(ROOT/'scripts'))
        import film_preflight as preflight
        preflight.args(group)
    if (ROOT/'scripts/film_guide.py').is_file():
        sys.path.insert(0,str(ROOT/'scripts'))
        import film_guide
        film_guide.args(group)
        if (ROOT/'scripts/film_surface.py').is_file():
            import film_surface
            film_surface.args(group)
        if (ROOT/'scripts/film_previz.py').is_file():
            import film_previz
            film_previz.args(group)
    library_path=ROOT/'scripts/film_library.py'
    library=None
    if library_path.is_file():
        # Only import the central tools, even when invoked from another project.
        sys.path.insert(0,str(library_path.parent))
        import film_library as library
        library.args(group)
        if (library_path.parent/'film_handoff.py').is_file():
            import film_handoff
            film_handoff.args(group)
    for k,helptext in [('init','新建一份故事卡'),('plan','从故事卡生成分镜、提示词与试拍单'),
                       ('next','查看已核对的证据与下一项小测试'),('review','登记采用或重试，保留证据'),
                       ('qa','复核本机试拍、单镜或多镜接点')]:
        q=group.add_parser(k,help=helptext)
        q.add_argument('batch',help='workspace/batches 下的批次 ID')
        if k=='init':
            q.add_argument('--example',action='store_true',help='用填好的燕子样例')
            for key in ['title','theme','subject','signature']:q.add_argument('--'+key)
        elif k=='plan':
            q.add_argument('--run',required=True)
            q.add_argument('--brief',default='docs/film/brief.json')
        else:
            q.add_argument('run',help='分镜运行或 guide 单条运行的编号' if k=='qa' else '分镜计划的运行编号')
        if k=='review':
            q.add_argument('stage')
            q.add_argument('result',choices=['accept','revise'])
            q.add_argument('--file',required=True,help='批次内的图片、短测试或复核记录相对路径')
            q.add_argument('--note',required=True)
        if k=='next':
            q.add_argument('--focus',help='只看这一项及尚未完成的前置检查，例如 start-mark.join')
        if k=='qa':
            q.add_argument('video',nargs='?',help='分镜计划的实际影片。复核 guide 运行时省略，按回执定位。')
            compare=q.add_mutually_exclusive_group()
            compare.add_argument('--before',help='同画幅、帧率与时长的旧剪辑')
            compare.add_argument('--against-run',help='同一镜头的另一条 guide 运行编号')
            compare.add_argument('--plate',action='store_true',help='与此次 guide 实际使用的同尺寸动作片比较')
            q.add_argument('--viewer',action='store_true',help='为单镜多存一份可逐格对照的本地静音页')
            q.add_argument('--id',required=True,help='本次复核编号')
    a=p.parse_args(argv)
    if a.cmd=='inspect':
        home=batch(a.batch)
        dest=inside(home,'artifacts/qa/'+token(a.id))
        f=inside(home,a.file)
        if a.verify:
            require(not a.lock_audio,'音轨比较在生成证据时指定')
            return audit['verify'](f,dest)
        return audit['audit'](f,dest,inside(home,a.lock_audio) if a.lock_audio else None,getattr(a,'digital_human',False))
    if a.cmd=='preflight':
        return preflight.run(a,batch(a.batch),inside,token,new_folder)
    # Plan and inspect freely. Validate the entire registered slate before paid work.
    if preflight and a.cmd in ('guide','guide-set','surface','previz') and getattr(a,'run',None):
        home=batch(a.batch)
        marker=home/preflight.ACTIVE
        if marker.exists() or marker.is_symlink():
            preflight.gate(home)
    if hasattr(a,'run_guide'):
        return a.run_guide(a,batch(a.batch),inside,token)
    if hasattr(a,'run_previz'):
        return a.run_previz(a,batch(a.batch),inside,token)
    if hasattr(a,'run_library'):
        return a.run_library(a)
    if a.cmd=='init':
        require(not(a.example and any([a.title,a.theme,a.subject,a.signature])),'样例和自填字段请任选其一')
        return init(a)
    b=batch(a.batch)
    if a.cmd=='plan':
        s=load(inside(b,a.brief))
        styles=load(TEMPLATES/'media.json')
        plan=compile_plan(s,styles)
        dest=inside(b,'artifacts/runs/'+token(a.run))
        def prepare(tmp):
            make_files(tmp,b,s,styles,plan)
            # Advisory only. The frozen plan, prompts and review keys are independent.
            if library and (SPACE/'docs/film-library/cases').is_dir():
                try:
                    count=library.attach(tmp,dest,s)
                    print('试拍参考',count,'条，见运行目录的 reuse.md')
                except (OSError,ValueError,KeyError,TypeError) as exc:
                    print('经验未载入，仍保留分镜。请检查 film reuse --check。',exc,file=sys.stderr)
        new_folder(b,dest,prepare)
        print(len(plan['shots']),'镜',len(plan['joins']),'个衔接',s['total_frames'],'帧')
        print(explain(review_state(b,plan)).splitlines()[1])
        return
    if a.cmd=='qa':
        mod=runpy.run_path(str(ROOT/'scripts/film_qa.py'))
        if a.video:
            require(not a.against_run and not a.plate,'与运行或动作片比较时省略影片路径，按 guide 回执复核')
            location,plan=read_plan(b,a.run)
            inp=inside(b,a.video)
            prev=inside(b,a.before) if a.before else None
        else:
            require(not a.before,'分镜计划用影片路径和 --before，guide 对照用 --against-run 或 --plate')
            location,plan,inp,prev=mod['guided'](a,b,inside,token)
        dest=inside(location,'qa/'+token(a.id))
        new_folder(b,dest,lambda tmp:mod['run'](tmp,b,plan,inp,prev,viewer=a.viewer))
        if library:
            print('从实际文件复核关键镜头。新证据请用 film learn 归档，沿用的经验编号记入交接。')
        return
    location,plan=read_plan(b,a.run)
    states=review_state(b,plan)
    if a.cmd=='next':print(explain(states,a.focus))
    else:review(a,b,plan,states)

if __name__=='__main__':
    try:cli()
    except (OSError,ValueError,KeyError,TypeError) as e:
        sys.exit('未完成。'+str(e))
