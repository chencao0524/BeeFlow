"""Deterministic 1080 x 1920 compositor. Coordinates throughout are master pixels."""
from PIL import Image,ImageDraw,ImageFont,ImageFilter
import numpy as np,cv2,os,glob,json,sys,random,math
from math import sin,cos,pi,exp,radians as rad,sqrt
from pathlib import Path
from functools import lru_cache
from paths import ROOT, RUNTIME, load_story, runtime_path

cv2.setNumThreads(1)
SC='/System/Library/Fonts/'
PING=glob.glob('/System/Library/AssetsV2/com_apple_MobileAsset_Font*/*/AssetData/PingFang.ttc')[0]
FACE={'song':(SC+'Supplemental/Songti.ttc',0),'sans':(PING,3),'cn':(PING,11),'med':(PING,7),'din':(SC+'Supplemental/DIN Alternate Bold.ttf',0),'book':(SC+'Supplemental/Baskerville.ttc',4),'it':(SC+'Supplemental/Baskerville.ttc',2),'av':(SC+'Avenir Next.ttc',2),'avr':(SC+'Avenir Next.ttc',5),'ab':(SC+'Avenir Next.ttc',0)}
INK='#081624';WHITE='#fff9eb';SOFT='#cfe1e1';AMBER='#ffd479';ICE='#66f4e3';ORANGE='#ff965c';BLUE='#78caff'
COLORS={2:ICE,3:'#85efff',4:'#ffae56',5:'#74f4de',1:'#ffdb95'}
LABELS=['','生活数学','地球科学','城市交通','运动物理','数码原理']
W,H=1080,1920
def sat(x):return min(1,max(0,x))
def e(a,b,t):
    v=sat((t-a)/(b-a));return v*v*(3-2*v)
def interval(t,a,b,k=.23):return e(a,a+k,t)*e(b,b-k,t)
def interp(t,points):
    if t<points[0][0]:return points[0][1]
    for (a,x),(b,y) in zip(points,points[1:]):
        if t<=b:return x+(y-x)*e(a,b,t)
    return points[-1][1]
def lerp(a,b,z):return a+(b-a)*z
def rgba(c,a):
    return (*rgb(c)[:3],round(255*sat(a)))
def rgb(c):
    if isinstance(c,str):return tuple(bytes.fromhex(c.lstrip('#')))
    return c
def mix(a,b,t):return tuple(round(lerp(x,y,t)) for x,y in zip(rgb(a),rgb(b)))
@lru_cache(128)
def font(face,px):
    path,idx=FACE[face];return ImageFont.truetype(path,int(px),index=idx)
@lru_cache(142)
def glyph(word,n,c,face,sw,shadow):
    f=font(face,n)
    l,t,r,b=f.getbbox(word,stroke_width=sw)
    img=Image.new('RGBA',(r-l+48,b-t+48))
    d=ImageDraw.Draw(img);d.text((24-l,24-t),word,font=f,fill=c,stroke_width=sw,stroke_fill=c)
    if shadow:
        a=Image.new('RGBA',img.size)
        mask=img.getchannel('A').filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(5.5))
        a.paste((1,7,17,231),(0,5),mask);a.alpha_composite(img);img=a
    return img
def paint(im,img,x,y,alpha=1):
    if alpha<=0:return
    x=round(x);y=round(y)
    if x>=im.width or y>=im.height or x+img.width<=0 or y+img.height<=0:return
    if img.mode=='RGBA':
        q=img.getchannel('A')
        if alpha<.999:q=q.point(lambda v:round(v*alpha))
        im.paste(img,(x,y),q)
    else:im.paste(img,(x,y))
def txt(im,x,y,s,n=48,col=WHITE,face='cn',align='c',a=1,sw=0,shadow=True,lim=None):
    if a<.01:return
    s=str(s)
    if lim:
        d=font(face,n).getlength(s)
        if d>lim:n=int(lim/d*n)
    lay=glyph(s,round(n),col,face,sw,shadow)
    paint(im,lay,x-({'l':24,'r':lay.width-24,'c':lay.width/2}[align]),y-lay.height/2,a)
def rich(im,x,y,words,n=72,face='cn',sw=1,a=1,lim=940,align='c'):
    if a<.01:return
    def measure(n):return [font(face,n).getlength(s) for s,c in words]
    n=int(n);ws=measure(n)
    if sum(ws)>lim:n=int(n*lim/sum(ws));ws=measure(n)
    offset=x-sum(ws)/2 if align=='c' else x
    # Baseline is shared, including Arabic numerals and punctuation.
    for (w,c),dx in zip(words,ws):
        if not w:continue
        lay=glyph(w,n,c,face,sw,True)
        l,t,r,b=font(face,n).getbbox(w,stroke_width=sw)
        _,base,_,bot=font(face,n).getbbox('理',stroke_width=sw)
        paint(im,lay,offset+l-24,y-(base+bot)/2+t-24,a)
        offset+=dx
