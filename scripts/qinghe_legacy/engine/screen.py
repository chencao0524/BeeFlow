"""Nine single-question editorial videos. Source layers are original set pieces, audio and fixed cameras."""
from house import *
import functools
from PIL import ImageDraw as ID
from pathlib import Path as P
import os
from paths import SOURCE, source_path
LAYOUT=read(source_path('positions.json')) if source_path('positions.json').exists() else {}
K=int(os.getenv('K','1'))
_brief_file=P(os.environ.get('QINGHE_BRIEF_FILE', str(source_path('preflight.json'))))
_brief=read(_brief_file) if _brief_file.exists() else {'checks':[{'frame':''}]}
BRIEF=_brief.get('checks',[{'frame':''}])[K-1]
IMG=SOURCE
DASH='#14222c'
def tick(f,a,b):
    return norm((f-a)/max(1,b-a))
def inverse(t):return 1-t
def slide(f,a,n):return e(a,a+n,f)
def bump(f,a,n=7):return math.sin(norm((f-a)/n)*math.pi)
def length(q,w):
    return sum(math.dist(u,v)for u,v in zip(q,q[1:]))
def path(im,pts,c=RED,size=5,edge=0):
    if len(pts)<2:return
    if edge:ImageDraw.Draw(im).line(pts,INK,size+edge*2,joint='curve')
    ImageDraw.Draw(im).line(pts,c,size,joint='curve')
def name(im,x,y,t,n=64,c=INK,w=765,rot=0):
    labeld(im,x,y,t,n,c,width=w,rot=rot,fillbold=int(n*.032))
def flag(im,x,y,t,c=LIME,n=41,w=None,a=-3,b=INK):
    sticker(im,x,y,t,n,b,c,angle=a,width=w,h=round(n*1.59),r=12,shadow=6,outline=INK)
def intro(im,f,day,split=False,words=None):
    a,b=words or BRIEF['frame'].split('|')
    if split:
        name(im,321,337+4*cos(f/7),a,93,INK if day else WHITE,484,-1.2)
        sticker(im,320,494+3*sin(f/8),b,84,DAY if day else INK,INK if day else LIME,'cn',1.91,488,144,r=16,shadow=8 if not day else 0)
    else:
        name(im,522,308+4*cos(f/7),a,128,INK if day else WHITE,893,1.3)
        sticker(im,522,506+3*sin(f/9),b,111,DAY if day else INK,INK if day else LIME,'cn',-1.65,886,166,r=15,shadow=7 if not day else 0)
def stagecard(im,f,a,b='',day=False):
    if b:
        flag(im,507,264+3*sin(f/9),a,ELECTRIC if day else LIME,45,None,-2,WHITE if day else INK)
        name(im,516,427+2*sin(f/8),b,109,INK if day else WHITE,877)
    else:name(im,517,368,a,118,INK if day else WHITE,901,-1)
def title_bottom(im,x,y,t,day,n=57,w=840):
    labeld(im,x,y,t,n,INK if day else WHITE,width=w,fillbold=max(1,round(n*.025)))
def trace(im,q,a1,t,c,width=7):
    l=min(max(0,int(len(q)*a1)),len(q)-1);u=min(len(q),round(len(q)*t)+1)
    if u>l+1:stroke(im,q[l:u],c,width)
def dotsline(im,a,b,col,w=4,len_=14):
    x,y=a;X,Y=b;n=max(1,round(math.hypot(X-x,Y-y)/len_))
    for j in range(0,n,2):
        line(im,lerp(x,X,j/n),lerp(y,Y,j/n),lerp(x,X,(j+1)/n),lerp(y,Y,(j+1)/n),col,w)
def tilted(im,x,y,string,n,bold=3,color=LIME,ang=-4,mx=814):
    labeld(im,x+7,y+7,string,n,INK,'cn',mx,edge=INK,thick=11,rot=ang,fillbold=bold)
    labeld(im,x,y,string,n,color,'cn',mx,edge=INK,thick=9,rot=ang,fillbold=bold)
def spinner(im,x,y,r,c,phase,n=28):
    for j in range(n):
        t=j/n*2*pi+phase
        u=r*(1+(j%3)*.035)
        line(im,x+cos(t)*u,y+sin(t)*u,x+cos(t)*u*1.039,y+sin(t)*u*1.039,c,5)
def spritz(im,x,y,u,sz=1):
    for j in range(11):
        a=2*pi*j/11+u*.029
        r=(.83+.13*cos(a*5))*sz
        shine(im,x+cos(a)*r,y+sin(a)*r,18*(.8+.3*sin(u*.21+j)),WHITE if j%2 else GOLD,a)
def cutout(im,layer,x,y,w,a=1,sh=0):
    if sh:undercast(im,x,sh,w*.39,w*.042,.54)
    place(im,layer,x,y,w,a,True)
def snow(im,f,n=63):
    for j in range(n):
        v=j*153%31;t=2*pi*j/n
        x=(j*111.174+f*(2.83+v*.047))%1150-35
        y=(j*541.91+f*(3.5+v*.14))%1990-32
        circ(im,x,y,3.86+v*.078,WHITE,0,.29+.36*sin(t)**2)
def studio(f,day=False,r=None,speed=.21):
    if r is not None:
        return rays(DAY if day else NAVY,LINE if day else GRID,*r,f,speed,16,False)
    return pavement(f,not day)
def stepbody(im,x,y,width,text,val=0,h=98):
    panel(im,x,y,width,h,PAPER,r=22,strokeW=4)
    circ(im,x-width/2+51,y,28,ELECTRIC)
    name(im,x-width/2+51,y,str(val),35,WHITE,53)
    name(im,x+29,y,text,49,INK,width-121)
def hostpoint(host,x,y):return (host[0]-x if host[0]>512 else host[0]+x,host[1]+y)
class Show(Set):
    def __init__(self,k):
        self.positions=LAYOUT[str(k)]
        super().__init__(k)
    def which(self,f):
        for i,j in enumerate(self.jobs):
            if j['inF']<=f<j['outF']:return i
        return -1
    def host_slot(self,f):
        i=self.which(f)
        if i<0:return (517,918,876)
        return (277 if self.positions[i][0]>515 else 746,900,424)
    def note(self,f):
        item=self.t['groups']
        return max(0,bisect_right(self.parts,f)-1)
    def make(self,f):
        i=self.note(f)
        if f<self.parts[2]:return self.opening(f)
        return self.rest(f,i,f-self.parts[i])
    def finished(self,im,f,day=False,ed=None):
        return self.end(im,f,day,ed)
