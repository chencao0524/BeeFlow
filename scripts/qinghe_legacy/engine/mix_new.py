"""Original BeeFlow music editorial. Stems and dry impacts from the earlier project only.
Do not change the selected host voice pitch, speed, or timing.
"""
import sys,os,json,numpy as np,soundfile as sf,hashlib,subprocess
from pathlib import Path as P
from scipy import signal as ss
from scipy.ndimage import uniform_filter1d as avg,maximum_filter1d as peak
from functools import lru_cache
from paths import RUNTIME, AUDIO_LIBRARY, runtime_path, relative_to_root, source_path
R=48000
old=AUDIO_LIBRARY
if old is None:
    raise RuntimeError('QINGHE_AUDIO_LIBRARY 未设置，拒绝回退到历史批次音频')
names=['','纸上逢春','到达之前','窗外两站','空心一球','关灯以后']
pick=[None,1,3,4,2,3,4,5,1,5]
alts=[None,5,4,3,4,2,3,1,5,1]
def ramp(t,a,b):
    f=np.clip((t-a)/(b-a),0.,1.);return f*f*(3.-2.*f)
def flt(x,lo,hi):
    return ss.sosfilt(ss.butter(2,(lo,hi),btype='bandpass',fs=R,output='sos'),x,axis=0)
def db(x):return round(20*np.log10(x.std()+1.e-9),2)
def sha(p):return hashlib.sha256(P(p).read_bytes()).hexdigest()
@lru_cache(5)
def lib(j):
    w,r=sf.read(old/f's{j}/A1/foley.wav',always_2d=True);assert r==R;return w
