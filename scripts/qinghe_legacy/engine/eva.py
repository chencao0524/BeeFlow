"""A 9:16 house adaptation of RoverEva's design vocabulary (MIT).
New local renderer for the original 24 fps BeeFlow plates. No upstream JS is executed."""
import sys,os,json,math
from pathlib import Path as P
from functools import lru_cache
import cv2
from PIL import Image,ImageDraw,ImageFilter,ImageFont,ImageOps
import numpy as np
from studio import *
from paths import RUNTIME, SOURCE, PORTRAIT_DIR, runtime_path, source_path

from bisect import bisect_right
from spectrum import *
FACE.update(impact=(SC+'Supplemental/Impact.ttf',0),mega=(SC+'Supplemental/Arial Black.ttf',0),cond=(SC+'Supplemental/DIN Condensed Bold.ttf',0),futura=(SC+'Supplemental/Futura.ttc',0),marker=(SC+'Supplemental/ChalkboardSE.ttc',1))
LX=Image.Resampling.LANCZOS
read=lambda p:json.loads(P(p).read_text())
def norm(x):return min(1,max(0,x))
def ease(x):
    t=norm(x)
    return 16*t**5 if t<.5 else 1-16*(1-t)**5
def expo(x):
    t=norm(x)
    return (1-2**(-8*t))/(1-2**-8)
def snap(x,over=1.76):
    t=norm(x)-1
    return 1+(1.+over)*t**3+over*t*t
def blit(im,p,x,y,ang=0,scale=1.,a=1.):
    if scale<=.01 or a<=.01:return
    if abs(scale-1)>.001:
        p=p.resize(tuple(max(1,round(d*scale))for d in p.size),LX)
    if ang:p=p.rotate(ang,resample=Image.Resampling.BICUBIC,expand=True)
    paint(im,p,x-p.width/2,y-p.height/2,a)
def labeld(im,x,y,s,n=54,c=INK,face='cn',width=869,edge=None,thick=0,anchor='c',alpha=1,rot=0,scale=1,fillbold=None):
    if alpha<.005 or scale<.01:return
    s=str(s);ff=font(face,n)
    if ff.getlength(s)>width:
        n=max(6,int(n*width/ff.getlength(s)));ff=font(face,n)
    bold=round(.022*n)if face=='cn'else 0
    if fillbold is not None:bold=fillbold
    # PingFang is already a heavy cut. Preserve interior spaces when a heading shrinks to fit.
    if face=='cn':bold=min(bold,max(0,round(.012*n)))
    p=poster(s,face,n,c,edge,thick,bold)
    if anchor=='l':x+=(p.width-40)/2*scale
    if anchor=='r':x-=(p.width-40)/2*scale
    blit(im,p,x,y,rot,scale,alpha)
@lru_cache(284)
def poster(s,face,n,c,edge,thick,bold):
    f=font(face,n);pad=20;l,t,r,b=f.getbbox(s)
    p=Image.new('RGBA',(r-l+2*pad,b-t+2*pad))
    d=ImageDraw.Draw(p)
    if edge:d.text((pad-l,pad-t),s,font=f,fill=c,stroke_width=thick+bold,stroke_fill=edge)
    d.text((pad-l,pad-t),s,font=f,fill=c,stroke_width=bold,stroke_fill=c)
    return p
def sticker(im,x,y,s,n=43,fg=INK,bg=LIME,face='cn',angle=0,width=None,h=None,outline=None,r=12,level=1,a=1,shadow=0):
    if level<.01 or a<.01:return
    w=round(width or font(face,n).getlength(s)+n*1.3);h=int(h or n*1.58)
    lay=Image.new('RGBA',(w+38,h+38))
    if shadow:card(lay,w/2+19+shadow,h/2+19+shadow,w,h,r,INK,1)
    card(lay,w/2+19,h/2+19,w,h,r,bg,1)
    if outline:ImageDraw.Draw(lay).rounded_rectangle((19,19,w+19,h+19),r,outline=outline,width=4)
    if s:labeld(lay,w/2+19,h/2+18,s,n,fg,face,w-28)
    blit(im,lay,x,y,angle,level,a)
def shine(im,x,y,r=40,c=WHITE,twist=0):
    pts=[(x+cos(t*pi/4+twist)*r*(.23 if t%2 else 1),y+sin(t*pi/4+twist)*r*(.23 if t%2 else 1))for t in range(8)]
    ImageDraw.Draw(im).polygon(pts,c)
