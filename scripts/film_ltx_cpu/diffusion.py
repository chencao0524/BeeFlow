"""Eight-step distilled prediction with explicit clean frame tokens."""
import math
import torch
import torch.nn.functional as F
from .ops import disp, heads, log, rms, rope_table, rotate, sa, unheads

SIGMAS=(1.,0.99375,0.9875,0.98125,0.975,0.909375,0.725,0.421875,0.)
def angles(fr,h,w,fps,a):
    fi=torch.arange(fr).float()*8
    ft=((fi-7).clamp(min=0)+fi+1)/(2*fps)
    fh=torch.arange(h).float()*32+16
    fw=torch.arange(w).float()*32+16
    vp=torch.cartesian_prod(ft,fh,fw)
    ai=torch.arange(a).float()[:,None]*4.
    ap=((ai-3).clamp(min=0)+ai+1)/200.
    ar=rope_table(ap,2048,[20])
    return (rope_table(vp,4096,[20,2048,2048]),ar,rope_table(vp[:,:1],2048,[20]),ar)

def embedding(sigmas):
    mul=(torch.tensor(sigmas).bfloat16()*1000).float()
    freq=torch.exp(-math.log(1.e4)*torch.arange(128).float()/128.)
    a=mul[:,None]*freq[None,:]
    return torch.cat([a.cos(),a.sin()],-1)
def conditions(w,sigmas):
    t=embedding(sigmas)
    def proj(p):
        s=p+'adaln_single.'
        a=s+'emb.timestep_embedder.'
        e=w.fc(F.silu(w.fc(t,a+'linear1')),a+'linear2')
        return w.fc(F.silu(e),s+'linear').reshape(len(t),-1,e.shape[-1]),e
    def get(p,kind,cross):
        m,e=proj(p)
        shift=proj('av_ca_'+kind+'_scale_shift_')[0]
        gate=proj('av_ca_'+cross+'_gate_')[0]
        prm=proj(p+'prompt_')[0]
        return m,e,torch.cat((shift,gate),dim=1),prm
    v=get('','video','a2v')
    a=get('audio_','audio','v2a')
    return {s:(tuple(x[i] for x in v),tuple(x[i] for x in a)) for i,s in enumerate(sigmas)}
def attn(w,p,x,kv=None,qr=None,kr=None,mask=None):
    if kv is None:kv=x
    q=heads(w.rms(w.fc(x,p+'to_q'),p+'q_norm'))
    k=heads(w.rms(w.fc(kv,p+'to_k'),p+'k_norm'))
    v=heads(w.fc(kv,p+'to_v'))
    if qr is not None:
        q=rotate(q,qr)
        k=rotate(k,qr if kr is None else kr)
    gate=(2*torch.sigmoid(w.fc(x,p+'to_gate_logits'))).T[:,:,None]
    if mask is None:
        y=sa(q,k,v)
    else:
        y=F.scaled_dot_product_attention(q[None],k[None],v[None],attn_mask=mask)[0]
    return w.fc(unheads(y*gate),p+'to_out')

def mod(x,shift,scale):return torch.addcmul(shift,x,1.+scale)
def first(w,r,x,cond,kind,txt,rope,mask=None):
    c,_,av,prm=cond
    p=r+('audio_' if kind=='audio' else '')
    a=c+w.w(p+'scale_shift_table')
    z=av+w.w(r+'scale_shift_table_a2v_ca_'+kind)
    t=prm+w.w(p+'prompt_scale_shift_table')
    h=attn(w,p+'attn1.',mod(rms(x),a[0],a[1]),qr=rope)
    x=torch.addcmul(x,h,a[2])
    del h
    h=attn(w,p+'attn2.',mod(rms(x),a[6],a[7]),mod(txt,t[0],t[1]),mask=mask)
    return torch.addcmul(x,h,a[8]),a,z
def ff(w,r,x,a):
    y=mod(rms(x),a[3],a[4])
    y=w.fc(y,r+'proj_in')
    y=F.gelu(y,approximate='tanh')
    y=w.fc(y,r+'proj_out')
    return torch.addcmul(x,y,a[5])

def final(w,p,x,e):
    t=w.w(p+'scale_shift_table')+e
    return w.fc(mod(F.layer_norm(x,(x.size(-1),),eps=1e-6),t[0],t[1]),p+'proj_out')

def step(x,x0,s,n,rng,*,sample_tokens=None):
    """Keep the same noise for the same shot when a last-frame reference is added.

    References after sample_tokens stay clean. Drawing noise for them and
    immediately replacing it would shift the generator for every later draw.
    Keep the prefix draw unchanged for compatibility with first-only runs.
    """
    if sample_tokens is not None and sample_tokens != x.shape[0]:
        if not 0 < sample_tokens < x.shape[0]:
            raise ValueError('invalid sample length')
        body=step(x[:sample_tokens],x0[:sample_tokens],s,n,rng)
        return torch.cat((body,x0[sample_tokens:]),dim=0)
    if n==0:return x0
    down=n*n/s
    ratio=down/s
    alpha=(1.-n)/(1.-down)
    coeff=math.sqrt(max(n*n-down*down*alpha*alpha,0.))
    return (ratio*x+(1-ratio)*x0)*alpha+torch.randn(x.shape,generator=rng)*coeff

