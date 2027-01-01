import sys,os,subprocess as sp,time,json,hashlib,importlib
from pathlib import Path as P
from paths import RUNTIME, runtime_path
from live import *
def stage(k):
    os.environ.setdefault('PALETTE',str(k))
    cls=importlib.import_module(STORY[k-1]['key']+'look').Film
    return cls(k)
def review(k,edition,frames=None):
    q=stage(k)
    final=runtime_path('qa',edition,str(k));final.mkdir(parents=True,exist_ok=True)
    marks=frames or sorted(set([0,24,48,119,q.n-26,q.n-1]+[int((i+j)/2) for i,j in zip(q.fr,q.fr[1:]+[q.n])]))
    cols=int(os.getenv('COLS','5'));nx=int(os.getenv('NX','247'))
    ny=round(nx*16/9);box=Image.new('RGB',(cols*(nx+3),((len(marks)+cols-1)//cols)*(ny+24)),(10,17,23))
    for i,m in enumerate(marks):
        img=q.make(m)
        img.save(final/('%04d.jpg'%m),quality=97,subsampling=0)
        x=i%cols*(nx+3);y=i//cols*(ny+24)
        thumb=img.resize((nx,ny),Image.Resampling.LANCZOS);box.paste(thumb,(x,y))
        ImageDraw.Draw(box).text((x+4,y+ny+1),'%04d   %.2fs'%(m,m/24),fill=WHITE,font=font('din',17))
    box.save(final/'sheet.jpg',quality=96)
    return final
def render(k,tag,start=0,end=None):
    import before
    before.run(True)
    assert not os.getenv('SKETCH')
    stageobj=stage(k);key=stageobj.story['key']
    import continuity
    decisions=continuity.run(stageobj) if getattr(stageobj,'jobs',[]) else {'mode':'old-qinghe-native-no-host','host_jobs':0}
    dest=runtime_path('work',tag,key);dest.mkdir(parents=True,exist_ok=True)
    if end is None:end=stageobj.n
    assert start>=0 and end<=stageobj.n
    out=dest/('%04d-%04d.mp4'%(start,end));tmp=out.with_suffix('.ing.mp4')
    assert not out.exists(),str(out)
    tr=os.environ.get('TR','3');crf=os.environ.get('CRF','15.2')
    args=['ffmpeg','-y','-v','error','-threads','1','-filter_threads','1','-f','rawvideo','-pix_fmt','rgb24','-s','1080x1920','-framerate','24','-i','-','-an','-vf','scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int,format=yuv420p','-c:v','libx264','-threads',tr,'-preset',os.getenv('PRESET','veryfast'),'-crf',crf,'-pix_fmt','yuv420p','-profile:v','high','-level:v','4.1','-g','48','-maxrate','18M','-bufsize','34M','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-color_range','tv','-movflags','+faststart',str(tmp)]
    p=sp.Popen(args,stdin=sp.PIPE)
    st=time.monotonic();i=start
    try:
        for i in range(start,end):
            im=stageobj.make(i)
            p.stdin.write(im.tobytes())
            if (i-start)%96==0:print(key,i,end,round(time.monotonic()-st,3),flush=True)
    finally:
        p.stdin.close();rc=p.wait()
    assert rc==0 and i==end-1
    tmp.rename(out)
    meta={'k':k,'begin':start,'end':end,'total':end-start,'n':stageobj.n,'file':str(out),'duration':(end-start)/24,'command':args,'host':stageobj.jobs,'checks':decisions,'elapsed':round(time.monotonic()-st,3)}
    write(out.with_suffix('.json'),meta);print('FIN',key,str(out),meta['elapsed'])
if __name__=='__main__':
    op=sys.argv[1];k=int(sys.argv[2]);tag=sys.argv[3];numbers=list(map(int,sys.argv[4:]))
    if op=='page':print(review(k,tag,numbers))
    if op=='render':render(k,tag,*numbers)
