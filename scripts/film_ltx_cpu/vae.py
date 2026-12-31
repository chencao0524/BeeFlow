"""Time-major LTX VAE, with temporal padding shared by subsequent tiles."""
import os
import torch
import torch.nn.functional as F
from .ops import L, Weights, disp, log, rms

def unfold(x,first,end,causal=False,reflect=False,act=False):
    # Input frames to compute output slice [first,end). Replicated temporal padding.
    lo=first-(2 if causal else 1)
    hi=end+(0 if causal else 1)
    z=x[max(lo,0):min(hi,len(x))]
    if act:z=F.silu(rms(z,eps=1.e-8),inplace=True)
    if lo<0:z=torch.cat([z[:1].expand(-lo,-1,-1,-1),z])
    if hi>len(x):z=torch.cat([z,z[-1:].expand(hi-len(x),-1,-1,-1)])
    if reflect:z=F.pad(z.movedim(-1,1),(1,1,1,1),'reflect').movedim(1,-1).contiguous()
    else:z=F.pad(z,(0,0,1,1,1,1))
    st=z.stride()
    f,h,w,c=x.shape
    return torch.as_strided(z,(end-first,h,w,3,3,3,c),st[:3]+st).contiguous().view(-1,c*27)
def conv(x,k,b,act=False,causal=False,reflect=False,skip=None,max_mb=160):
    t,h,w,c=x.shape
    o=k.shape[0]
    assert k.shape==(o,3,3,3,c)
    k=k.reshape(o,-1)
    low=skip is not None and os.environ.get("VAE_REUSE_RESIDUAL")=="1"
    if low:
        assert skip.shape==(t,h,w,o) and skip.data_ptr()!=x.data_ptr()
        r=skip
    else:r=torch.empty(t,h,w,o)
    step=max(1,min(t,int(max_mb*2**20/(h*w*c*27*4))))
    for i in range(0,t,step):
        j=min(t,i+step)
        u=unfold(x,i,j,causal=causal,reflect=reflect,act=act)
        target=torch.empty_like(r[i:j],memory_format=torch.contiguous_format) if low else r[i:j]
        assert L.mm(u.data_ptr(),k.data_ptr(),target.data_ptr(),(j-i)*h*w,o,c*27,-1,0,0)==0
        del u
        target+=b
        if low:r[i:j].add_(target)
        elif skip is not None:target+=skip[i:j]
    return r

def expand(x,sz,tm):
    t,h,w,n=x.shape
    c=n//(sz*sz*tm)
    x=x.view(t,h,w,c,tm,sz,sz).permute(0,4,1,5,2,6,3).reshape(t*tm,h*sz,w*sz,c)
    return x[1:] if tm>1 else x
def unpatch(x):
    t,h,w,_=x.shape
    return x.view(t,h,w,3,4,4).permute(0,1,5,2,4,3).reshape(t,h*4,w*4,3)
def decode(x,verbose=True):
    m=Weights('vae_decoder')
    def cv(z,p,act=False,skip=None):
        return conv(z,m.w(p+'.conv.weight'),m.w(p+'.conv.bias'),act=act,skip=skip)
    def describe(i,h):
        if verbose:log('layer',i,tuple(h.shape),disp(h[0]))
    x=x*m.w('per_channel_statistics.std')+m.w('per_channel_statistics.mean')
    x=cv(x,'conv_in')
    describe('in',x)
    up=[(2,2),(2,2),(1,2),(2,1)]
    for i in range(9):
        p=f'up_blocks.{i}.'
        if i%2:
            x=expand(cv(x,p+'conv'),*up[i//2])
        else:
            for j in range([2,2,4,6,4][i//2]):
                b=p+f'res_blocks.{j}.'
                y=cv(x,b+'conv1',True)
                x=cv(y,b+'conv2',True,x)
                del y
        describe(i,x)
    x=unpatch(cv(x,'conv_out',True))
    assert not m.unused(),m.unused()[:5]
    describe('out',x)
    return x
def pixels(x):
    return ((x+1.)*127.5).clamp_(0,255).round_().byte().numpy()

def patch(x):
    t,h,w,c=x.shape
    return x.view(t,h//4,4,w//4,4,c).permute(0,1,3,5,4,2).reshape(t,h//4,w//4,c*16)
def compact(x,stride):
    f,h,w,c=x.shape
    t,a,b=stride
    return x.view(f//t,t,h//a,a,w//b,b,c).permute(0,2,4,6,1,3,5).reshape(f//t,h//a,w//b,c*t*a*b)
def encode_guide(px):
    m=Weights('vae_encoder')
    def cv(z,p,act=False,skip=None):
        return conv(z,m.w(p+'.conv.weight'),m.w(p+'.conv.bias'),act=act,skip=skip,causal=True)
    x=patch(px)
    assert torch.equal(unpatch(x),px)
    x=cv(x,'conv_in')
    for i in range(9):
        r=f'down_blocks.{i}.'
        if i%2:
            scale=[(1,2,2),(2,1,1),(2,2,2),(2,2,2)][i//2]
            if scale[0]>1:x=torch.cat([x[:1],x],0)
            y=compact(cv(x,r+'conv'),scale)
            x=compact(x,scale).reshape(*y.shape,-1).mean(-1)+y
        else:
            for j in range([4,6,4,2,2][i//2]):
                b=r+f'res_blocks.{j}.'
                y=cv(x,b+'conv1',True)
                x=cv(y,b+'conv2',True,x)
                del y
    x=cv(x,'conv_out',True)[...,:128]
    v=(x-m.w('per_channel_statistics._mean_of_means'))/m.w('per_channel_statistics._std_of_means')
    assert not m.unused(),m.unused()[:5]
    log('guide',v.shape,disp(v))
    return v