def initial(shape,seed):
    return torch.randn(shape,generator=torch.Generator().manual_seed(seed))

class Shot:
    """Group all clean tokens together at the ends; get AdaLN values from just two embeddings."""
    def __init__(self,fr,h,w,fps,na,images):
        self.fr=fr;self.h=h;self.w=w;self.fps=fps
        self.n=h*w
        self.count=fr*h*w
        self.start=self.n if 0 in images else 0
        self.tail=self.n*len([f for f in images if f>0])
        self.masked=bool(self.tail or self.start)
        self.frames=sorted(images)
        self.images=images
        self.ref=None
        if self.masked:
            self.ref=torch.cat([images[i].reshape(-1,128) for i in self.frames])
        self.slices=[]
        if self.start:self.slices.append((slice(0,self.start),1))
        self.slices.append((slice(self.start,self.count),0))
        if self.tail:self.slices.append((slice(self.count,None),1))
        self.rot=angles(fr,h,w,fps,na)
        if self.tail:
            gh=torch.arange(h).float()*32+16
            gw=torch.arange(w).float()*32+16
            ts=torch.tensor([(t+.5)/fps for t in self.frames if t>0])
            vp=torch.cartesian_prod(ts,gh,gw)
            add=rope_table(vp,4096,[20,2048,2048])
            add_cross=rope_table(vp[:,0:1],2048,[20])
            join=lambda a,b:tuple(torch.cat((x,y),1) for x,y in zip(a,b))
            self.rot=(join(self.rot[0],add),self.rot[1],join(self.rot[2],add_cross),self.rot[3])
    def apply(self,x):
        if self.start:x[:self.start]=self.ref[:self.start]
        if self.tail:x[self.count:]=self.ref[self.start:]
        return x
    def init(self,v):
        if self.tail:v=torch.cat((v,self.ref[self.start:]),0)
        return self.apply(v)
    def tables(self,m,p,vc,vc0):
        t=m.w(p+'scale_shift_table')
        z=m.w(p+'scale_shift_table_a2v_ca_video')
        c=(vc[0]+t,vc0[0]+t)
        av=(vc[2]+z,vc0[2]+z)
        return c,av,vc[3]+m.w(p+'prompt_scale_shift_table')
    def aff(self,x,pair,sh,sc):
        y=torch.empty_like(x)
        for select,i in self.slices:
            torch.addcmul(pair[i][sh],x[select],1.+pair[i][sc],out=y[select])
        return y
    def residual(self,x,h,pair,gate):
        for select,i in self.slices:
            x[select].addcmul_(h[select],pair[i][gate])
        return x
    def layer(self,m,i,v,a,vc,ac,vc0,ctx,mask=None):
        r=f'transformer_blocks.{i}.'
        vm,va,prm=self.tables(m,r,vc,vc0)
        h=attn(m,r+'attn1.',self.aff(rms(v),vm,0,1),qr=self.rot[0])
        v=self.residual(v,h,vm,2)
        del h
        h=attn(m,r+'attn2.',self.aff(rms(v),vm,6,7),mod(ctx['video'],prm[0],prm[1]),mask=mask)
        v=self.residual(v,h,vm,8)
        del h
        a,am,aa=first(m,r,a,ac,'audio',ctx['audio'],self.rot[1])
        vn,an=rms(v),rms(a)
        h=attn(m,r+'audio_to_video_attn.',self.aff(vn,va,1,0),mod(an,aa[1],aa[0]),self.rot[2],self.rot[3])
        # A/V gates use the global scalar timestep even on clean video tokens.
        v.addcmul_(h,va[0][4])
        del h
        h=attn(m,r+'video_to_audio_attn.',mod(an,aa[3],aa[2]),self.aff(vn,va,3,2),self.rot[3],self.rot[2])
        a=torch.addcmul(a,h,aa[4])
        del vn,an,h
        y=m.fc(self.aff(rms(v),vm,3,4),r+'ff.proj_in')
        y=F.gelu(y,approximate='tanh')
        y=m.fc(y,r+'ff.proj_out')
        v=self.residual(v,y,vm,5)
        return v,ff(m,r+'audio_ff.',a,am)
    def predict(self,m,vi,ai,ctx,rows,sig,mask=None):
        v=m.fc(vi,'patchify_proj')
        v[:self.n]+=m.w('keyframes_abs_pos_embedding')
        a=m.fc(ai,'audio_patchify_proj')
        vc,ac=rows[sig]
        vc0=rows[0.][0]
        for i in range(48):
            v,a=self.layer(m,i,v,a,vc,ac,vc0,ctx,mask)
            if (i+1)%8==0 or i==0:
                log('block',i+1,'v',disp(v),'a',disp(a))
                assert torch.isfinite(v).all() and torch.isfinite(a).all()
        # Only the non-anchor part participates in the output.
        vv=final(m,'',v[self.start:self.count],vc[1])
        av=final(m,'audio_',a,ac[1])
        sigma=float(torch.tensor(sig).bfloat16())
        out=vi.clone()
        out[self.start:self.count]-=vv*sigma
        return self.apply(out),ai-av*sigma
