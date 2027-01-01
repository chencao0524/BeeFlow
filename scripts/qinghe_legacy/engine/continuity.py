"""Mastering is tied to the inspected take and interval, never an unreviewed preview."""
import json,hashlib,sys
from pathlib import Path as P
from paths import runtime_path, source_path
import numpy as np, soundfile as sf
def file_sha(p):
    m=hashlib.sha256()
    with P(p).open('rb') as h:
        for data in iter(lambda:h.read(8<<20),b''):m.update(data)
    return m.hexdigest()
def get(p):return json.loads(P(p).read_text())
def audit(j,record):
    label=j['label'];k=j['k']
    home=runtime_path('work','full',label)
    shot=get(home/'job.json')
    if {t:v for t,v in j.items() if t!='shiftFrames'}!={t:shot[t] for t in j if t!='shiftFrames'}:raise ValueError(label+' 版本')
    if not (record['status']=='selected' and record['note'].strip() and record['take']==label):raise ValueError(label+' 未完成选段')
    check=runtime_path('qa','check',record['review'])
    control=get(check/(label+'.json'));movement=get(check/(label+'-motion.json'))
    shift=j['shiftFrames']
    assert control['label']==label and control['shift']==shift==record['shift']
    assert file_sha(check/(label+'.mp4'))==control['sha256']==record['trim_sha256']
    meta=get(check/(label+'.trim.json'))
    assert meta['shift']==shift and meta['sha256']==control['sha256']
    assert control['face']>.97 and movement['n']==j['outF']-j['inF']
    # Selected method A. Load the saved whole shot, generated latent and actual driver clip.
    assert shot['source_model']=='LTX-2.5-mlx-q8-fixed'
    assert shot['transformer_sha256']=='3ec5ee0bdf03c00bcbd28e3770994267b028054991e015d1875a8e74cc0aea80'
    assert shot['driver'].startswith('reference audio /')
    sample=get(home/'sample.json')
    assert sample['label']==label and sample['latent']==file_sha(home/'clean7.npy')
    data=get(home/'decoded.json')
    assert data['rgb_sha256']==record['raw_sha256']==file_sha(home/'movie.rgb')
    from camera_gate import camera
    full_view=camera(label,shift)
    assert data['size']==shot['size'] and shot['n']==data['n']
    assert (home/'movie.rgb').stat().st_size==data['size'][0]*data['size'][1]*data['n']*3
    assert shot['fps']==24 and 0<=shot['first']+shift<=data['n']-movement['n']
    assert file_sha(source_path('cast%d.png'%k))==shot['portrait_sha256']
    sp=runtime_path('work','live','s%d.wav'%k)
    assert file_sha(sp)==shot['voice_sha256']
    audio,hz=sf.read(sp,dtype='float32')
    assert hz==24000 and audio.ndim==1
    excerpt=audio[j['inF']*1000:j['outF']*1000]
    target=hashlib.sha256(np.ascontiguousarray(excerpt).view('u1')).hexdigest()
    assert target==shot['excerpt_sha256']
    track,rate=sf.read(home/'speech.wav',dtype='float32')
    lead=shot['left_samples']
    assert len(track)==shot['n']*1000 and rate==24000
    assert len(track)>=lead+len(excerpt) and np.array_equal(track[lead:lead+len(excerpt)],excerpt)
    assert np.count_nonzero(track[:lead])==np.count_nonzero(track[lead+len(excerpt):])==0
    return {'k':k,'take':label,'method':'A','whole_view':full_view,'model':shot['source_model'],'driver_sha256':file_sha(home/'speech.wav'),'latent_sha256':sample['latent'],'raw_sha256':data['rgb_sha256'],'source_voice_sha256':shot['voice_sha256'],'shift':shift,'at':[j['inF'],j['outF']],'review':record['review'],'offset':control['offset'],'confidence':control['conf'],'jaw_lip_motion':movement['jaw_vs_lowerlip'],'note':record['note']}
def run(stage):
    records=get('source/approved.json');last=0;checked=[]
    assert len(stage.positions)==len(stage.jobs)>0
    for job,p in zip(stage.jobs,stage.positions):
        x,y,w,h,r=p
        assert y-h/2>160 and y+h/2<1436 and x+w/2<=988 and x-w/2>40
        assert last<=job['inF']<job['outF']<=stage.n
        from eva import pose_at
        for f in range(job['inF'],job['outF']):
            assert np.array_equal(np.rint(pose_at(stage.windows,f)[:5]),p), (job['label'],f,'window mismatch')
        checked.append(audit(job,records[job['label']]))
        last=job['outF']
    return checked
if __name__=='__main__':
    from theater import stage
    for k in sys.argv[1:]:print(json.dumps(run(stage(int(k))),ensure_ascii=False))