def sun(im,x,y,r,c=GOLD,num=16,phase=0,k=.72,edge=INK,thick=5):
    pts=[(x+r*cos(phase+pi*i/num)*(k if i%2 else 1),y+r*sin(phase+pi*i/num)*(k if i%2 else 1))for i in range(num*2)]
    d=ImageDraw.Draw(im);d.polygon(pts,c)
    if edge:d.line(pts+pts[:1],edge,thick,joint='curve')
def heart(im,x,y,r,c=RED,tilt=0,edge=None):
    if r<1:return
    u=np.arange(128)*pi*2/128
    xx=np.sin(u)**3*r
    yy=-(13*np.cos(u)-5*np.cos(2*u)-2*np.cos(3*u)-np.cos(4*u)+2)*r/16
    pts=list(zip(x+np.cos(tilt)*xx-np.sin(tilt)*yy,y+np.sin(tilt)*xx+np.cos(tilt)*yy))
    d=ImageDraw.Draw(im)
    d.polygon(pts,c)
    if edge:d.line(pts+pts[:1],edge,max(2,round(r*.062)),joint='curve')
def starrow(im,x,y,start,end,f,width=620,c=RED,h=28):
    u=e(start,end,f)
    if u<=0:return
    stroke(im,[(x-width/2+width*g,y+h*(g-.5)**2*1.4+sin(g*5)*6-9*g)for g in np.linspace(0,u,34)],c,9)
