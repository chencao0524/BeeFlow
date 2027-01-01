"""Native infographic shot renderer. Talk segments are generated separately, never a face patch."""
import sys,os,json,math,subprocess,random,time
os.environ['FULL']='1'
from studio import *
from bisect import bisect_right
from pathlib import Path as P
from paths import RUNTIME, runtime_path, source_path
from PIL import ImageOps,ImageChops
from collections import OrderedDict
pal=['','#ff9bbb','#ffbb49','#ffb8db','#ffdd42','#91f3d6']
sec=['','#b68fff','#80cfea','#a893fe','#a4eaff','#ffbd83']
stageColors=[None,('#321827','#872b5d','#402244','#b24b71'),('#091725','#243e52','#0e2237','#81481c'),('#210828','#632668','#291338','#af2757'),('#08104a','#063abc','#131944','#3571ea'),('#061f23','#0c504d','#082825','#694531')]
def read(path):return json.loads(P(path).read_text())
def write(path,d):P(path).write_text(json.dumps(d,ensure_ascii=False,indent=1))
def jsn(path,default=None):return read(path)if P(path).exists()else default
def plan():return read(source_path('plan.json'))
def clamp(v,a,b):return min(b,max(a,v))
def smooth(t):return e(0,1,t)
def pop(t):
    return 1-math.exp(-max(t,0)*9.2)*math.cos(12*max(t,0))
def p(a,b,x):return e(a,b,x)
def lerpmap(i,points):
    return float(np.interp(i,[a for a,b in points],[b for a,b in points]))
def center_text(im,x,y,s,n,col=WHITE,face='cn',width=870,a=1,sw=1):
    txt(im,x,y,s,n,col,face,'c',a,sw,True,width)
def intline(im,x1,y1,x2,y2,c,w=3,a=1):
    stroke(im,[(x1,y1),(x2,y2)],c,w,a)
def tag(im,x,y,text,c,n=38,align='c',alpha=1,mid=625):
    # A short editorial rubric set on a fine rule.
    tw=font('cn',n).getlength(text)
    x0=(x-tw/2 if align=='c' else x)
    if align=='c':
        span=max(22,(mid-tw)*.411)
        for i in [-1,1]:
            l=x+i*(tw/2+23)
            intline(im,l,y,l+i*span,y,c,2,.63*alpha)
            circ(im,l+i*span,y,3.4,c,0,.79*alpha)
    else:
        card(im,x0+4,y,8,n,4,c,alpha);x0+=24
    txt(im,x0,y,text,n,c,'cn','l',a=alpha,sw=0,lim=782)
def label(im,x,y,s,n=37,c=SOFT,alpha=1,lim=850,face="med"):
    txt(im,x,y,s,n,c,face,'c',alpha,0,True,lim)
def reg(im,s,y=1362,n=33):
    label(im,511,y,s,n,'#c2d5df',.89,853)
def heading(im,topic,main,c,em='',dy=0):
    tag(im,516,300+dy,topic,c,37,mid=740)
    if em and em in main:
        l,r=main.split(em,1)
        rich(im,515,424+dy,[(l,WHITE),(em,c),(r,WHITE)],81,'cn',2,1,896)
    else:center_text(im,518,424+dy,main,81,WHITE,width=898,sw=2)
def tile(im,x,y,w,h,word,c,depth=15,n=66,a=1,face='cn',dark='#0a2030'):
    if a<.01:return
    g=tile_base(round(w),round(h),c,round(depth))
    paint(im,g,x-g.width/2,y-round(h)/2-7,a)
    if word:txt(im,x,y-2,word,n,dark,face,a=a,sw=1,shadow=False,lim=max(w-27,34))
@lru_cache(82)
def tile_base(w,h,c,depth=16):
    r=round(min(26,w*.19,h*.188))
    z=Image.new('RGBA',((w+14)*2,(h+22+depth)*2));d=ImageDraw.Draw(z)
    for j in range(depth*2,-1,-1):
        if j not in (depth*2,0) and j%2:continue
        fill=mix('#001420',c,.395+(.24*(1-j/max(depth*2,1))))
        d.rounded_rectangle((14,j+14,14+w*2,j+14+h*2),radius=r*2,fill=fill)
    a=Image.new('L',(w*2,h*2))
    ImageDraw.Draw(a).rounded_rectangle((0,0,2*w-1,h*2-1),radius=r*2,fill=255)
    m=np.linspace(0,1,h*2)[:,None]
    ramp=np.uint8(np.clip(mix(c,'#ffffff',.26)*(1-m)+np.asarray(rgb(c))*m,0,255))
    ink=Image.fromarray(ramp[:,None,:]).resize(a.size,Image.Resampling.BILINEAR)
    z.paste(ink,(14,14),a)
    d.rounded_rectangle((16,16,w*2+12,h*2+10),radius=r*2,outline=(*mix(c,'#ffffff',.59),255),width=3)
    return z.resize((w+14,h+22+depth),Image.Resampling.LANCZOS)
