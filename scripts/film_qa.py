"""Frame-accurate QA with FFmpeg. All thresholds are review cues, not creative grades."""
import csv
import hashlib
import json
import runpy
import statistics
import subprocess
from fractions import Fraction
from pathlib import Path

def ask(*args):
    try:
        return subprocess.run(list(map(str,args)),check=True,stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,encoding='utf-8',errors='replace').stdout
    except subprocess.CalledProcessError as e:
        raise ValueError('解码或取帧失败。'+e.stderr[-480:]) from e

def digest(f):
    h=hashlib.sha256()
    with f.open('rb') as fp:
        for data in iter(lambda:fp.read(1024*1024),b''):h.update(data)
    return h.hexdigest()

def expect(ok,s):
    if not ok:raise ValueError(s)

def guided(a,b,inside,token):
    """Connect existing guide/guide-set receipts to the same single-shot QA as a board."""
    guide=runpy.run_path(str(Path(__file__).with_name('film_guide.py')))
    def read(path):
        data=json.loads(path.read_text(encoding='utf8'))
        expect(isinstance(data,dict),'需要镜头记录 '+path.name)
        return data
    def take(name):
        location=inside(b,'artifacts/runs/'+token(name))
        path=inside(location,'plan.json')
        plan=read(path)
        expect(plan.get('schema')=='beeflow.guide/1','分镜计划须另给影片路径，省略路径只用于 guide 结果')
        rp=inside(location,'receipt.json')
        ticket=read(rp)
        expect(ticket.get('status')=='rendered-unreviewed' and plan.get('online') is False,
               '需要本机生成的视频回执，离线清单或未完成的运行没有可核对的影片')
        expect(digest(path)==ticket['plan_sha'],'运行计划已变化 '+name)
        if 'series' in plan:
            parent=inside(b,'artifacts/runs/'+token(plan['series']))
            index=inside(parent,'set.json')
            group=read(inside(parent,'receipt.json'))
            expect(group['set_sha']==ticket['set_sha']==digest(index)
                   and any(r['run']==name and r['plan_sha']==ticket['plan_sha'] for r in read(index)['jobs'])
                   and any(r['run']==name and r['receipt_sha']==digest(rp) for r in group['cases']),
                   '对照组与单条回执不符 '+name)
        brief=inside(b,plan['brief'])
        expect(digest(brief)==plan['brief_sha'],'运行后镜头清单已变化 '+name)
        inputs=guide['build'](b,read(brief),inside,token,plan['provider'],plan['mode'])
        expect(all(plan[k]==v for k,v in inputs.items()),'镜头输入与计划不符 '+name)
        file=inside(location,'result.mp4')
        expect(inside(b,ticket['video'])==file and digest(file)==ticket['sha256'],'输出与回执不符 '+name)
        expect(guide['media'](file,'motion')==ticket['observed'],'视频轨道或时钟与回执不符 '+name)
        record=dict(run=name,plan_sha=ticket['plan_sha'],receipt_sha=digest(rp),sha256=ticket['sha256'],
                    mode=plan['mode'],engine=plan['engine'],seed=plan['seed'],
                    inputs={k:v['sha256'] for k,v in inputs['inputs'].items()})
        info=inside(location,'local.json')
        if info.is_file():
            local=read(info)
            expect(local['engine']==plan['engine'] and local['seed']==plan['seed']
                   and local['online'] is False,'本机记录与镜头不符 '+name)
            record.update(local_sha=digest(info),software=local.get('software'),sigmas=local.get('sigmas'))
        return location,plan,file,record
    loc,src,file,now=take(a.run)
    other=None
    audit={'current':now}
    if a.against_run:
        _,old,other,prior=take(a.against_run)
        expect(other!=file,'请选择另一条运行')
        for k in ('shot','frames','width','height','fps','checks'):
            expect(old[k]==src[k],'两次运行的 '+k+' 不同，请分别检查')
        audit['before']=prior
        audit['changes']=[k for k in ('engine','mode','seed','software','sigmas') if now.get(k)!=prior.get(k)]
        audit['changes']+=[k for k in sorted(now['inputs'].keys()|prior['inputs'].keys())
                           if now['inputs'].get(k)!=prior['inputs'].get(k)]
    elif a.plate:
        expect('motion' in src['inputs'],'本次没有使用动作片，请选用带动作的运行')
        plate=src['inputs']['motion']
        expect(all(plate[k]==src[k] for k in ('width','height')),'动作片和输出画幅不同，不能逐格比较')
        other=inside(b,plate['path'])
        audit['before']=dict(plate=plate['path'],sha256=plate['sha256'])
    timing=[dict(offset=row['frame'],action=row['expect']) for row in src['checks']]
    spec=dict(title=src['shot'],width=src['width'],height=src['height'],fps=src['fps'],
              total_frames=src['frames'],audio='静音试拍')
    return loc,dict(spec=spec,shots=[dict(id=src['shot'],timing=timing)],joins=[],guide=audit),file,other

