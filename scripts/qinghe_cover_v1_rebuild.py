#!/usr/bin/env python3
from __future__ import annotations
import argparse, json, math, hashlib, shutil
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from render_qinghe_legacy_direct import font, fit_text_center, text_center, alpha_color, hexrgb, rounded, draw_icon
ROOT=Path(__file__).resolve().parents[1]
COVER_BRAND=ROOT/'workspace/assets/brand/qinghe-radio/v2/定位层/蜂羽映境与青禾-封面-9x16-月白.png'
THEMES={
 'violet':('#120d2b','#25133c','#8c4ff0'), 'teal':('#062328','#103d3c','#35d8c5'),
 'blue':('#07182d','#123d67','#3e9cff'), 'rose':('#2a101d','#4a1c32','#ff5f93'),
 'amber':('#281a0b','#4d2c0e','#ffb347'), 'gold':('#231a08','#52340d','#ffd16a')}

def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def gradient(size, top, bottom):
    w,h=size; im=Image.new('RGB',size); d=ImageDraw.Draw(im); a=hexrgb(top); b=hexrgb(bottom)
    for y in range(h):
        q=y/max(1,h-1); c=tuple(round(a[i]*(1-q)+b[i]*q) for i in range(3)); d.line((0,y,w,y),fill=c)
    return im.convert('RGBA')
