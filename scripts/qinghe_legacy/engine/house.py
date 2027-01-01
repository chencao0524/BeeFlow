"""BeeFlow original objects & motion, shared set for nine stories for a general audience."""
from eva import *
from live import product,undercast
from functools import cached_property
from paths import runtime_path
def setline(theme='night'):return '炭灰' if theme=='day' else '月白'
DUO=ELECTRIC
ALT=GRAPE
def lined(f,night=False):
    c,a=(NAVY,DRAW) if night else (DAY,LINE)
    im=halftone(c,a,2,31).copy();d=ImageDraw.Draw(im)
    for j in range(-3,15):
        x=j*101+f*1.15%101
        d.line((x,0,x,H),a,1)
    for j in range(-1,23):
        y=j*101+f*.45%101;d.line((0,y,W,y),a,1)
    return im
def pavement(f,deep=True):
    col,dr=(NAVY,GRID)if deep else(DAY,LINE)
    return halftone(col,dr,4,29).copy()
def spokes(f,x=534,y=1027,deep=False):return rays(DUO if not deep else NAVY, ALT if not deep else DUO,x,y,f,.21,14,False)
def panel(im,x,y,w,h,b=PAPER,r=31,shadow=12,edge=INK,strokeW=5):
    d=ImageDraw.Draw(im)
    box=(x-w*.5,y-h*.5,x+w*.5,y+h*.5)
    if shadow:d.rounded_rectangle(tuple(v+shadow for v in box),r,fill=INK)
    d.rounded_rectangle(box,r,fill=b,outline=edge,width=strokeW)
def caption(im,x,y,s,n=48,c=INK,width=602,rot=0,a=1,face='cn'):
    labeld(im,x,y,s,n,c,face,width,alpha=a,rot=rot)
def burst(im,x,y,s,n=100,fg=WHITE,bg=RED,rot=-8,r=124,phase=0):
    sun(im,x+7,y+10,r,INK,15,phase,.85)
    sun(im,x,y,r,bg,15,phase,.85)
    labeld(im,x,y,s,n,fg,'cn',r*1.5,rot=rot)
def lead(im,first,second,f,day=False,z=1):
    c=INK if day else WHITE
    labeld(im,522,323+3*sin(f/14),first,128,c,'cn',899,rot=1.5,fillbold=4)
    sticker(im,523,537,second,113,DAY if day else INK,INK if day else LIME,'cn',-1.62,903,174,r=18,shadow=9 if not day else 0)
def motto(im,x,y,s,n=40,w=None,fg=INK,bg=DAY,rot=-2):
    sticker(im,x,y,s,n,fg,bg,'cn',rot,w,None,r=16,outline=INK,shadow=6)
def toplabel(im,tag,title,f,dark=True,highlight=None):
    sticker(im,516,271+5*sin(f/14),tag,45,INK,DAY if dark else WHITE,'cn',-3,r=13,shadow=6,outline=INK)
    labeld(im,520,422,title,106,WHITE if dark else INK,'cn',897,fillbold=3)
    if highlight:starrow(im,520,493,0,14,f,highlight,RED)
def sidetitle(im,first,second,third='',day=False):
    color=INK if day else WHITE
    y=278 if third else 349
    labeld(im,323,y,first,124,color,'cn',517,fillbold=4)
    sticker(im,326,y+155,second,94,DAY if day else INK,INK if day else LIME,'cn',2,529,130,r=19,shadow=7 if not day else 0)
    if third:labeld(im,328,583,third,113,INK if day else WHITE,'cn',518,fillbold=4,rot=-3)
def explanation(im,words,f,day=False):
    c=INK if day else WHITE
    for j,(t,s) in enumerate(words):
        if f>=t:motto(im,518,1035+117*j,s,59,796,INK,LIME if j%2 else WHITE,2-j*2)
@lru_cache(22)
def geom(seq,j):
    p=runtime_path('cache','r1',seq,'%04d.png'%int(j))
    return Image.open(p).convert('RGBA')
@lru_cache(192)
def track3(seq,j):
    p=runtime_path('cache','r1',seq,'%04d.json'%int(j))
    return read(p)['anchors']if p.is_file()else {}
def model(im,seq,j,x,y,width,a=1,sh=0):
    if width<3 or a<.01:return {}
    t=int(round(j));q=geom(seq,t)
    h=width*q.height/q.width
    if sh:undercast(im,x,sh,width*.43,width*.067,a*.61)
    place(im,q,x,y,width,a,True)
    return {k:(x+(p[0]-.5)*width,y+(p[1]-.5)*h)for k,p in track3(seq,t).items()}