def inspect(b,file,p):
    expect(file.is_file(),'缺少本地视频 '+str(file))
    # Plain local movie containers only. Do not follow playlists or remote URLs.
    expect(file.suffix.lower() in ('.mp4','.mov','.m4v','.mkv','.webm'),'请用本地 MP4、MOV、M4V、MKV 或 WebM 文件')
    inp=['-protocol_whitelist','file','-format_whitelist','mov,matroska,webm','-i',file]
    probe=json.loads(ask('ffprobe','-v','error','-show_streams','-of','json',*inp))
    def tracks(typ):
        return [s for s in probe['streams'] if s['codec_type']==typ]
    expect(len(tracks('video'))==1,'需要单一画面轨道')
    v=tracks('video')[0]
    expect((v['width'],v['height'])==(p['width'],p['height']),'画幅与故事卡不符')
    expect(v.get('avg_frame_rate') not in ('0/0','N/A') and Fraction(v['avg_frame_rate'])==p['fps'],'帧率与故事卡不符')
    target=p['total_frames']
    pts=json.loads(ask('ffprobe','-v','error','-select_streams','v:0','-show_entries',
                        'frame=best_effort_timestamp_time','-of','json',*inp))['frames']
    expect(len(pts)==target,'帧数与故事卡不符。读取 %d 帧，预期 %d 帧'%(len(pts),target))
    times=[float(r['best_effort_timestamp_time']) for r in pts]
    drift=max(abs(t-times[0]-i/p['fps']) for i,t in enumerate(times))
    expect(drift<=.0011,'时间戳不连续或不是恒定帧率')
    cli=['ffmpeg','-v','error','-nostdin','-xerror',*inp]
    text=ask(*cli,'-map','0:v:0','-map','0:a?','-vf','format=yuv420p,signalstats,metadata=mode=print:file=-',
             '-f','null','-')
    def values(key):return [float(x.split('=')[1]) for x in text.splitlines() if x.startswith('lavfi.signalstats.'+key+'=')]
    y,d=values('YAVG'),values('YDIF')
    expect(len(d)==len(y)==target,'不完整的相邻帧统计')
    audio=tracks('audio')
    aud=[]
    for i,a in enumerate(audio):
        h=ask(*cli,'-map','0:a:'+str(i),'-c:a','pcm_f32le','-f','hash','-hash','SHA256','-').strip()
        aud.append(dict(codec=a['codec_name'],sample_rate=a.get('sample_rate'),channels=a.get('channels'),
                     start=a.get('start_time'),duration=a.get('duration'),pcm=h))
    metrics=dict(file=str(file.relative_to(b)),sha256=digest(file),frames=target,width=v['width'],height=v['height'],
        fps=p['fps'],pix_fmt=v['pix_fmt'],color_space=v.get('color_space'),first_pts=times[0],max_timing_error=drift,
        duration=v.get('duration'),audio=aud,subtitles=len(tracks('subtitle')),same_luma=[i for i in range(1,target) if d[i]==0],
        largest_changes=sorted(range(1,target),key=d.__getitem__,reverse=True)[:6])
    return dict(metrics=metrics,diff=d,luma=y,cli=cli)