@lru_cache(8)
def img(stem):
    p=runtime_path('cache','m1',stem+'.png')
    return Image.open(p).convert('RGBA')
def place(im,asset,x,y,width,a=1,quality=False):
    if a<=.001 or width<=0:return
    if isinstance(asset,str):asset=img(asset)
    width=round(width);height=round(width*asset.height/asset.width)
    ox=round(x-width/2);oy=round(y-height/2)
    left=max(0,-ox);right=min(width,W-ox);up=max(0,-oy);bot=min(height,im.height-oy)
    if right<=left or bot<=up:return
    if width==asset.width:
        out=asset.crop((left,up,right,bot))
    else:
        box=(left*asset.width/width,up*asset.height/height,min(asset.width,right*asset.width/width),min(asset.height,bot*asset.height/height))
        out=asset.resize((right-left,bot-up),Image.Resampling.LANCZOS if quality else Image.Resampling.BILINEAR,box=box)
    paint(im,out,ox+left,oy+up,a)
@lru_cache(9)
def lightmap(r,ry,c):
    X,Y=np.meshgrid(np.linspace(-1,1,2*r+1,dtype='f'),np.linspace(-1,1,2*ry+1,dtype='f'))
    return np.uint8(np.round(np.exp(-4.6*(X*X+Y*Y))[:,:,None]*np.array(rgb(c),'f')))
def glow(im,x,y,size,c,op=.6,ry=None):
    if op<=.002:return
    r=max(1,int(size));ry=max(1,int(ry or r));x=round(x);y=round(y)
    l=max(0,x-r);u=max(0,y-ry);h=min(im.height,y+ry+1);w=min(im.width,x+r+1)
    if w<=l or h<=u:return
    p=np.asarray(im.crop((l,u,w,h)))
    m=lightmap(r,ry,c)[u-y+ry:h-y+ry,l-x+r:w-x+r]
    im.paste(Image.fromarray(cv2.addWeighted(p,1,m,op,0)),(l,u))
def line(im,x1,y1,x2,y2,c=WHITE,w=3,a=1):
    if a<.01:return
    ImageDraw.Draw(im,'RGBA').line((x1,y1,x2,y2),fill=rgba(c,a),width=round(w))
def circ(im,x,y,r,c=WHITE,w=0,a=1):
    if a<.01 or r<=0:return
    ImageDraw.Draw(im,'RGBA').ellipse((x-r,y-r,x+r,y+r),fill=rgba(c,a) if not w else None,outline=rgba(c,a) if w else None,width=round(w))
def card(im,x,y,w,h,r,c=INK,a=.8,outline=None):
    ImageDraw.Draw(im,'RGBA').rounded_rectangle((x-w/2,y-h/2,x+w/2,y+h/2),radius=r,fill=rgba(c,a),outline=outline)
