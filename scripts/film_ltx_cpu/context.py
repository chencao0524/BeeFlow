"""Offline text projection. Stage large encoder weights in unlinked local files."""
import hashlib, json, math, mmap, os, shutil, tempfile
import torch
import torch.nn.functional as F
from .ops import WEIGHT, Weights, disp, gelu, heads, log, rms, rope_table, rotate, sa, unheads

checked={'text_encoder':'ea8cc99cd244c063751886166055942e2e0f0dbed1d8d82f01f7a4fe2488f157',
         'connector':'028792ba757f509fef60b364a72976a86990930f29757f616a29149150476243'}
class ReadOnce(Weights):
    def __init__(self,name,folder,prefix=None):
        assert name in checked
        self.prefix=prefix if prefix is not None else name.split('-')[0]+'.'
        path=WEIGHT/(name+'.safetensors')
        size=path.stat().st_size
        assert shutil.disk_usage(folder).free>size+20*1024**3
        self.handle=tempfile.TemporaryFile(dir=folder)
        h=hashlib.sha256()
        with path.open('rb') as reader:
            for i in range(0,size,16*1024**2):
                count=min(16*1024**2,size-i)
                for retry in range(3):
                    try:
                        part=os.pread(reader.fileno(),count,i)
                        if len(part)!=count:raise OSError('short weight record')
                        break
                    except OSError:
                        if retry>=2:raise
                        log('retry',name,i)
                h.update(part)
                assert self.handle.write(part)==count
                if i%(4*1024**3)==0:log(name,'temporary local read',i,'of',size)
        self.handle.flush()
        assert self.handle.tell()==size and h.hexdigest()==checked[name]
        self.base=mmap.mmap(self.handle.fileno(),0,access=mmap.ACCESS_COPY)
        self.start=8+int.from_bytes(self.base[:8],'little')
        self.h={k[len(self.prefix):]:v for k,v in json.loads(self.base[8:self.start]).items() if k.startswith(self.prefix) and k!='__metadata__'}
        self.used=set()
        assert self.h
        log(name,'verified',h.hexdigest())

def gemma_freq(n,g):
    d=512 if g else 256
    active=64 if g else 128
    base=1.e6 if g else 1.e4
    freq=base**(-torch.arange(0,2*active,2).float()/d)
    a=torch.outer(torch.arange(1024-n,1024).float(),F.pad(freq,(0,d//2-active)))
    return a.cos(),a.sin()

def encode(ids,folder):
    w=ReadOnce('text_encoder',folder)
    x=w['model.embed_tokens.weight'][ids].float()*math.sqrt(3840)
    log('Gemma4',x.shape,disp(x))
    st=[rms(x)]
    rots=[gemma_freq(len(ids),g) for g in [False,True]]
    for i in range(48):
        p=f'model.layers.{i}.'
        g=(i%6==5)
        a=p+'self_attn.'
        n=w.rms(x,p+'input_layernorm')
        kv=1 if g else 8
        q=rotate(w.rms(heads(w.fc(n,a+'q_proj'),16),a+'q_norm'),rots[g])
        k=heads(w.fc(n,a+'k_proj'),kv)
        v=rms(k if g else heads(w.fc(n,a+'v_proj'),kv))
        k=rotate(w.rms(k,a+'k_norm'),rots[g])
        h=sa(q,k.repeat_interleave(16//kv,0),v.repeat_interleave(16//kv,0),causal=True,scale=1.)
        x=x+w.rms(w.fc(unheads(h),a+'o_proj'),p+'post_attention_layernorm')
        n=w.rms(x,p+'pre_feedforward_layernorm')
        h=w.fc(gelu(w.fc(n,p+'mlp.gate_proj'))*w.fc(n,p+'mlp.up_proj'),p+'mlp.down_proj')
        x=(x+w.rms(h,p+'post_feedforward_layernorm'))*w.w(p+'layer_scalar')
        st.append(rms(x))
        if i%6 in (0,5):log('Gemma layer',i,disp(x))
    st[-1]=rms(w.rms(x,'model.norm'))
    x=torch.stack(st,dim=-1).reshape(len(ids),3840*49)
    del st
    log('normalized interleaved layers',x.shape,disp(x))
    out={}
    for kind,dim in [('video',4096),('audio',2048)]:
        out[kind]=w.fc(x*math.sqrt(dim/3840),f'text_embedding_projection.{kind}_aggregate_embed')
        log('projection',kind,disp(out[kind]))
    assert not w.unused(),w.unused()[:10]
    return out

def connect(w,kind,valid):
    dim=valid.size(-1)
    p=kind+'_embeddings_connector.'
    x=w.w(p+'learnable_registers').repeat(8,1)
    x[:len(valid)]=valid
    pos=rope_table(torch.arange(1024.)[:,None],dim,[4096])
    for i in range(8):
        r=p+f'transformer_1d_blocks.{i}.'
        n=rms(x)
        a=r+'attn1.'
        q=rotate(heads(w.rms(w.fc(n,a+'to_q'),a+'q_norm',1.e-5)),pos)
        k=rotate(heads(w.rms(w.fc(n,a+'to_k'),a+'k_norm',1.e-5)),pos)
        v=heads(w.fc(n,a+'to_v'))
        gates=2*torch.sigmoid(w.fc(n,a+'to_gate_logits')).T[:,:,None]
        x=x+w.fc(unheads(sa(q,k,v)*gates),a+'to_out.0')
        x=x+w.fc(gelu(w.fc(rms(x),r+'ff.net.0.proj')),r+'ff.net.2')
        log(kind,'connector layer',i,disp(x))
    return rms(x)