def measure(data,cut,lo,hi):
    d,y=data['diff'],data['luma']
    peak=max(range(lo,hi+1),key=d.__getitem__)
    steps=[abs(y[k]-y[k-1]) for k in range(lo,hi+1)]
    median=statistics.median(d[lo:hi+1])
    return dict(cut_diff=d[cut],peak_frame=peak,peak=d[peak],max_mean_luma_step=max(steps),
        median=median,attention=bool(d[peak]>max(20,3*median) or max(steps)>20))

def sheet(d,data,ids,cols,key):
    select='+'.join('eq(n\\,%d)'%f for f in ids)
    rows=(len(ids)+cols-1)//cols
    w,h=data['metrics']['width'],data['metrics']['height']
    width=min(300,int(320*w/h))
    vf="select='%s',scale=%d:-2:flags=lanczos,tile=%dx%d:padding=3:margin=3:color=0x14201d"%(select,max(width,2),cols,rows)
    ask(*data['cli'],'-n','-an','-vf',vf,'-frames:v','1',d/key)
    expect((d/key).stat().st_size>0,'取帧失败')

def solo(dest,shot,curr,prev):
    """For an uncut take, compare the planned poses and both sides of rapid changes."""
    n=curr['metrics']['frames']
    beats=shot.get('timing',[])
    ids={0,(n-1)//2,n-1,*(t['offset'] for t in beats)}
    for data in (curr,prev):
        if data:
            for k in data['metrics']['largest_changes']:
                ids.update((k-1,k))
    ids=sorted(ids)
    pages=[]
    lines=['','按从左到右、从上到下的顺序看片。帧号从 0 起，含首、中、末帧、分镜节拍和相邻亮度差较大处的前后两帧。']
    for page,i in enumerate(range(0,len(ids),16),1):
        frames=ids[i:i+16]
        cols=min(len(frames),4)
        name='shot-%02d.png'%page
        sheet(dest,curr,frames,cols,name)
        before=None
        links='[本次](%s)'%name
        if prev:
            before='before-%02d.png'%page
            sheet(dest,prev,frames,cols,before)
            links+=' · [原版同帧](%s)'%before
        pages.append(dict(sheet=name,before=before,thumbnail_frames=frames,columns=cols))
        lines+=['',links+'　'+'、'.join(map(str,frames))]
    if beats:
        lines+=['','## 分镜里要找的动作','']
        for t in beats:
            lines.append('- 第 %d 帧　%s'%(t['offset'],t['action']))
    return dict(id=shot['id'],timing=beats,pages=pages),lines

def projection(dest,plan,curr,prev):
    """File-only, synchronized contact sheets. Long takes load in groups of twelve frames."""
    template=Path(__file__).resolve().parents[1]/'workspace/templates/film/single.html.in'
    html=template.read_text(encoding='utf8')
    expect(html.count('__SHOT__')==1,'单镜模板缺少唯一的数据位置')
    p=plan['spec']
    w,h=p['width'],p['height']
    scale=min(1,512/max(w,h))
    sw,sh=[max(2,round(v*scale/2)*2) for v in (w,h)]
    n=p['total_frames']
    show=dict(title=p['title'],fps=p['fps'],count=n,width=sw,height=sh,
              cues=plan['shots'][0].get('timing',[]),sides=[])
    files={}
    for key,data in [('before',prev),('current',curr)]:
        if not data:continue
        rec=plan.get('guide',{}).get(key,{})
        label=rec.get('run') or ('动作预演' if 'plate' in rec else Path(data['metrics']['file']).name)
        show['sides'].append(dict(key=key,label=label,mode=rec.get('mode','')))
        prefix='grid-'+key+'-'
        # Convert to RGB before tiling. The final sheet contains padding, never extra time.
        vf=('scale=%d:%d:flags=lanczos,'% (sw,sh) if (sw,sh)!=(w,h) else '')+'format=rgb24,tile=4x3'
        ask(*data['cli'],'-n','-map','0:v:0','-an','-vf',vf,'-fps_mode','passthrough',
            '-compression_level','3','-start_number','0',dest/(prefix+'%d.png'))
        sheets=list(dest.glob(prefix+'*.png'))
        expect(len(sheets)==(n+11)//12,'单镜图集数量不符')
        for i in range(len(sheets)):
            file=dest/(prefix+str(i)+'.png')
            with file.open('rb') as f:header=f.read(24)
            expect(header[:8]==b'\x89PNG\r\n\x1a\n' and header[16:24]==
                   (4*sw).to_bytes(4,'big')+(3*sh).to_bytes(4,'big'),'单镜图集画幅不符')
            files[file.name]=digest(file)
    out=dest/'同帧看片.html'
    content=json.dumps(show,ensure_ascii=False).replace('<','\\u003c')
    with out.open('x',encoding='utf8') as f:
        f.write(html.replace('__SHOT__',content))
    return dict(page=out.name,sha256=digest(out),template=digest(template),width=sw,height=sh,images=files)

def run(dest,b,plan,file,previous=None,viewer=False):
    p=plan['spec']
    expect(not viewer or not plan['joins'],'同步看片页供单镜使用，多镜头请按接片窗口复核')
    curr=inspect(b,file,p)
    prev=inspect(b,previous,p) if previous else None
    problems=[]
    scores={'current':curr['metrics'],'joins':[],'warnings':problems}
    tracks=curr['metrics']['audio']
    silent=p.get('audio','').strip()=='静音试拍'
    if silent and tracks:
        problems.append('故事卡指定静音试拍，实际发现 %d 条音轨。'%len(tracks))
    elif not silent and len(tracks)!=1:
        problems.append('声音轨道数为 %d，请对照配乐要求。'%len(tracks))
    for a in tracks:
        if a['duration'] and abs(float(a['duration'])-p['total_frames']/p['fps'])>.04:
            problems.append('音轨与分镜总长相差超过 40 毫秒。')
        if a['start'] and abs(float(a['start'])-curr['metrics']['first_pts'])>.04:
            problems.append('音画首个展示时间相差超过 40 毫秒。')
    if curr['metrics']['same_luma']:problems.append('有相邻亮度完全相同的帧，请区分设计留白和停顿。')
    if curr['metrics']['subtitles']:problems.append('发现独立字幕轨道。')
    if prev:
        scores['before']=prev['metrics']
        old=prev['metrics']['audio']
        scores['audio_pcm_equal']=bool(tracks and len(tracks)==len(old) and all(
            (a['sample_rate'],a['channels'],a['pcm'])==(z['sample_rate'],z['channels'],z['pcm']) for a,z in zip(tracks,old)))
    n=p['total_frames']
    handles=max(2,p['fps']//4)
    with (dest/'frames.csv').open('x',newline='',encoding='utf-8') as f:
        w=csv.writer(f)
        w.writerow(['frame','seconds','new_y','new_ydif','old_y','old_ydif'])
        for i in range(n):
            w.writerow([i,round(i/p['fps'],6),curr['luma'][i],curr['diff'][i],
                         prev['luma'][i] if prev else '',prev['diff'][i] if prev else ''])
    lines=['# '+p['title']+(' · 接片复核' if plan['joins'] else ' · 单镜复核'),'',
           '共 %d 帧，%d fps，%d × %d。解码及时间戳检查通过。'%(n,p['fps'],p['width'],p['height'])]
    if 'guide' in plan:
        rec=scores['guide']=plan['guide']
        for role,title in [('current','本次'),('before','对照')]:
            if role in rec:
                v=rec[role]
                lines+=['',title+'　'+(v['run']+' · '+v['mode'] if 'run' in v else '本次使用的动作底片')]
        if 'changes' in rec:
            lines+=['','记录中有变化的条件　'+('、'.join(rec['changes']) or '已记录项未发现变化')+
                     '。检查覆盖镜头输入和可取得的本机参数，种子相同仍需核对采样过程。']
    if silent and not tracks:lines+=['','按故事卡静音试拍，文件无音轨。']
    if plan['joins']:
        lines+=['', '下表为 8 位 YUV 画面相邻帧逐像素亮度差的绝对值均值。沿用文件亮度范围，数值和 RGB 灰度口径不同。每一段含两端约四分之一秒。','',
                '| 接点与取帧 | 检查帧号 | 原峰值 | 新峰值 | 新峰所在帧 | 回看 |','|---|---|---|---|---|---|']
    else:
        scores['shot'],view=solo(dest,plan['shots'][0],curr,prev)
        lines+=view
    for i,t in enumerate(plan['joins']):
        cut=t['cut']
        lo=max(t['start']-handles,1)
        hi=min(t['end']+handles,n-1)
        current=measure(curr,cut,lo,hi)
        old=measure(prev,cut,lo,hi) if prev else None
        peak=current['peak_frame']
        # Always include both sides of the intended cut and the worst observed jump.
        ids=sorted(set([lo-1,hi,max(lo-1,peak-1),peak,cut-1,cut,*(round((lo-1)+(hi-lo+1)*f/9) for f in range(10))]))
        name='join-%02d.png'%(i+1)
        sheet(dest,curr,ids,min(len(ids),4),name)
        scores['joins'].append(dict(**t,window=[lo,hi],current=current,before=old,thumbnail_frames=ids,sheet=name))
        lines.append('| [%s](%s) | %d–%d | %s | %.2f | %d | %s |'%(t['focus'],name,lo,hi,'%.2f'%old['peak'] if old else '无对照',
               current['peak'],peak,'优先检查突变' if current['attention'] else '看动作连续性'))
    if prev:
        if not tracks and not old:lines+=['','两版均无音轨。']
        else:lines+=['','两版解码音频和采样规格'+('一致。' if scores['audio_pcm_equal'] else '有差异或缺少音频。')]
    if n>1:lines+=['','最值得放慢看的帧为 '+'、'.join(map(str,curr['metrics']['largest_changes']))+'。','']
    lines.extend(problems)
    if plan['joins']:
        lines+=['','提醒条件为均亮度跨帧改变超过 20，或峰值同时超过 20 和窗口中位数的三倍。灯光、快动作和设计硬切也可能触发。留意跳脚、重影、悬空、视线和音符，数值不作美术验收。']
    else:
        lines+=['','取帧按 8 位 YUV 的逐像素亮度差排序。灯光变化也会入选。按原速看完整动作，再放慢看接触、遮挡和视线。']
    if viewer:
        scores['viewer']=projection(dest,plan,curr,prev)
        lines[2:2]=['[打开同步看片页](同帧看片.html) · 静音，原速或半速。请保留同目录的图集。','']
    for role,src in [('current',file),('before',previous)]:
        if src:
            sha=digest(src)
            expect(sha==scores[role]['sha256'],'验片过程中影片已变化')
            if 'guide' in plan:expect(sha==plan['guide'][role]['sha256'],'影片与模型运行记录不符')
    lines+=['','[逐帧记录](frames.csv) · [机器可读报告](report.json)']
    (dest/'report.json').write_text(json.dumps(scores,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    (dest/'README.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print('已解码',n,'帧，转场',len(scores['joins']),'处。人工确认画面和声音后再选择。')
