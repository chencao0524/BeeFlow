"""Batch-one, offline FP32 CPU operations for this Mac's existing LTX 2.5 MLX weights."""
import os, ctypes as ct, time, hashlib, math, json, mmap, resource, gc
from pathlib import Path
import torch
import torch.nn.functional as F
torch.set_grad_enabled(False)
torch.set_num_threads(int(os.environ.get('OMP_NUM_THREADS','8')))
torch.set_num_interop_threads(1)
import subprocess
import tempfile

configured_weight=os.environ.get('BEEFLOW_LTX_WEIGHTS')
if not configured_weight:
    raise ValueError('本地 CPU 适配器需要显式配置 BEEFLOW_LTX_WEIGHTS')
WEIGHT=Path(configured_weight).expanduser()
if not WEIGHT.is_absolute() or not WEIGHT.is_dir():
    raise ValueError("找不到本地 LTX 2.5 模型目录")
# Build the small Apple Silicon matrix kernel from the installed source.
# The library is mapped before its private temporary directory goes away.
with tempfile.TemporaryDirectory(prefix="beeflow-mat-") as tmp:
    lib=Path(tmp)/'kernels.dylib'
    subprocess.run(['/usr/bin/clang++','-std=c++17','-mcpu=native','-O3','-fblocks',
                    '-Wno-deprecated-declarations','-fno-strict-aliasing','-framework','Accelerate',
                    str(Path(__file__).with_name('kernels.cpp')),'-dynamiclib','-o',str(lib)],check=True)
    L=ct.CDLL(str(lib))
ptr=ct.c_void_p
L.mm.argtypes=[ptr]*3+[ct.c_int]*6
L.mm.restype=ct.c_int
L.unpack64.argtypes=[ptr]*4+[ct.c_size_t]
L.unpack64.restype=None
t0=time.perf_counter()
def log(*items):
    print('[%6.1f s, peak %.2f GiB]'%(time.perf_counter()-t0,resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/2**30),*items,flush=True)
def digest(path):
    with open(path,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def disp(x):
    return [round(float(v),6) for v in (x.mean(),x.std(),x.amin(),x.amax())]
def gemm(a,b):
    a=a.contiguous()
    b=b.contiguous()
    k=a.shape[-1];n=b.shape[0];m=a.numel()//k
    assert a.dtype==b.dtype==torch.float32 and b.shape==(n,k)
    o=torch.empty((*a.shape[:-1],n),dtype=a.dtype)
    assert L.mm(a.data_ptr(),b.data_ptr(),o.data_ptr(),m,n,k,-1,0,0)==0
    return o
class Weights:
    def __init__(self,name,prefix=None):
        fname=WEIGHT/(name+'.safetensors')
        self.prefix=prefix if prefix!=None else name.split('-')[0]+'.'
        self.handle=fname.open('rb')
        if name=='transformer-distilled':
            # The read-only external model failed a file-mapped page-in (SIGBUS).
            # Load each range once into an anonymous map. Validate the checkpoint
            # against its content-addressed blob before resuming any sampling.
            total=os.fstat(self.handle.fileno()).st_size
            self.base=mmap.mmap(-1,total)
            chunk=16*1024*1024
            found=hashlib.sha256()
            for index in range(0,total,chunk):
                want=min(chunk,total-index)
                for trial in range(3):
                    try:
                        data=os.pread(self.handle.fileno(),want,index)
                        if len(data)!=want:raise OSError('short read at %d'%index)
                    except OSError:
                        if trial==2:raise
                        log('retrying input offset',index)
                        continue
                    break
                self.base[index:index+want]=data
                found.update(data)
                if index%(4*1024**3)==0:log('reading local camera model',index,total)
            assert found.hexdigest()=='3ec5ee0bdf03c00bcbd28e3770994267b028054991e015d1875a8e74cc0aea80'
            log('model SHA-256 verified',found.hexdigest())
        else:
            self.base=mmap.mmap(self.handle.fileno(),0,access=mmap.ACCESS_COPY)
        self.start=8+int.from_bytes(self.base[:8],'little')
        self.h={k[len(self.prefix):]:v for k,v in json.loads(self.base[8:self.start]).items() if k.startswith(self.prefix) and k!='__metadata__'}
        self.used=set()
        assert self.h,name
    def __contains__(self,k):return k in self.h
    def __getitem__(self,k):
        v=self.h[k];self.used.add(k)
        dtype={'F32':torch.float32,'BF16':torch.bfloat16,'F16':torch.float16,'U32':torch.uint8}[v['dtype']]
        s=list(v['shape'])
        if v['dtype']=='U32':s[-1]*=4
        a,b=v['data_offsets']
        assert b-a==math.prod(s)*dtype.itemsize,k
        return torch.frombuffer(self.base,dtype=dtype,offset=self.start+a,count=math.prod(s)).view(s)
    def w(self,k):return self[k].float()
    def params(self,name):
        x=self[name+'.weight']
        if x.dtype!=torch.uint8:return x.float()
        sc=self[name+'.scales'];bi=self[name+'.biases']
        assert x.numel()==sc.numel()*64==bi.numel()*64
        assert sc.dtype==bi.dtype==torch.bfloat16
        v=torch.empty(x.shape,dtype=torch.float32)
        L.unpack64(x.data_ptr(),sc.data_ptr(),bi.data_ptr(),v.data_ptr(),sc.numel())
        return v
    def fc(self,x,name):
        mat=self[name+'.weight']
        if mat.numel()>100_000_000 and mat.dtype==torch.bfloat16:
            # Gemma's wide column projection. Do not allocate a 3 GiB buffer.
            y=torch.cat([gemm(x,part.float()) for part in mat.split(224)],dim=-1)
        else:
            y=gemm(x,self.params(name))
        if name+'.bias' in self.h:y+=self.w(name+'.bias')
        return y
    def rms(self,x,name,eps=1.e-6):return rms(x,self.w(name+'.weight'),eps)
    def unused(self):
        return sorted(set(self.h)-self.used)
def rms(x,wt=None,eps=1.e-6):
    return F.rms_norm(x,(x.shape[-1],),wt,eps)
def gelu(x):return F.gelu(x,approximate='tanh')
def heads(x,num=32):
    return x.view(x.shape[0],num,-1).transpose(0,1)
def unheads(x):
    return x.transpose(0,1).reshape(x.shape[1],-1)
def rope_table(pos,dim,maximum,heads_n=32):
    # LTX builds frequencies alternating the temporal and spatial axes, then left-padding to dim/2.
    nd=pos.shape[-1]
    ind=10000.**torch.linspace(0.,1.,dim//(2*nd),dtype=torch.float64)
    basis=(ind*(math.pi/2)).float()
    z=((2*pos/torch.tensor(maximum).float()-1).unsqueeze(1)*basis[:,None]).flatten(1)
    x=F.pad(z,(dim//2-z.shape[-1],0))
    z=x.view(pos.shape[0],heads_n,-1).transpose(0,1).contiguous()
    return z.cos(),z.sin()
def rotate(x,angles):
    co,si=angles
    l,r=x.chunk(2,-1)
    return torch.cat([l*co-r*si,l*si+r*co],-1)
def sa(q,k,v,causal=False,scale=None):
    return F.scaled_dot_product_attention(q[None],k[None],v[None],is_causal=causal,scale=scale)[0]