@lru_cache(4)
def fixed(k):
    # Subtle photo-studio gradient, pool of light, lens specks, horizon and depth ticks.
    a,b,c,d=stageColors[k]
    z=3
    Y,X=np.mgrid[:H//z,:W//z].astype('f');Y*=z;X*=z
    def spread(x,y,w,h):
        return np.exp(-((X-x)/w)**2-((Y-y)/h)**2)
    arr=np.broadcast_to(np.float32(rgb(a)),(len(Y),len(X[0]),3)).copy()
    for cc,m in [(b,spread(272,746,715,650)*.886),(d,spread(1040,565,370,545)*.61),(c,spread(574,1790,960,760)*.94)]:
        arr+=m[...,None]*(np.float32(rgb(cc))-arr)
    arr+=np.array([6,12,14])*spread(590,1120,577,311)[...,None]
    arr+=np.array([9,17,18])*spread(390,1258,812,4)[...,None]*.37
    arr*=1-np.clip(((X-540)/725)**2+((Y-941)/1240)**2,0,1)[...,None]*.33
    base=cv2.resize(arr,(W,H),interpolation=cv2.INTER_LINEAR)
    rng=np.random.default_rng(78855+k)
    base+=rng.normal(0,1.04,(H,W,1)).astype('f')
    im=Image.fromarray(np.uint8(np.clip(base,0,255)))
    xyc=['',pal[k],sec[k]]
    # Discrete dim highlights outside the type area.
    for i in range(49):
        x0=int(rng.uniform(-12,126)) if i%2 else int(rng.uniform(894,1112))
        y0=int(rng.uniform(303,1280));h=int(rng.uniform(4,43))
        circ(im,x0,y0,h,xyc[1+i%2],0,.012+rng.random()*.06)
    if k in (1,2,4):
        for j in range(22):
            x0=-1230+j*169
            line(im,532+(x0-532)*.15,1258,x0,1660,sec[k],1,.061)
        for j in range(8):
            y0=1258+(.54*j+1)**3*3
            line(im,0,y0,1080,y0,sec[k],1,.054*sat((1545-y0)/130))
    return im
def backdrop(k,t):
    im=fixed(k).copy()
    glow(im,round(610+201*sin(t*.412)),871,447,sec[k],.049,387)
    for j in range(26):
        x=21+((j*379.258+sin(t*.217+j)*46) % 1054);y=(703*j-t*(5+j%8)*1.376)%1140+212
        r=1.6+(j%7)*.333;v=.095+.116*sin(t*.715+j)
        if v>0:circ(im,x,y,r,pal[k]if j%2 else WHITE,0,v)
    return im
@lru_cache(28)
def original(seq,j):
    p=runtime_path('cache','r1',seq,'%04d.png'%j)
    if not p.exists() and os.getenv('SKETCH'):
        for r in ['test3','test2','test4','test1']:
            files=sorted((runtime_path('cache')/r/seq).glob('*.png'))
            if files:p=min(files,key=lambda a:abs(int(a.stem)-j));break
    q=Image.open(p).convert('RGBA')
    return q,jsn(p.with_suffix('.json'),{})
@lru_cache(8)
def shadowmask(w,h):
    y,x=np.mgrid[-1:1:complex(h),-1:1:complex(w)]
    t=(x*x+y*y)
    return Image.fromarray(np.uint8(184*np.maximum(0,1-t)**2.55))
def undercast(im,x,y,w,h,a):
    mask=shadowmask(round(w*2),round(h*2))
    if a<.97:mask=mask.point(lambda v:int(a*v))
    im.paste((0,10,18),(round(x-w),round(y-h),round(x-w)+mask.width,round(y-h)+mask.height),mask)
def product(im,seq,j,x,y,width,a=1,shadow=0,quality=True):
    # Every pose is an actual Cycles frame. No deformation of a generated still.
    if a<.005:return {},{}
    idx=round(j)
    img,data=original(seq,idx)
    height=width*img.height/img.width
    if shadow:
        glow(im,x,shadow,width*.486,'#72adcd',.107,81)
        undercast(im,x,shadow,width*.472,54,a)
    place(im,img,x,y,width,a,quality)
    points={k:(x+(v[0]-.5)*width,y+(v[1]-.5)*height)for k,v in data.get('anchors',{}).items()}
    return points,data.get('extras',{})
class Stage:
    def __init__(self,k):
        self.k=k;self.d=read(runtime_path('work','live','timeline%d.json'%k));self.groups=self.d['groups'];self.fr=[g[0] for g in self.groups]
        self.words=self.d['cues'];self.fo=[q['f']for q in self.words]
        self.jobs=[j for j in plan()if j['k']==k]
        self.n=self.d['n'];self.a=pal[k];self.b=sec[k];self.story=STORY[k-1]
    def m(self,i,j=0):return self.groups[i][j]
    def pos(self,f):
        self.f=f;self.t=f/24;self.j=bisect_right(self.fr,f)-1;self.at=f-self.fr[self.j];self.dt=self.at/24
        self.cue=self.words[bisect_right(self.fo,f)-1]
        self.job=next((j for j in self.jobs if j['inF']<=f<j['outF']),None)
        self.first=self.job is not None and self.job['inF']==0
        self.idx=0 if self.job is None else int(self.job['label'].split('-')[-1])