def stroke(im,pts,c,w,alpha=1,gl=0):
    if alpha<=.005 or len(pts)<2:return
    v=np.array(pts);r=int(w*2+gl*3+4)
    l,u=np.maximum(0,np.floor(v.min(axis=0)).astype(int)-r);ri,bt=np.minimum(im.size,np.ceil(v.max(axis=0)).astype(int)+r)
    if ri<=l or bt<=u:return
    m=np.zeros((bt-u,ri-l),'uint8')
    cv2.polylines(m,[np.int32(np.round((v-[l,u])*8))],False,255,int(w),cv2.LINE_AA,shift=3)
    if gl:
        if gl>4:
            s=cv2.resize(m,(max(1,m.shape[1]//4),max(1,m.shape[0]//4)),interpolation=cv2.INTER_AREA)
            blur=cv2.resize(cv2.GaussianBlur(s,(0,0),gl/4),(m.shape[1],m.shape[0]))
        else:blur=cv2.GaussianBlur(m,(0,0),gl)
        m=cv2.addWeighted(m,1,blur,1.3,0)
    if alpha<.999:m=cv2.convertScaleAbs(m,alpha=sat(alpha))
    im.paste(rgb(c),(l,u,ri,bt),Image.fromarray(m))
def leader(im,x,y,x2,y2,c,a=1):
    line(im,x,y,x2,y2,c,2,a);circ(im,x,y,6,c,0,a)
def metric(im,x,y,amt,unit,col=AMBER,n=146,a=1,align='c'):
    if a<.01:return
    sz=round(n*.34);fw=font('din',n).getlength(str(amt));uw=font('cn',sz).getlength(unit);total=fw+uw+16
    left=x-total/2 if align=='c' else x
    txt(im,left+fw/2,y,amt,n,col,'din',a=a,sw=1)
    txt(im,left+fw+16,y+.185*n,unit,sz,WHITE,'cn','l',a=a)
BR=ROOT/'workspace/assets/brand/qinghe-radio/v2/定位层'
STORY=load_story()
A=['','#ffdb8c','#ffd59a','#ffbb62','#81ecf5','#ffcf76']
ROSES=['','#ff8e79','#7fd5ff','#72e0ff','#ffce8e','#82f7df']
def save(p,data):Path(p).write_text(json.dumps(data,ensure_ascii=False,indent=1))
@lru_cache(5)
def brand(role='视频',AR='9x16',tone='月白'):
    return Image.open(BR/f'蜂羽映境与青禾-{role}-{AR}-{tone}.png').convert('RGBA')
@lru_cache(5)
def timing(k):return json.loads((runtime_path('work','live' if os.getenv('FULL') else '',f'timeline{k}.json')).read_text())
def arrow(im,x1,y1,x2,y2,c,w=4,a=1,L=20):
    th=math.atan2(y2-y1,x2-x1)
    stroke(im,[(x1,y1),(x2,y2)],c,w,a)
    stroke(im,[(x2-L*cos(th+.62),y2-L*sin(th+.62)),(x2,y2),(x2-L*cos(th-.62),y2-L*sin(th-.62))],c,w,a)
def slug(im,x,y,s,c=WHITE,a=1,n=37,back=INK):
    if a<.01:return
    tw=font('cn',n).getlength(s)
    card(im,x,y,tw+52,n+33,16,back,.84*a)
    txt(im,x,y,s,n,c,a=a,shadow=False,sw=1)
def call(im,x,y,X,Y,s,c=AMBER,alpha=1,n=39):
    if alpha<.01:return
    circ(im,x,y,7,c,0,alpha);circ(im,x,y,17,c,2,alpha*.7)
    stroke(im,[(x,y),(X*.74+x*.26,Y),(X,Y)],c,3,alpha*.89)
    slug(im,X,Y,s,c,alpha,n)
def hdr(im,k,t,steps):
    for j,(at,row1,row2) in enumerate(steps):
        next=steps[j+1][0] if j+1<len(steps) else 100
        if not at<=t<next:continue
        op=e(at,at+.23,t) if at>0 else 1
        op*=1-e(next-.16,next,t)
        shift=12*(1-op)
        if row1:txt(im,531,306+shift,row1,67 if j==0 else 56,WHITE,a=op,sw=1,lim=928)
        if row2:txt(im,530,432+shift if row1 else 362+shift,row2,103 if j==0 else 93,A[k],a=op,sw=2,lim=928)
        break
def voicecaption(im,k,t,hideBefore=0):
    if t+1e-7<hideBefore:return
    seq=timing(k)['cues'];q=next((q for q in seq if q['at']<=t+1e-6 and t<q['end']-1e-6),seq[-1])
    s=q['text']
    n=min(59,int(890*58/font('cn',58).getlength(s)))
    tw=font('cn',n).getlength(s)
    txt(im,519,1482,s,n,'#fffdf6',sw=1)
def finish(im,k,t,steps,h=0):
    hdr(im,k,t,steps);voicecaption(im,k,t,h)
    paint(im,brand(),0,0)
    return im
def showpill(im,x,y,s,c,sz=31):
    txt(im,x,y,s,sz,c,face='med',shadow=True)
@lru_cache(12)
def asset(seq,j=0,ed='m1'):
    if seq=='petals' and 52<=j<=100 and os.getenv('FULL'):ed='m2'
    return Image.open(runtime_path('cache',ed,seq,'%04d.png'%j)).convert('RGBA')
def prop(im,seq,j,x,y,w,a=1,ed='m1',quality=True):
    if a<.002:return
    place(im,asset(seq,int(round(j)),ed),x,y,w,a,quality)
def fl(x):return x-math.floor(x)
def blend(a,b,u):return Image.blend(a,b,u)
def vignette(dimX,dimY):
    y,x=np.mgrid[:dimY,:dimX]
    return np.minimum(1,np.hypot(x/dimX-.5,y/dimY-.48)*1.3)

def cues_for(k):return [v['at'] for v in timing(k)['cues']]+[timing(k)['duration']]
def mapshot(t,cues,points):
    return float(np.interp(t,[cues[int(i)] for i,x in points],[x for i,x in points]))
def message(im,k,t,steps):
    p=cues_for(k)
    return finish(im,k,t,[(p[ix],s,u)for ix,s,u in steps])
