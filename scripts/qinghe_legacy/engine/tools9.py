"""Reusable native vector, proof and inset tools. All coordinates are in final 9:16 pixels."""
from screen import *
from PIL import ImageChops
@lru_cache(42)
def framealpha(w,h,r):
    mask=Image.new('L',(w*2,h*2),0);ID.Draw(mask).rounded_rectangle((0,0,2*w-1,2*h-1),r*2,fill=255)
    return mask.resize((w,h),Image.Resampling.LANCZOS)
def mount(im,layer,x,y,w,h=None,r=39,edge=INK,border=6,shade=12,col=PAPER):
    w=round(w);h=round(h or layer.height*w/layer.width);r=min(int(r),w//2,h//2)
    x=round(x)-w//2;y=round(y)-h//2
    if h<3 or w<3:return
    if border:panel(im,x+w/2,y+h/2,w+2*border,h+2*border,edge,r+border,shade,edge,0)
    if layer.mode=='RGBA':
        b=Image.new('RGB',layer.size,col);b.paste(layer,(0,0),layer.getchannel('A'));layer=b
    if layer.size!=(w,h):layer=layer.resize((w,h),Image.Resampling.LANCZOS)
    im.paste(layer,(x,y),framealpha(w,h,r))
def frame(im,x,y,w,h,r,c=INK,wd=5):
    ID.Draw(im).rounded_rectangle((x-w*.5,y-h*.5,x+w*.5,y+h*.5),r,outline=c,width=wd)
def over(im,x,y,text,n=43,wide=None,c=LIME,b=INK,raw=0):
    flag(im,x,y,text,c,n,wide,raw,b)
def tickok(im,x,y,r=46,col=ELECTRIC,bg=PAPER,phase=1):
    circ(im,x,y,r,col);circ(im,x,y,r,INK,4)
    coords=[(x-r*.52,y-.01*r),(x-r*.091,y+r*.4),(x+r*.53,y-r*.36)]
    k=2*min(1,max(0,phase))
    for i in range(2):
        if k>i:
            s,t=coords[i:i+2]
            line(im,*s,lerp(s[0],t[0],min(k-i,1)),lerp(s[1],t[1],min(k-i,1)),bg,round(r*.205))
def xmark(im,x,y,r=46,col=RED):
    circ(im,x,y,r,col);circ(im,x,y,r,INK,4)
    for sign in [-1,1]:
        line(im,x-.438*r,y-.438*r*sign,x+.438*r,y+.438*r*sign,WHITE,round(r*.19))
def ribbon(im,x,y,w,h,text,n,bg=LIME,fg=INK,a=0):
    sticker(im,x,y,text,n,fg,bg,'cn',a,w,h,INK,r=round(h*.165),shadow=7)
def around(im,x,y,r,t,col=LIME):
    for j in range(4):
        angle=.7*j*pi*.71;t0=angle+t/37
        coords=[(x+cos(a)*r,y+sin(a)*r)for a in np.linspace(t0,t0+pi*.3,31)]
        path(im,coords,col,5)
def pile(im,x,y,w,h,tilt,col,shadow=12):
    q=Image.new('RGBA',(w+39,h+39));panel(q,w/2+14,h/2+14,w,h,col,r=24,shadow=shadow,strokeW=4)
    blit(im,q,x,y,tilt)
def footnote(im,text,day=False,at=1370,width=860,size=33):
    labeld(im,520,at,text,size,INK if day else PAPER,'med',width)
def accentbar(im,x,y,w=601,f=20,day=False):
    k=190*e(0,9,f)
    for j,c in enumerate((LIME,ELECTRIC if day else CYAN,LIME)):
        line(im,x-w/2+j*w/3,y,x-w/2+j*w/3+min(k,w/3-8),y,c,9)
def speakarc(im,x,y,t,dy=1,sy=1,c=LIME):
    for j in range(3):
        a=(t*.065+j*.31)%1
        u=(.192+a*.768)*sy
        coords=[(x+dy*u*95*cos(ang),y+u*95*sin(ang)) for ang in np.linspace(-.713,.713,43)]
        stroke(im,coords,c,6,1-a*a)
def question(im,x,y,f,col=LIME,n=146):
    paper_head(im,x,y+5*sin(f/8),'?',col,n,177,14*sin(f/17))
def zoom_tag(im,x,y,width,s,f):
    line(im,x-width/2,y,x+width/2,y,INK,7)
    for j in (-1,1):circ(im,x+j*width*.5,y,13,INK)
    flag(im,x,y,s,LIME,46,None,-2)