def arrangement(num,final,voice,desired=None):
    src=old/f's{num}/cue.wav';bed,r=sf.read(src);assert r==R
    orig=len(bed)/R
    bpm,bar,offset=[None,(158.6,6,.080),(76.,4,0.),(99.,4,0.),(109.5,4,0.),(93.,4,0.)][num]
    expected=final-.135
    step=bar*60/bpm
    bars=max(1,round((expected*(desired or 1.)-orig)/step))
    seam=round(R*.126)
    def repeat(wave,beats,idx):
        span=round(R*60/bpm*beats)
        def cost(i):
            a=wave[i-seam:i];b=wave[i+span-seam:i+span]
            return np.mean((a-b)**2)+.25*np.mean((a+b)**2)+.00004*abs(i/len(wave)-.26)
        pts=[round((offset+j*step-.012)*R) for j in range(1,63) if offset+j*step>2.3 and offset+j*step+span/R<len(wave)/R-3.3]
        a=min(pts,key=cost)
        b=a+span
        u=np.linspace(0,np.pi/2,seam)[:,None]
        bridge=wave[b-seam:b]*np.cos(u)+wave[a-seam:a]*np.sin(u)
        ext=np.vstack((wave[:b-seam],bridge,wave[a:]))
        assert len(ext)==len(wave)+span
        return ext,[a/R,b/R,beats]
    sections=[];remain=bars
    while remain:
        use=min(remain,int((len(bed)/R-8.3)/step))
        if use<1:raise ValueError('This original track is too short for bar-aligned edits')
        if remain>use:use=min(use,(remain+1)//2)
        bed,edge=repeat(bed,use*bar,len(sections))
        remain-=use;sections.append(edge)
    tempo=len(bed)/(expected*R)
    assert .924<tempo<1.112,(tempo,num,bars,orig)
    buf=subprocess.run(['ffmpeg','-v','error','-f','f32le','-ac','2','-ar',str(R),'-i','pipe:0','-af',f'atempo={tempo:.10f}','-f','f32le','-ac','2','-ar',str(R),'pipe:1'],input=bed.astype('<f4').tobytes(),capture_output=True,check=True).stdout
    data=np.frombuffer(buf,'<f4').reshape(-1,2).astype('d');n=round(final*R)
    music=np.pad(data[:n],((0,max(0,n-len(data))),(0,0)))
    info=dict(song=names[num],src=relative_to_root(src),sha256=sha(src),before=orig,stereo=True,atempo=round(tempo,7),bpm=bpm,repeat_windows=sections,xfade=seam/R)
    return music,info
def load_mix_plan():
    path = source_path('mix_plan.json')
    if not path.is_file():
        raise RuntimeError('QINGHE 旧法运行合同缺少 source/mix_plan.json')
    plan = json.loads(path.read_text(encoding='utf-8'))
    if plan.get('status') not in {'ready', 'approved', 'pass'}:
        raise RuntimeError(f'mix_plan.status 未完成: {plan.get("status")}')
    music = plan.get('music') or {}
    if not isinstance(music.get('cue'), int):
        raise RuntimeError('mix_plan.music.cue 必须是整数')
    events = plan.get('foley_events')
    if not isinstance(events, list) or not events:
        raise RuntimeError('mix_plan.foley_events 必须是非空数组')
    return plan
def edit(k,tag,alternate=False):
    master=runtime_path('work',tag,str(k));master.mkdir(parents=True,exist_ok=True)
    times=json.loads(runtime_path('work','live',f'timeline{k}.json').read_text())
    narr,sr=sf.read(runtime_path('work','live',f's{k}.wav'));assert sr==24000
    v=ss.resample_poly(narr,2,1)
    v=ss.sosfilt(ss.butter(2,72,fs=R,btype='highpass',output='sos'),v)
    n=len(v);time=np.arange(n)/R;D=n/R
    env=np.sqrt(np.maximum(0,avg(v*v,6648)))
    v*=avg(np.clip((.071/np.maximum(.002,env))**.32,.717,1.37),2880)
    # De-ess only the loudest sharp transients, retain the body of Qinghe's consonants.
    sibilance=flt(v,5730,10800)
    ess=np.sqrt(np.maximum(0,avg(sibilance**2,1100)))
    v-=sibilance*avg(ramp(ess,.026,.061)*.267,1700)
    v*=.101/v.std()
    v*=avg(np.minimum(1,.548/np.maximum(.001,peak(abs(v),3100))),1736)
    q=times['groups']
    def t(i,j=0):return q[i][j]/24
    plan=load_mix_plan()
    num=int(plan['music']['cue'])
    desired=plan['music'].get('desired_speed')
    music,info=arrangement(num,D,v,desired)
    vocal=avg(np.minimum(1,peak(env,9500)*35),10778)
    music-=.255*flt(music,540,4400)
    music*=((1.34-.434*vocal)*ramp(time,.0,.161)*ramp(time,D-.152,D-1.13))[:,None]
    music_gain=float(plan.get('music_gain', .0171))
    music*=music_gain/music.std()
    f=np.zeros_like(music);moves=[]
    def use(srcno,start,end,at,level=.04,pan=0,speed=1.,freqs=None,fade=.012):
        seg=lib(srcno)[round(start*R):round(end*R)].mean(1);seg=ss.resample(seg,round(len(seg)/speed)) if speed!=1. else seg.copy()
        if freqs:seg=flt(seg,*freqs)
        m=len(seg);u=np.arange(m)/R;seg*=ramp(u,0,fade)*ramp(u,m/R,m/R-max(.012,min(m/R*.25,fade*3)))
        ix=round(at*R);ln=min(n-ix,m);assert ln>0 and ix>=0
        f[ix:ix+ln]+=seg[:ln,None]/max(.00001,abs(seg).max())*level*np.sqrt([1-pan,1+pan])
        moves.append([srcno,start,end,at,level,pan,speed])
    def click(t,amp=.039,p=0.,speed=1.):
        use(4,5.277,5.461,t,amp,p,speed,fade=.0019)
    def air(t,amp=.034,p=.12,speed=1.):
        use(4,1.48,2.13,t,amp,p,speed,fade=.051)
    def knock(t,lev=.065,p=.0,sp=1.0):
        use(4,23.599,23.958,t,lev,p,sp,(54,2740),.0018)
    def glide(a,j=.26):
        air(a-.16,.039,j,.86)
    measures={}
    def paper(a,p=.12,s=1,amp=.036):
        use(1,6.046,6.890,a,amp,p,s,fade=.014)
    def bend(a,amp=.025,p=.13,s=1.):
        use(1,4.075,4.446,a,amp,p,s,fade=.006)
    def soften(start,end,gain):
        music[:]*=(1-(1-gain)*ramp(time,start-.19,start+.111)*ramp(time,end+.181,end-.039))[:,None]
    def marks(seq,level=.038):
        for j,frame in enumerate(seq):click(frame/24,level,(-1)**j*.084,1+((j*5)%7-3)*.051)
    for event in plan.get("foley_events", []):
        use(int(event["source"]), float(event["start"]), float(event["end"]), float(event["at"]),
            float(event.get("level", .04)), float(event.get("pan", 0)), float(event.get("speed", 1)),
            tuple(event["freqs"]) if event.get("freqs") else None, float(event.get("fade", .012)))
    mixed=v[:,None]+music+f
    info['foley_sources']=[dict(src=relative_to_root(old/f's{j}/A1/foley.wav'),sha256=sha(old/f's{j}/A1/foley.wav'))for j in sorted({a[0] for a in moves})]
    out=dict(id=k,**info,rate=R,take=times['source'],duration=D,voice=db(v),music=db(music),foley=db(f),gap=round(db(v)-db(music),2),mix=db(mixed),pre_peak=round(abs(mixed).max(),3),cues=moves,measures=measures)
    assert abs(mixed).max()<.87
    for name,a in [('music',music),('voice',v),('foley',f),('mix',mixed)]:
        sf.write(master/(name+'.wav'),a,R,subtype='PCM_24')
    (master/'report.json').write_text(json.dumps(out,ensure_ascii=False,indent=1))
    print(k,out['song'],out['gap'],out['mix'],out['pre_peak'],out['measures'])
if __name__=='__main__':
    import before
    before.run(True)
    for k in (list(map(int,sys.argv[2:])) or range(1,10)):edit(k,sys.argv[1],sys.argv[1].startswith('option'))