def pointer(im,x,y,r,f,c=RED):
    v=1+.06*cos(f*.181)
    circ(im,x+3,y+4,r*v,INK,10,.76);circ(im,x,y,r*v,c,8)
    for i in range(3):
        t=2*pi*i/3+f*.02
        line(im,x+r*v*1.26*cos(t),y+r*v*1.26*sin(t),x+r*v*1.6*cos(t),y+r*v*1.6*sin(t),c,7)
def paper_head(im,x,y,s,accent=LIME,n=85,width=830,rot=0):
    labeld(im,x+5,y+8,s,n,INK,'cn',width,INK,9,rot=rot)
    labeld(im,x,y,s,n,accent,'cn',width,INK,6,rot=rot)
def meter(im,x,y,v,width,col,fill=INK):
    card(im,x,y,width+10,44,22,fill,1)
    w=round(width*norm(v));l=x-width/2
    if w>1:card(im,l+w*.5,y,w,33,min(16,w/2),col,1)
def popscale(t):return 1+.115*sin(max(0,min(1,t/11))*pi)
def split(im,f,day=True):
    stars(im,[(43,199,16),(1010,200,17),(907,1350,19),(177,1669,24),(899,1724,29)],f,INK if day else LIME)
def animcue(im,f,pts,shade=RED):
    for x,y,at,r in pts:
        t=(f-at)/14
        if 0<=t<=1:circ(im,x,y,r*(1+expo(t)*.35),shade,5,1-ease(t))
class Set(Reel):
    def __init__(self,k):
        super().__init__(k)
        assert self.jobs and len(self.jobs)==len(self.positions)
        self.windows=[(max(0,j['inF']-1),1,*v,.96)for v,j in zip(self.positions,self.jobs)]
        self.windows.sort()
        self.parts=[a[0]for a in self.g]+[self.n]
    def end(self,im,f,day=False,stroke=None):
        self.present(im,f,stroke or (INK if day else LIME))
        return self.finish(im,f,setline('day' if day else 'night'))
    def make(self,f):
        i=max(bisect_right(self.parts,f)-1,0)
        if i<2:return self.opening(f)
        return self.rest(f,i,f-self.parts[i])
    def rest(self,f,i,u):raise ValueError('未布景 '+str(f))
def chat(im,x,y,w,h,text,t,me=True,n=48,accent=LIME,bold=None):
    e1=snap(t/9,1.25)
    if e1<=.02:return
    x+=(1-e1)*(95 if me else -95)
    fc=accent if me else WHITE
    d=ImageDraw.Draw(im)
    d.rounded_rectangle((x-w/2+4,y-h/2+9,x+w/2+4,y+h/2+9),27,'#14131c')
    d.rounded_rectangle((x-w/2,y-h/2,x+w/2,y+h/2),27,fc,INK,5)
    side=1 if me else -1
    tx=x+side*(w/2-5)
    d.polygon([(tx,y-16),(tx+side*24,y+5),(tx,y+17)],fc)
    d.line([(tx+side*3,y-17),(tx+side*27,y+5),(tx+side*3,y+17)],INK,5)
    labeld(im,x,y,text,n,INK,'cn',w-34,fillbold=bold)
def flip(im,x,y,n,c=WHITE,fill=INK,sz=1.,contrast=0):
    scaled=max(sz,.03)
    w=round(157*scaled);h=round(203*scaled)
    card(im,x+6,y+10,w,h,round(16*scaled),INK,1.)
    card(im,x,y,w,h,round(16*scaled),fill,1.)
    labeld(im,x,y-2,str(n),round(162*scaled),c,'impact',w-16)
    line(im,x-w/2,y,x+w/2,y,INK if fill!=INK else '#313337',4,.63)
def counter(im,x,y,val,t,sz=1.,c=LIME,b=INK):
    ss=list(str(val));q=len(ss)
    for j,v in enumerate(ss):
        u=norm((t-j*1.65)/7.4)
        if u>.01:flip(im,x+(j-(q-1)/2)*178*sz,y+(1-expo(u))*126,v,c,b,sz*snap(u,.86))
def stars(im,points,f,color=INK):
    for j,(x,y,r)in enumerate(points):shine(im,x,y,r*(1+sin(f/7+2*j)*.15),color,twist=.18*sin(j+f/19))