@lru_cache(8)
def halftone(b,c,r=3,sep=30,w=1080,h=1920):
    out=Image.new('RGB',(w,h),b);d=ImageDraw.Draw(out)
    for j,y in enumerate(range(-30,h+30,sep)):
        for x in range(-30+(j%2)*sep//2,w+30,sep):d.ellipse((x-r,y-r,x+r,y+r),fill=c)
    return out
@lru_cache(10)
def paper(b,c,st=1):
    a=np.array(halftone(b,c,2,33))
    src=np.random.default_rng(7).standard_normal((H,W,1)).astype('f')
    return Image.fromarray(np.uint8(np.clip(a+src*st,0,255)))
@lru_cache(8)
def raysbase(c1,c2,x,y,n=17):
    gy,gx=np.mgrid[:960,:540].astype('f')
    q=np.arctan2(gy-y/2,gx-x/2)*(n/(2*pi))
    return q,np.array(rgb(c1),np.float32),np.array(rgb(c2),np.float32)
def rays(c1,c2,x,y,f,rate=.5,n=17,halft=True):
    q,a,b=raysbase(c1,c2,x,y,n)
    plane=(q+f*rate/24)
    color=((plane-np.floor(plane))>.52)
    out=Image.fromarray(cv2.resize(np.uint8(np.where(color[:,:,None],a,b)),(W,H),interpolation=cv2.INTER_LINEAR))
    if halft:
        pat=dots();paint(out,pat,0,0)
    return out
@lru_cache(1)
def dots():
    t=Image.new('RGBA',(W,H));d=ImageDraw.Draw(t)
    for y in range(0,H,17):
        for x in range((y//17%2)*8,W,17):
            r=1.1+norm(abs(y-900)/920)*2.3;d.ellipse((x-r,y-r,x+r,y+r),fill=(19,11,0,37))
    return t
@lru_cache(6)
def matte(w,h,r,stroke_width):
    p=20;q=Image.new('L',((w+2*p)*3,(h+2*p)*3));dr=ImageDraw.Draw(q)
    edge=stroke_width
    dr.rounded_rectangle(((p-edge)*3,(p-edge)*3,(p+w+edge)*3-1,(p+h+edge)*3-1),radius=(r+edge)*3,fill=255)
    m=q.resize((w+2*p,h+2*p),LX)
    ir=Image.new('L',(w*3,h*3));d=ImageDraw.Draw(ir);d.rounded_rectangle((0,0,w*3-1,h*3-1),radius=r*3,fill=255)
    return m,ir.resize((w,h),LX),m.filter(ImageFilter.GaussianBlur(8.8)).point(lambda v:int(v*.43))
@lru_cache(5)
def whole(label):
    folder=runtime_path('work','full',label)
    d=read(folder/'job.json')
    w,h=d['size'];n=d['n']
    path=folder/'movie.rgb'
    assert path.stat().st_size==w*h*3*n
    return np.memmap(path,dtype='u1',mode='r',shape=(n,h,w,3)),d
@lru_cache(5)
def layout_only(k):
    assert os.getenv('SKETCH')
    path=PORTRAIT_DIR / ('cast%d.png'%k)
    return np.asarray(Image.open(path).convert('RGB'))
def inside(job,f):
    if os.getenv('SKETCH') and not runtime_path('work','full',job['label'],'movie.rgb').exists():return layout_only(job['k'])
    src,config=whole(job['label'])
    assert config['inF']==job['inF'] and config['outF']==job['outF'] and config['k']==job['k']
    j=f-job['inF']+config['first']+job.get('shiftFrames',0)
    assert 0<=j<len(src)
    return src[j]
def pose_at(keys,i):
    curr=np.asarray(keys[0][2:],float)
    for a,n,*p in keys[1:]:
        if i<a:break
        curr=curr*(1-ease((i-a)/n))+np.asarray(p)*ease((i-a)/n)
    return curr
def window(im,job,f,pos,c=INK,variant='native'):
    x,y,w,h,r=[round(m)for m in pos[:5]]
    r=min(w//2,h//2,r);assert x-w/2>=0 and x+w/2<W and y+h/2<H and y-h/2>=0
    src=inside(job,f)
    vh,vw=src.shape[:2]
    # The crop is constant in the full camera frame. Only the UI frame animates.
    width=min(vw,round(vh*w/h));height=min(vh,round(vw*h/w))
    dx=(vw-width)//2;dy=round((vh-height)*.275)
    crop=src[dy:dy+height,dx:dx+width]
    face=Image.fromarray(cv2.resize(crop,(w,h),interpolation=cv2.INTER_AREA))
    edge=6
    mo,mi,sh=matte(w,h,r,edge)
    L=x-w//2;T=y-h//2
    im.paste((4,4,14),(L-15,T-9,L+w+25,T+h+31),sh)
    im.paste(rgb(c),(L-20,T-20,L+w+20,T+h+20),mo)
    im.paste(face,(L,T),mi)
    return x,y,w,h
def subtitling(cue,f,en,keyword):
    s=cue['text'];w=911
    n=min(55,int(w/len(s)))
    return burn(s,en,keyword,n)
@lru_cache(55)
def burn(s,en,keyword,n):
    p=Image.new("RGBA",(1080,175))
    d=ImageDraw.Draw(p)
    def row(s,font_,y,accent,co,edge,extra=0,shift=2):
        a=font_.getlength(s);x=520.-a*.5
        lt,top,rt,base=font_.getbbox("墨" if y<91 else "Please")
        y-=.5*(top+base)
        d.text((x+2,y+shift),s,font=font_,fill=INK,stroke_width=edge+1,stroke_fill=INK)
        d.text((x,y),s,font=font_,fill=co,stroke_width=edge,stroke_fill=INK)
        if extra:d.text((x,y),s,font=font_,fill=co,stroke_width=extra,stroke_fill=co)
        if accent and accent in s:
            xx=x+font_.getlength(s[:s.index(accent)])
            d.text((xx,y),accent,font=font_,fill=LIME,stroke_width=extra,stroke_fill=LIME)
    row(s,font('cn',n),53,keyword,WHITE,5,1,4)
    h=33
    if font("avr",h).getlength(en)>866:h=round(866/font("avr",h).getlength(en)*h)
    row(en,font("avr",h),118,None,'#f0efea',3,0,3)
    return p
@lru_cache(2)
def logo(col):
    return brand(tone=col).crop((0,0,W,185))
class Reel:
    def __init__(self,k):
        assert K==k
        self.k=k;self.story=STORY[k-1]
        self.t=read(runtime_path('work','live','timeline%d.json'%k));self.n=self.t['n'];self.cues=self.t['cues']
        self.fr=[c['f'] for c in self.cues];self.g=self.t['groups']
        self.jobs=[j for j in read(source_path('plan.json')) if j['k']==k]
        shift_file=source_path('shifts.json'); shifts=read(shift_file) if shift_file.exists() else {}
        for j in self.jobs:j['shiftFrames']=shifts.get(j['label'],0)
        self.mark=[j['inF']for j in self.jobs]
        self.caption=read(source_path('en%d.json'%k))
        assert len(self.caption)==len(self.cues)
    def present(self,im,f,color,wp=None):
        if self.jobs:
            i=bisect_right(self.mark,f)-1
            if i>=0 and f<self.jobs[i]['outF']:window(im,self.jobs[i],f,pose_at(wp or self.windows,f),color)
    def finish(self,im,f,theme='月白'):
        i=bisect_right(self.fr,f)-1
        if 0<=i<len(self.cues):
            c=self.cues[i]
            if f<c['out']:
                en,word=self.caption[i]
                lay=subtitling(c,f,en,word);a=1 if f<c['out']-1 else .86
                paint(im,lay,0,1436,a)
        paint(im,logo(theme),0,0)
        return im
