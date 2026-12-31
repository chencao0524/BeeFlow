"""Offline LTX 2.5 guide adapter for a trusted BeeFlow runtime on this Mac.
The motion setting is an experimental BeeFlow sampling rule. It encodes the
entire clip causally and mixes its estimate into the denoiser over time. It
does not implement another vendor's motion API and adds no RGB frames.
"""
import os,sys,subprocess as sp,hashlib,json,time,tempfile
from pathlib import Path

HOME=Path(__file__).resolve().parents[1]
# Only allow operators installed with BeeFlow. Shoot directories contain data.
LIB=HOME/'scripts/film_ltx_cpu'
sys.path.insert(0,str(LIB.parent))
from film_ltx_cpu import vae,context
import numpy as np
from PIL import Image
from film_ltx_cpu.ops import WEIGHT,torch,digest,log,Weights
from film_ltx_cpu.diffusion import Shot,initial,conditions,SIGMAS,step

# Lower the contribution at the final step to let the network refine surfaces.
GAIN=(.75,.78,.82,.85,.90,.91,.79,.23)
def put(p,x):
    with p.open('x')as f:json.dump(x,f,ensure_ascii=False,indent=1)
def text_input(file,folder):
    sha=digest(file)
    # Tokenization in the existing, offline tokenizer environment. The batch
    # only supplies plain text. It never supplies paths to executable code.
    py=Path(os.environ.get('BEEFLOW_LTX_TOKENIZER_PYTHON',sys.executable)).expanduser()
    assert py.is_absolute() and py.is_file()
    script="""from transformers import AutoTokenizer
from pathlib import Path
import json,sys
v=AutoTokenizer.from_pretrained(sys.argv[1],local_files_only=True,trust_remote_code=False)
ids=v.encode(Path(sys.argv[2]).read_text().strip())
assert 0<len(ids)<=1024
print(json.dumps(ids))"""
    ids=json.loads(sp.check_output([str(py),'-I','-B','-c',script,str(WEIGHT),str(file)],text=True))
    # Text tensors stay inside the current batch. A changed tokenizer, prompt,
    # checkpoint recipe or CPU operators invalidate the cache.
    cache=folder.parents[1]/'cache'/'ltx-text'
    assert cache==cache.resolve()
    cache.mkdir(parents=True,exist_ok=True)
    key=hashlib.sha256(json.dumps([sha,ids,digest(LIB/'context.py'),digest(LIB/'ops.py'),
                                  digest(LIB/'kernels.cpp')]).encode()).hexdigest()
    old=cache/(key+'.pt')
    assert not old.is_symlink()
    if old.is_file():
        item=torch.load(old,weights_only=True,map_location='cpu')
        assert item['sha256']==sha and item['key']==key
        for kind,width in [('video',4096),('audio',2048)]:
            assert tuple(item[kind].shape)==(1024,width) and torch.isfinite(item[kind]).all()
        return item,dict(kind='matching-text-cache',tokens=len(ids),key=key,sha256=digest(old))
    z=context.encode(torch.tensor(ids),folder)
    w=context.ReadOnce('connector',folder)
    obj=dict(key=key,sha256=sha)
    for k in ['video','audio']:
        obj[k]=context.connect(w,k,z[k])
        assert torch.isfinite(obj[k]).all()
    with tempfile.NamedTemporaryFile(dir=cache) as f:
        torch.save(obj,f)
        f.flush()
        os.link(f.name,old)
    return obj,dict(kind='offline-encode',tokens=len(ids),key=key,sha256=digest(old))