def draw_pattern(im,accent,seed):
    w,h=im.size; d=ImageDraw.Draw(im)
    for i in range(12):
        x=(seed*47+i*113)%w; y=(seed*71+i*89)%h; r=2+(i%4)
        d.ellipse((x-r,y-r,x+r,y+r),fill=alpha_color('#ffffff' if i%3 else accent,42))
    d.line((int(w*.08),int(h*.16),int(w*.92),int(h*.16)),fill=alpha_color('#ffffff',38),width=max(2,w//540))
    d.line((int(w*.08),int(h*.84),int(w*.92),int(h*.84)),fill=alpha_color(accent,70),width=max(2,w//480))
def topic_icon(vid,im,center,size,accent):
    x,y=center; d=ImageDraw.Draw(im)
    if vid=='video-01':
        draw_icon(im,'cart',center,size,accent); d.ellipse((x-size*.25,y-size*.12,x+size*.25,y+size*.38),outline=alpha_color(accent,170),width=max(3,size//35))
    elif vid=='video-02':
        draw_icon(im,'fuel',center,size,accent); d.arc((x-size*.5,y-size*.5,x+size*.5,y+size*.5),200,340,fill=alpha_color('#fff9eb',150),width=max(3,size//30))
    elif vid=='video-03':
        d.line((x-size*.56,y+size*.2,x-size*.18,y-size*.12,x+size*.16,y+size*.18,x+size*.56,y-size*.2),fill=alpha_color(accent,230),width=max(5,size//18),joint='curve');
        draw_icon(im,'check',(x+size*.18,y-size*.15),int(size*.42),accent)
    elif vid=='video-04':
        d.ellipse((x-size*.26,y-size*.38,x+size*.26,y+size*.18),outline=alpha_color(accent,220),width=max(4,size//24)); d.line((x-size*.26,y-size*.05,x-size*.48,y+size*.48,x+size*.48,y+size*.48,x+size*.26,y-size*.05),fill=alpha_color(accent,220),width=max(4,size//24)); d.line((x-size*.26,y+size*.08,x+size*.26,y+size*.08),fill=alpha_color('#fff9eb',180),width=max(3,size//32))
    elif vid=='video-05':
        draw_icon(im,'file',center,size,accent); d.line((x-size*.23,y-size*.28,x+size*.18,y+size*.25),fill=alpha_color(accent,220),width=max(4,size//28))
    else:
        d.ellipse((x-size*.46,y-size*.46,x+size*.46,y+size*.46),outline=alpha_color(accent,220),width=max(4,size//25)); d.arc((x-size*.25,y-size*.25,x+size*.25,y+size*.25),210,330,fill=alpha_color('#fff9eb',210),width=max(4,size//25)); d.line((x,y-size*.1,x,y+size*.26),fill=alpha_color(accent,220),width=max(4,size//28))
def make_source(spec, out):
    top,bottom,glow=THEMES[spec['theme']]; im=gradient((1200,1200),top,bottom); draw_pattern(im,spec['accent'],int(spec['video_id'][-2:]))
    d=ImageDraw.Draw(im); accent=spec['accent']; w=h=1200
    # square hero is a no-text visual source, separate from all cover typography
    d.rounded_rectangle((135,145,1065,1055),radius=92,fill=alpha_color('#000000',32),outline=alpha_color(accent,180),width=8)
    d.ellipse((240,250,960,970),fill=alpha_color(glow,92),outline=alpha_color(accent,160),width=6)
    d.ellipse((330,340,870,880),outline=alpha_color('#fff9eb',92),width=4)
    topic_icon(spec['video_id'],im,(600,610),350,accent)
    # bottom abstract anchor, still no text
    d.line((310,970,890,970),fill=alpha_color(accent,180),width=8)
    im.convert('RGB').save(out,quality=96,subsampling=0)
    return out

def add_brand(im):
    src=Image.open(COVER_BRAND).convert('RGBA')
    # only the top logo strip is carried into the poster, keeping the source independent
    strip=src.crop((0,0,src.width,300))
    strip=strip.resize((im.width, round(300*im.width/src.width)),Image.Resampling.LANCZOS)
    im.alpha_composite(strip,(0,18))

def compose(spec, source, ratio, out):
    sizes={'9x16':(1080,1920),'3x4':(1080,1440),'4x3':(1440,1080)}; w,h=sizes[ratio]
    top,bottom,glow=THEMES[spec['theme']]; im=gradient((w,h),top,bottom); draw_pattern(im,spec['accent'],int(spec['video_id'][-2:])+3)
    d=ImageDraw.Draw(im); accent=spec['accent']
    add_brand(im)
    title=spec['headline']; subtitle=spec['shot_titles'][0]
    if ratio=='9x16':
        hero_side=770; hx=(w-hero_side)//2; hy=530; title_y=290; sub_y=400; footer_y=1430
    elif ratio=='3x4':
        hero_side=760; hx=(w-hero_side)//2; hy=410; title_y=170; sub_y=282; footer_y=1240
    else:
        hero_side=650; hx=700; hy=235; title_y=315; sub_y=410; footer_y=915
    hero=Image.open(source).convert('RGBA').resize((hero_side,hero_side),Image.Resampling.LANCZOS)
    mask=Image.new('L',(hero_side,hero_side),0); ImageDraw.Draw(mask).rounded_rectangle((0,0,hero_side-1,hero_side-1),radius=max(38,hero_side//14),fill=255); hero.putalpha(mask)
    im.alpha_composite(hero,(hx,hy)); d.rounded_rectangle((hx,hy,hx+hero_side,hy+hero_side),radius=max(38,hero_side//14),outline=alpha_color(accent,230),width=max(4,w//270))
    if ratio=='4x3':
        tx=98; fit_text_center(im,(tx+300,title_y),title[0],72,610,'#fff9eb',stroke=2); fit_text_center(im,(tx+300,sub_y),title[1],54,610,accent)
        fit_text_center(im,(tx+300,footer_y),subtitle,38,610,'#fff9eb',min_size=24)
        d.line((70,1010,1370,1010),fill=alpha_color(accent,150),width=5)
        rect=[hx,hy,hero_side,hero_side]
    else:
        fit_text_center(im,(w/2,title_y),title[0],78 if ratio=='9x16' else 68,int(w*.84),'#fff9eb',stroke=2)
        fit_text_center(im,(w/2,sub_y),title[1],54 if ratio=='9x16' else 48,int(w*.84),accent)
        fit_text_center(im,(w/2,footer_y),subtitle,38,int(w*.86),'#fff9eb',min_size=24)
        d.line((70,h-150,w-70,h-150),fill=alpha_color(accent,150),width=5)
        rect=[hx,hy,hero_side,hero_side]
    im.convert('RGB').save(out,quality=96,subsampling=0,optimize=True)
    return rect

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('batch'); ap.add_argument('--plan',default='docs/production-plan-run03.json'); ap.add_argument('--run-id',default='qinghe-legacy-direct-04'); args=ap.parse_args()
    batch=ROOT/'workspace/batches'/args.batch; plan=json.loads((batch/args.plan).read_text())
    for vid,spec in plan['videos'].items():
        spec=dict(spec); spec['video_id']=vid
        run_dir=batch/'artifacts/runs'/args.run_id/vid; run_dir.mkdir(parents=True,exist_ok=True)
        source_dir=batch/'artifacts/runs'/args.run_id/'cover-sources'/vid; source_dir.mkdir(parents=True,exist_ok=True)
        source=source_dir/'主视觉底片-无字.png'; make_source(spec,source)
        delivery=batch/'artifacts/delivery'/vid; delivery.mkdir(parents=True,exist_ok=True)
        # preserve run03 delivery covers before replacing standard names
        for ratio in ('9x16','3x4','4x3'):
            old=delivery/f'封面-{ratio}.png'
            if old.exists():
                backup=delivery/f'封面-{ratio}-run03.png'
                if not backup.exists(): shutil.copy2(old,backup)
            out=run_dir/f'封面-{ratio}-青禾v1复刻.png'; rect=compose(spec,source,ratio,out)
            shutil.copy2(out,delivery/f'封面-{ratio}.png')
        cover={"schema":"qinghe.cover-plan.v1","video_id":vid,"status":"ready","source_path":str(source.relative_to(ROOT)),"source_sha256":sha(source),"source_type":"自制无字1:1主题主视觉底片","title":spec['headline'],"palette":spec['theme'],"brand_layers":["蜂羽映境","青禾"],"ratios":{}}
        for ratio in ('9x16','3x4','4x3'):
            p=delivery/f'封面-{ratio}.png'; cover['ratios'][ratio]={"path":str(p.relative_to(ROOT)),"bytes":p.stat().st_size,"sha256":sha(p),"hero_rect":compose_rect(spec,ratio),"crop_evidence":"独立海报排版，源自无字1:1主视觉底片，非视频截帧"}
        (batch/'docs/videos'/vid/'cover_plan.json').write_text(json.dumps(cover,ensure_ascii=False,indent=2)+'\n')
        print(vid, source, {r:cover['ratios'][r]['sha256'][:8] for r in cover['ratios']})

def compose_rect(spec,ratio):
    w,h={'9x16':(1080,1920),'3x4':(1080,1440),'4x3':(1440,1080)}[ratio]
    if ratio=='9x16': return [(w-770)//2,530,770,770]
    if ratio=='3x4': return [(w-760)//2,410,760,760]
    return [700,235,650,650]
if __name__=='__main__': main()
