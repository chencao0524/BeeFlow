#!/usr/bin/env python3
from __future__ import annotations
import argparse, json, math, subprocess, shutil, hashlib
from pathlib import Path
from PIL import Image, ImageDraw
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from render_qinghe_legacy_direct import background, chip, draw_icon, text_center, text_left, fit_text_center, fit_text_left, alpha_color, hexrgb, rounded, font
ROOT=Path(__file__).resolve().parents[1]
BRAND=ROOT/'workspace/assets/brand/qinghe-radio/v2/定位层/蜂羽映境与青禾-视频-9x16-月白.png'
COVER_BRAND=ROOT/'workspace/assets/brand/qinghe-radio/v2/定位层/蜂羽映境与青禾-封面-9x16-月白.png'

THEMES={
 'violet':('#120d2b','#25133c','#8c4ff0'), 'teal':('#062328','#103d3c','#35d8c5'),
 'blue':('#07182d','#123d67','#3e9cff'), 'rose':('#2a101d','#4a1c32','#ff5f93'),
 'amber':('#281a0b','#4d2c0e','#ffb347'), 'gold':('#231a08','#52340d','#ffd16a'),
 'coral':('#321617','#642a31','#ff8166'), 'indigo':('#101638','#202c61','#9ca8ff')}

def run(cmd):
 p=subprocess.run(cmd,cwd=ROOT,capture_output=True,text=True)
 if p.returncode: raise RuntimeError((p.stderr or p.stdout)[-4000:])

def q(s): return "'"+str(s).replace("'","'\\''")+"'"

def draw_card(d,box,fill,outline,accent,label,sub):
 rounded(d,box,32,alpha_color(fill,230),outline=alpha_color(outline,190),width=4)
 x=(box[0]+box[2])//2; y=box[1]+75
 text_center(d._image if hasattr(d,'_image') else None,(0,0),'',1)