def drive(report,load_weights=Weights):
    wall=time.perf_counter()
    plan=json.loads(report.read_text())
    folder=report.parent
    assert folder.parent.parent.parent==Path.cwd().resolve()
    assert plan['engine']=='ltx-2.5-mlx-q8-fixed' and not plan['online']
    paths={k:Path.cwd()/v['path']for k,v in plan['inputs'].items()}
    for k,p in paths.items():
        assert p==p.resolve() and p.is_relative_to(Path.cwd()) and digest(p)==plan['inputs'][k]['sha256']
    ctx,src=text_input(paths['prompt'],folder)
    width,height,n,fps,seed=map(plan.get,('width','height','frames','fps','seed'))
    fr,h,w=1+(n-1)//8,height//32,width//32
    shape=(fr,h,w,128)
    na=round(n*25/fps)
    def normalized(arr):
        return torch.from_numpy(np.ascontiguousarray(arr).copy()).float()/127.5-1.
    refs={}
    for role,k in [('first',0),('last',n-1)]:
        if role not in paths:continue
        with Image.open(paths[role])as im:
            arr=np.array(im.convert('RGB').resize((width,height),Image.Resampling.LANCZOS))
        refs[k]=vae.encode_guide(normalized(arr[None]))
        assert tuple(refs[k].shape)==(1,h,w,128)
    guide=None
    ff=['ffmpeg','-nostdin','-loglevel','error','-n','-threads','2','-filter_threads','2']
    if 'motion' in paths:
        frames=sp.check_output(ff+['-protocol_whitelist','file','-i',str(paths['motion']),'-vf',
           f'scale={width}:{height}:flags=lanczos','-fps_mode','passthrough','-an','-f','rawvideo','-pix_fmt','rgb24','pipe:1'])
        arr=np.frombuffer(frames,dtype='u1').reshape(n,height,width,3)
        guide=vae.encode_guide(normalized(arr))
        assert tuple(guide.shape)==shape and torch.isfinite(guide).all()
        guide=guide.reshape(-1,128)
        del arr,frames
    shot=Shot(fr,h,w,fps,na,refs)
    assert (shot.tail>0)==('last' in paths)
    conf=dict(engine=plan['engine'],seed=seed,source=src,latent_shape=shape,sigmas=SIGMAS,
              guide_mix=list(GAIN) if guide is not None else [],guide_frames=0 if guide is None else n,
              anchors=sorted(refs),first=plan['inputs']['first']['sha256'],last_condition='last'in paths,
              software={'scripts/film_ltx.py':digest(Path(__file__)),**{str(p.relative_to(HOME)):digest(p) for p in
                sorted(LIB.glob('*.py'))+[LIB/'kernels.cpp']}},
              torch=str(torch.__version__),online=False,audio_output=False)
    put(folder/'local.json',conf)
    rng=torch.Generator().manual_seed(seed+10000)
    v=shot.init(initial((shot.count,128),seed))
    a=initial((na,128),seed+1)
    model=load_weights('transformer-distilled')
    rows=conditions(model,SIGMAS)
    elapsed=[]
    assert len(GAIN)==len(SIGMAS)-1
    for j,(s,t) in enumerate(zip(SIGMAS,SIGMAS[1:])):
        t0=time.perf_counter()
        log('step',j+1,'of',len(GAIN),s,t)
        x0,y0=shot.predict(model,v,a,ctx,rows,s)
        if guide is not None:
            r=slice(shot.start,shot.count)
            x0[r]=torch.lerp(x0[r],guide[r],GAIN[j])
        v=shot.apply(step(v,x0,s,t,rng,sample_tokens=shot.count))
        a=step(a,y0,s,t,rng)
        assert torch.isfinite(v).all() and torch.isfinite(a).all()
        assert torch.equal(torch.cat([v[:shot.start],v[shot.count:]]),shot.ref)
        elapsed.append(time.perf_counter()-t0)
    assert not model.unused()
    del model
    rgb=vae.pixels(vae.decode(v[:shot.count].reshape(shape),False))
    assert rgb.shape==(n,height,width,3)
    checks=[hashlib.sha256(np.ascontiguousarray(f)).hexdigest()for f in rgb]
    assert len(set(checks))==n
    clip=folder/'result.mp4'
    sp.run(ff+['-f','rawvideo','-pix_fmt','rgb24','-s',f'{width}x{height}','-r',str(fps),'-i','pipe:0',
       '-an','-vf','scale=out_color_matrix=bt709,format=yuv420p','-colorspace','bt709','-color_primaries','bt709',
       '-color_trc','bt709','-c:v','libx264','-threads','3','-crf','13','-movflags','+faststart',str(clip)],
       input=rgb.tobytes(),check=True)
    put(folder/'observed.json',dict(decodedBeforeEncode=checks,times=elapsed,wall=time.perf_counter()-wall,sha256=digest(clip)))
    log('complete',n,checks[0])

if __name__=='__main__':
    drive(Path(sys.argv[1]).resolve())