def draw_generic(im,spec,shot_idx,p,global_t):
 d=ImageDraw.Draw(im); accent=spec['accent']; kind=spec['kind']; title=spec['shot_titles'][shot_idx-1]; sub=spec['shot_sub'][shot_idx-1]
 markers={'video-01':'炒货保存','video-02':'元旦出行','video-03':'跨年许愿','video-04':'年终复盘','video-05':'年度歌单','video-06':'新年祝福','video-07':'新年祝福','video-08':'新年祝福'}
 chip(im,(205,312),markers.get(spec.get('video_id',''), '青禾电台'),accent,width=220)
 fit_text_center(im,(540,520),title,78,850,'#fff9eb',stroke=2,min_size=34)
 fit_text_center(im,(540,620),sub,44,850,accent,min_size=24)
 # common animated progress cue
 d.line((150,1450,930,1450),fill=alpha_color(accent,80),width=4)
 d.line((150,1450,150+780*min(1,p),1450),fill=alpha_color(accent,235),width=10)
 if kind=='policy':
  if shot_idx==1:
   draw_icon(im,'cart',(540,920),210,accent); text_center(im,(540,1190),'继续 ≠ 自动打折',58,accent)
  elif shot_idx==2:
   rounded(d,(180,760,900,1250),34,alpha_color('#f8f1df',242),outline=alpha_color(accent,220),width=5); text_center(im,(540,880),'国家发展改革委',38,'#273943'); text_center(im,(540,1030),'2027  通知',84,'#8a2352'); chip(im,(540,1160),'继续实施并优化',accent,width=330)
  elif shot_idx==3:
   for i,(lab,icon) in enumerate([('家电','cart'),('汽车','fuel'),('家装','file')]):
    x=260+i*280; y=930+math.sin(global_t+i)*20; rounded(d,(x-105,y-145,x+105,y+145),26,alpha_color(accent if i==1 else '#17354b',225),outline=alpha_color(accent,180),width=4); draw_icon(im,icon,(x,y-20),100,'#071724' if i==1 else accent); text_center(im,(x,y+85),lab,42,'#071724' if i==1 else '#fff9eb')
  elif shot_idx==4:
   pts=[(240,920),(540,760),(840,970)]
   for i,(x,y) in enumerate(pts):
    if i:d.line((pts[i-1][0],pts[i-1][1],x,y),fill=alpha_color(accent,220),width=7)
    d.ellipse((x-42,y-42,x+42,y+42),fill=alpha_color(accent,230)); text_center(im,(x,y),str(i+1),42,'#071724')
   for (x,y),lab in zip(pts,('地区细则','参与商家','官方入口')): text_center(im,(x,y+92),lab,38,'#fff9eb')
  else:
   rows=['商品目录','补助比例和上限','开放时间','官方入口']
   for i,lab in enumerate(rows):
    y=760+i*125; d.rounded_rectangle((190,y-36,890,y+36),radius=20,fill=alpha_color('#132a3d',235),outline=alpha_color(accent,150),width=3); d.ellipse((225,y-19,263,y+19),outline=alpha_color(accent,230),width=4); d.line((235,y,245,y+10,260,y-13),fill=alpha_color(accent,240),width=5); text_left(im,(300,y-22),lab,36,'#fff9eb')
 elif kind=='fuel':
  if shot_idx==1:
   draw_icon(im,'fuel',(300,930),210,accent); chip(im,(720,810),'预计',accent,width=180); text_center(im,(640,1040),'≠ 正式调价',64,accent)
  elif shot_idx in (2,3):
   x0,y0=210,850
   for i in range(10):
    x=x0+(i%5)*160; y=y0+(i//5)*170; active=(i+0.5)/10<=min(1,p*1.1); rounded(d,(x-50,y-55,x+50,y+55),16,alpha_color(accent if active else '#163544',220),outline=alpha_color(accent,160),width=3); text_center(im,(x,y-4),str(i+1),44,'#071724' if active else '#fff9eb',din=True); text_center(im,(x,y+29),'工作日',20,'#071724' if active else '#b6d2d2')
   if shot_idx==3: text_center(im,(540,1230),'< 50 元 / 吨，可能不调',50,accent)
  elif shot_idx==4:
   rounded(d,(150,760,500,1180),30,alpha_color('#15394b',235),outline=alpha_color(accent,190),width=4); rounded(d,(580,760,930,1180),30,alpha_color('#39233e',235),outline=alpha_color('#ff9fb3',190),width=4); text_center(im,(325,870),'今天正好出城',42,accent); text_center(im,(755,870),'只是看到热搜',42,'#ff9fb3'); d.line((220,1010,430,1010),fill=alpha_color(accent,220),width=8); d.line((650,1010,860,1010),fill=alpha_color('#ff9fb3',180),width=8); d.line((755,940,755,1080),fill=alpha_color('#ff9fb3',210),width=10)
  elif shot_idx==5:
   rounded(d,(160,760,920,1210),34,alpha_color('#fbf0d9',242),outline=alpha_color(accent,220),width=5); text_center(im,(540,875),'价格公告',78,'#9b4f36'); text_center(im,(540,1040),'最终价格',56,'#273943'); chip(im,(540,1145),'以公告为准',accent,width=260)
  else:
   pts=[(220,980),(540,760),(860,980)]
   for i,(x,y) in enumerate(pts):
    if i:d.line((pts[i-1][0],pts[i-1][1],x,y),fill=alpha_color(accent,220),width=8)
    d.ellipse((x-54,y-54,x+54,y+54),fill=alpha_color(accent,225)); text_center(im,(x,y),str(i+1),46,'#071724',din=True)
   for (x,y),lab in zip(pts,('看机制','看公告','按行程')): text_center(im,(x,y+94),lab,40,'#fff9eb')
 elif kind=='road':
  if shot_idx==1:
   draw_icon(im,'file',(310,930),190,accent); text_center(im,(640,930),'元旦 ≠ 免费',64,accent)
  elif shot_idx==2:
   labs=['春节','清明','五一','国庆']
   for i,lab in enumerate(labs):
    x=180+i*240; y=920; d.ellipse((x-70,y-70,x+70,y+70),fill=alpha_color(accent,220),outline=(255,255,255,160),width=3); text_center(im,(x,y),str(i+1),46,'#071724',din=True); text_center(im,(x,y+110),lab,34,'#fff9eb')
  elif shot_idx==3:
   d.line((180,930,900,930),fill=alpha_color('#5e7480',220),width=18); d.line((240,930,820,930),fill=alpha_color(accent,230),width=10); chip(im,(540,760),'元旦不在范围',accent,width=300); draw_icon(im,'check',(540,1110),150,accent)
  elif shot_idx==4:
   rounded(d,(170,770,900,1140),28,alpha_color('#163544',235),outline=alpha_color(accent,170),width=4); text_center(im,(540,880),'ETC',100,accent,din=True); text_center(im,(540,1030),'不是免费通行证',46,'#fff9eb')
  elif shot_idx==5:
   for i,lab in enumerate(['路况','收费公告']):
    x=330+i*420; rounded(d,(x-140,820,x+140,1060),28,alpha_color('#17354b',235),outline=alpha_color(accent,180),width=4); draw_icon(im,'file',(x,900),90,accent); text_center(im,(x,1035),lab,38,'#fff9eb')
  else:
   text_center(im,(540,930),'预算',90,accent); text_center(im,(540,1100),'+  路线  +  平安',54,'#fff9eb')
 elif kind=='pantry':
  # Amber pantry cards use a distinct household-checklist visual grammar.
  if shot_idx==1:
   draw_icon(im,'cart',(330,925),190,accent); text_center(im,(665,925),'先别全拆',68,accent)
   chip(im,(540,1195),'香味要留住',accent,width=250)
  elif shot_idx==2:
   for i,(lab,subtxt) in enumerate([('包装','完整'),('日期','先看'),('散装','少买')]):
    x=240+i*300; y=900
    rounded(d,(x-120,y-170,x+120,y+170),28,alpha_color('#6b4216' if i==1 else '#33230f',235),outline=alpha_color(accent,210),width=4)
    draw_icon(im,'file',(x,y-50),92,accent)
    text_center(im,(x,y+60),lab,38,'#fff9eb'); text_center(im,(x,y+115),subtxt,32,accent)
  elif shot_idx==3:
   for i,(lab,icon) in enumerate([('分小袋','file'),('挤空气','spark'),('放密封盒','check')]):
    x=220+i*320; y=930
    d.ellipse((x-110,y-110,x+110,y+110),fill=alpha_color(accent if i==1 else '#3b2812',225),outline=alpha_color(accent,205),width=4)
    draw_icon(im,icon,(x,y-10),92,'#071724' if i==1 else accent)
    fit_text_center(im,(x,y+135),lab,34,250,'#fff9eb',min_size=24)
  elif shot_idx==4:
   rounded(d,(190,780,500,1170),32,alpha_color('#3d2411',240),outline=alpha_color(accent,190),width=4)
   draw_icon(im,'spark',(345,900),115,accent); text_center(im,(345,1070),'低温短烘',38,'#fff9eb')
   d.line((540,980,700,980),fill=alpha_color(accent,230),width=9); d.polygon([(700,950),(770,980),(700,1010)],fill=alpha_color(accent,230))
   rounded(d,(790,780,930,1170),32,alpha_color('#2e2114',240),outline=alpha_color('#ffe5b2',170),width=4); text_center(im,(860,900),'放凉',42,'#fff9eb'); text_center(im,(860,1045),'再密封',42,accent)
  elif shot_idx==5:
   for i,lab in enumerate(['少开袋','避高温','看干燥']):
    y=800+i*145; rounded(d,(175,y-42,905,y+42),22,alpha_color('#3a2714',235),outline=alpha_color(accent,170),width=3)
    d.ellipse((225,y-18,261,y+18),fill=alpha_color(accent,235)); text_left(im,(300,y-25),lab,42,'#fff9eb')
  else:
   text_center(im,(540,880),'买得开心',76,'#fff9eb'); text_center(im,(540,1030),'也要放得对',88,accent,stroke=2); chip(im,(540,1200),'发给置办年货的人',accent,width=370)
 elif kind=='outfit':
  if shot_idx in (1,2,3):
   cards=['保暖','显精神','能活动']; icons=['file','spark','check']
   for i,lab in enumerate(cards):
    x=250+i*285; y=930; rounded(d,(x-108,y-170,x+108,y+170),28,alpha_color(accent if i==shot_idx-1 else '#35182d',220),outline=alpha_color(accent,190),width=4); draw_icon(im,'check' if i==2 else 'file',(x,y-30),100,'#071724' if i==shot_idx-1 else accent); text_center(im,(x,y+100),lab,42,'#071724' if i==shot_idx-1 else '#fff9eb')
  elif shot_idx==4:
   for i,lab in enumerate(['鞋底稳','包要轻','袖口能抬手']):
    y=800+i*140; d.rounded_rectangle((180,y-40,900,y+40),radius=20,fill=alpha_color('#35182d',235),outline=alpha_color(accent,160),width=3); text_left(im,(250,y-24),lab,40,'#fff9eb'); d.ellipse((820,y-18,856,y+18),fill=alpha_color(accent,230))
  elif shot_idx==5:
   for i,lab in enumerate(['围巾','耳环','袜子']):
    x=280+i*260; d.ellipse((x-65,930-65,x+65,930+65),fill=alpha_color(accent if i==0 else '#57223a',220),outline=alpha_color(accent,180),width=3); text_center(im,(x,930),lab,34,'#071724' if i==0 else '#fff9eb')
  else:
   text_center(im,(540,900),'从出门',76,'#fff9eb'); text_center(im,(540,1030),'舒服到回家',86,accent)
 elif kind=='book':
  if shot_idx in (1,2,3):
   x=540; d.rounded_rectangle((190,760,890,1200),radius=28,fill=alpha_color('#4d2c0e',235),outline=alpha_color(accent,200),width=5); text_center(im,(540,860),f'第 {shot_idx} 页',54,accent); lines=['做成  ·  没做成  ·  改变想法','留下能复用的方法','继续一件  ·  停止一件'][shot_idx-1]; fit_text_center(im,(540,1030),lines,54,600,'#fff9eb',min_size=30)
  elif shot_idx==4:
   d.line((540,760,540,1180),fill=alpha_color(accent,190),width=6); text_center(im,(350,920),'继续',72,accent); text_center(im,(730,920),'停止',72,'#ff9fb3'); text_center(im,(350,1080),'一个动作',42,'#fff9eb'); text_center(im,(730,1080),'一个消耗',42,'#fff9eb')
  elif shot_idx==5:
   d.polygon([(300,780),(780,780),(900,950),(780,1140),(300,1140),(180,950)],fill=alpha_color('#4d2c0e',235),outline=alpha_color(accent,220)); text_center(im,(540,950),'生活地图',72,accent); text_center(im,(540,1070),'明年继续用',44,'#fff9eb')
  else:
   draw_icon(im,'file',(540,900),170,accent); text_center(im,(540,1160),'留给陪你走过的人',48,'#fff9eb')
 elif kind=='wish':
  if shot_idx in (1,2,3,4,5):
   labs=spec['shot_sub'][shot_idx-1].split('｜') if '｜' in spec['shot_sub'][shot_idx-1] else [spec['shot_sub'][shot_idx-1]]
   if len(labs)>1:
    for i,lab in enumerate(labs[:3]):
     x=250+i*285; y=930+math.sin(global_t+i)*15; d.ellipse((x-115,y-115,x+115,y+115),fill=alpha_color(accent if i==0 else '#17354b',210),outline=alpha_color(accent,200),width=4); fit_text_center(im,(x,y),lab,38,190,'#071724' if i==0 else '#fff9eb',min_size=22)
   else:
    d.ellipse((540-170,850-170,540+170,850+170),fill=alpha_color(accent,190),outline=alpha_color(accent,240),width=5); fit_text_center(im,(540,850),labs[0],54,280,'#071724',min_size=30); text_center(im,(540,1140),'从今天落地',48,'#fff9eb')
  else:
   text_center(im,(540,880),'新年好',108,accent,stroke=2); text_center(im,(540,1040),'愿你被生活接住',54,'#fff9eb'); text_center(im,(540,1150),'也接住身边的人',46,'#fff9eb')

def make_cover(batch,vid,spec,root,run_id):
 out=root/'artifacts/runs'/run_id/vid
 for name,size in [('9x16',(1080,1920)),('3x4',(900,1200)),('4x3',(1200,900))]:
  im=Image.new('RGBA',size,(0,0,0,0)); w,h=size; theme=spec['theme']; top,bottom,glow=THEMES[theme]
  d=ImageDraw.Draw(im); a=hexrgb(top); b=hexrgb(bottom)
  for y in range(h):
   qy=y/max(1,h-1); c=tuple(round(a[i]*(1-qy)+b[i]*qy) for i in range(3)); d.line((0,y,w,y),fill=(*c,255))
  cx,cy=w*.52,h*.48; d.ellipse((cx-w*.33,cy-h*.22,cx+w*.33,cy+h*.22),fill=alpha_color(glow,45))
  d.ellipse((w*.14,h*.18,w*.48,h*.49),outline=alpha_color(spec['accent'],190),width=max(3,int(w/240))); d.ellipse((w*.52,h*.28,w*.86,h*.62),outline=alpha_color(spec['accent'],140),width=max(3,int(w/260)))
  fit_text_center(im,(w*.5,h*.17),spec['headline'][0],int(w*.075),int(w*.86),'#fff9eb',stroke=2,min_size=28)
  fit_text_center(im,(w*.5,h*.25),spec['headline'][1],int(w*.055),int(w*.86),spec['accent'],min_size=24)
  fit_text_center(im,(w*.5,h*.65),spec['shot_titles'][0],int(w*.06),int(w*.82),'#fff9eb',min_size=22)
  cover_src=Image.open(COVER_BRAND).convert('RGBA')
  br=cover_src.resize((w,int(cover_src.height*w/cover_src.width)))
  im.alpha_composite(br,(0,h-br.height))
  path=out/f'封面-{name}-青禾旧法直出.png'; im.convert('RGB').save(path,quality=95)

def render(batch_name,vid,run_id,plan_path,agent_decision_path=None):
 batch=ROOT/'workspace/batches'/batch_name; plan=json.loads((batch/plan_path).read_text(encoding='utf-8')); spec=dict(plan['videos'][vid]); spec['video_id']=vid
 decision_path = (batch/agent_decision_path) if agent_decision_path else None
 decision = json.loads(decision_path.read_text(encoding='utf-8')) if decision_path else None
 if decision:
  if decision.get('video_id') != vid or len(decision.get('shots', [])) != len(spec['shot_titles']):
   raise RuntimeError(f'{vid}: agent_decision does not match shot plan')
  spec['shot_titles'] = [s['onscreen'] for s in decision['shots']]
  spec['shot_sub'] = [s.get('visual', spec['shot_sub'][i]) for i,s in enumerate(decision['shots'])]
 vroot=batch/'artifacts/runs'/run_id/vid; frames=vroot/'frames'; shots=vroot/'shots'; frames.mkdir(parents=True,exist_ok=True); shots.mkdir(parents=True,exist_ok=True)
 manifest=json.loads((batch/spec['manifest']).read_text(encoding='utf-8')); audio=(batch/spec['audio'])
 brand=Image.open(ROOT/plan['brand_layer'] if False else ROOT/plan.get('brand_layer','workspace/assets/brand/qinghe-radio/v2/定位层/蜂羽映境与青禾-视频-9x16-月白.png')).convert('RGBA')
 # above plan is relative to ROOT
 brand=Image.open(ROOT/plan.get('brand_layer','workspace/assets/brand/qinghe-radio/v2/定位层/蜂羽映境与青禾-视频-9x16-月白.png')).convert('RGBA')
 durations=[float(x['seconds'])+float(x.get('pause_after',0)) for x in manifest['segments']]; counts=[max(1,round(x*24)) for x in durations]
 if len(counts)!=len(spec['shot_titles']): raise RuntimeError(f'{vid} segment/shot mismatch')
 shot_files=[]; gt=0
 for si,(dur,n) in enumerate(zip(durations,counts),1):
  folder=frames/f'shot-{si:02d}'; folder.mkdir(exist_ok=True)
  for fi in range(n):
   lt=fi/24; p=min(1,lt/max(.1,float(manifest['segments'][si-1]['seconds']))); im=background(spec['theme'],gt+lt); draw_generic(im,spec,si,p,gt+lt)
   cap=Image.new('RGBA',(940,112),(0,0,0,0)); cd=ImageDraw.Draw(cap); rounded(cd,(0,0,940,112),24,(4,13,25,175),outline=alpha_color(spec['accent'],130),width=2); fit_text_center(cap,(470,56),manifest['segments'][si-1]['text'],34,890,'#fffdf6',min_size=18); im.alpha_composite(cap,(70,1540)); im.alpha_composite(brand); im.convert('RGB').save(folder/f'frame-{fi:06d}.png',quality=95)
  sf=shots/f'shot-{si:02d}.mp4'; run(['ffmpeg','-v','error','-y','-framerate','24','-i',str(folder/'frame-%06d.png'),'-frames:v',str(n),'-c:v','libx264','-preset','medium','-crf','17','-pix_fmt','yuv420p',str(sf)]); shot_files.append(sf); gt+=dur
 concat=vroot/'concat.txt'; concat.write_text(''.join(f'file {q(p)}\n' for p in shot_files),encoding='utf-8'); silent=vroot/'picture.mp4'; run(['ffmpeg','-v','error','-y','-f','concat','-safe','0','-i',str(concat),'-c','copy',str(silent)])
 total=sum(counts)/24; out=vroot/'正式成片-青禾旧法直出.mp4'; music=ROOT/'workspace/third_party/hyperframes-templates/20261230/full-repos/hyperframes/skills/media-use/audio/assets/sfx/sparkle.mp3'
 # use one low-volume cue, distinct cue recorded in manifest
 graph=f'[1:a]aloop=loop=-1:size=200000000,volume=0.05,aresample=48000,atrim=duration={total:.3f}[m];[0:a]aresample=48000,apad,atrim=duration={total:.3f}[v];[v][m]amix=inputs=2:duration=first:dropout_transition=2,loudnorm=I=-16:TP=-1.5:LRA=10,aresample=48000,atrim=duration={total:.3f}[a]'
 run(['ffmpeg','-v','error','-y','-i',str(audio),'-i',str(music),'-i',str(silent),'-filter_complex',graph,'-map','2:v:0','-map','[a]','-t',f'{total:.3f}','-c:v','copy','-c:a','aac','-ar','48000','-ac','2','-b:a','256k','-movflags','+faststart',str(out)])
 make_cover(batch,vid,spec,ROOT/'workspace/batches'/batch_name,run_id)
 manifest={'schema':'qinghe.legacy-direct-render/1','status':'rendered_pending_review','video_id':vid,'method':'qinghe-legacy-direct-v1','narration_first':True,'digital_human':False,'voice':plan.get('voice'),'audio':str(audio.relative_to(ROOT)),'music':str(music.relative_to(ROOT)),'duration':total,'output':str(out.relative_to(ROOT))}
 if decision_path:
  manifest['agent_decision'] = str(decision_path.relative_to(ROOT))
  manifest['agent_decision_sha256'] = hashlib.sha256(decision_path.read_bytes()).hexdigest()
 (vroot/'legacy_render_manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
 return out

def main():
 ap=argparse.ArgumentParser(); ap.add_argument('batch'); ap.add_argument('--video',required=True); ap.add_argument('--run-id',default='qinghe-legacy-direct-01'); ap.add_argument('--plan',default='docs/production-plan.json'); ap.add_argument('--agent-decision'); a=ap.parse_args(); print(render(a.batch,a.video,a.run_id,a.plan,a.agent_decision))
if __name__=='__main__': main()
