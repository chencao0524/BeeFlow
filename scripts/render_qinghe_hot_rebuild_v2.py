#!/usr/bin/env python3
"""Qinghe v2 renderer with per-video visual/presenter profiles.

The renderer follows the archived Qinghe method: narration-first, full-sentence
A2V performance for host segments, explicit shot card layouts, animated page
layers, and independent cover/publishing outputs. It does not reuse one visual
profile across a batch.
"""
from __future__ import annotations
import argparse, json, shlex, shutil, subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SEQ=ROOT/'workspace/.runtime/qinghe-sequence'
PROFILES={
 'video-01': {
  'template_id':'qinghe-radio-ray-card-v1','template_name':'紫色放射光·清单卡','theme':'purple',
  'palette':'紫罗兰 / 粉红 / 荧光黄绿','portrait':'artifacts/source/qinghe-cast1.png','presenter':'cast1·酒红针织',
  'host_map':{1:'host-01-v1',7:'host-07-v1'},'cover_badge':'国补判断清单'
 },
 'video-02': {
  'template_id':'qinghe-radio-lab-grid-v2','template_name':'琥珀实验室·机制卡','theme':'amber',
  'palette':'深青 / 琥珀 / 青绿色','portrait':'artifacts/source/qinghe-cast2.png','presenter':'cast2·琥珀工装',
  'host_map':{1:'host-01-v2',6:'host-06-v2'},'cover_badge':'油价机制三步'
 }
}
CARD_TEXT={
 'video-01':[
  '国补继续 ≠ 什么都能补','政策继续，规则要看通知','家电 · 汽车 · 家装\n按品类看上限','地区细则 · 参与商家 · 官方入口','买前四查 · 目录 · 比例上限 · 开放时间 · 官方入口','继续是真的\n什么都能补不是真的','先查清楚，再下单'],
 'video-02':['预计上调 ≠ 正式调价','每十个工作日调整一次','不足50元/吨\n可能不调整','先看行程，再决定','最终价格看官方公告','机制 → 公告 → 行程']
}

def load(p): return json.loads(Path(p).read_text(encoding='utf-8'))
def run(cmd):
 p=subprocess.run(cmd,cwd=ROOT,capture_output=True,text=True)
 if p.returncode: raise RuntimeError(p.stderr[-2000:] or 'command failed')
def rel(p): return str(Path(p).relative_to(ROOT))
def render_video(batch_name,video_id):
 profile=PROFILES[video_id]; batch=ROOT/'workspace/batches'/batch_name
 scripts={x['id']:x for x in load(batch/'docs/film/scripts.json')}; row=scripts[video_id]
 root_run=batch/'artifacts/runs/qinghe-rebuild-02'/video_id; tts=root_run/'tts-output-qinghe-v1'; manifest=load(tts/'manifest.json')
 shots=list(row['shots']); segs=manifest['segments']
 if len(segs)==len(shots)+1:
  last=dict(shots[-1]); last.update({'shot':len(shots)+1,'spoken':segs[-1]['text'],'onscreen':'先查清楚，再下单','visual':'把核验清单转给准备买大件的家人。','transition':'来源标注停留后淡出。'}); shots.append(last)
 if len(segs)!=len(shots): raise ValueError(f'{video_id}: shot/TTS mismatch')
 out=root_run/'final'; out.mkdir(parents=True,exist_ok=True); shot_dir=out/'shots'; shot_dir.mkdir(exist_ok=True)
 host_root=root_run/'digital-human'; host_map={k:host_root/v/'result.mp4' for k,v in profile['host_map'].items()}
 durations=[float(s['seconds'])+float(s.get('pause_after',0)) for s in segs]; starts=[]; cur=0
 for d in durations: starts.append(cur); cur+=d
 outs=[]; frame_root=root_run/'frames'; frame_root.mkdir(parents=True,exist_ok=True)
 cards=CARD_TEXT[video_id]
 for idx,(shot,duration,seg) in enumerate(zip(shots,durations,segs),1):
  fs=frame_root/f'shot-{idx:02d}'; fs.mkdir(parents=True,exist_ok=True)
  frames=max(1,round(duration*24)); onscreen=cards[idx-1] if idx-1<len(cards) else shot.get('onscreen','')
  visual=shot.get('visual',''); label=f'镜头 {idx}/{len(shots)}'
  run([str(SEQ),str(fs),row['title'],onscreen,visual,label,profile['theme'],str(frames)])
  shot_file=shot_dir/f'shot-{idx:02d}.mp4'
  base_cmd=['ffmpeg','-v','error','-y','-framerate','24','-i',str(fs/'frame-%06d.png'),'-t',f'{duration:.3f}']
  host=host_map.get(idx); speech=float(seg['seconds'])
  if host and host.is_file():
   # The A2V clip is trimmed to the exact speech duration. The pause belongs
   # to the page timeline, not to the mouth animation.
   x,y=(710,260) if profile['theme']=='purple' else (710,300)
   fadeout=max(0.12,speech-0.16)
   graph=(f'[0:v]format=yuv420p[bg];[1:v]trim=duration={speech:.3f},setpts=PTS-STARTPTS,'
          f'scale=300:368,setsar=1,format=rgba,drawbox=x=5:y=5:w=290:h=358:color={"ff8bc2" if profile["theme"]=="purple" else "ffc04a"}@0.95:t=5,'
          f'fade=t=in:st=0:d=0.14:alpha=1,fade=t=out:st={fadeout:.3f}:d=0.14:alpha=1[host];'
          f'[bg][host]overlay=x={x}:y={y}:eof_action=pass:eval=frame[out]')
   cmd=base_cmd+['-i',str(host),'-filter_complex',graph,'-map','[out]']
  else:
   cmd=base_cmd+['-map','0:v']
  cmd += ['-r','24','-t',f'{duration:.3f}','-c:v','libx264','-preset','veryfast','-crf','18','-pix_fmt','yuv420p',str(shot_file)]
  run(cmd); outs.append(shot_file)
 concat=out/'concat.txt'; concat.write_text(''.join(f"file {shlex.quote(str(x))}\n" for x in outs),encoding='utf-8')
 silent=out/'picture.mp4'; run(['ffmpeg','-v','error','-y','-f','concat','-safe','0','-i',str(concat),'-c','copy',str(silent)])
 output=out/'正式成片-青禾声线-v2.mp4'; audio=tts/'course.wav'; total=sum(durations)
 run(['ffmpeg','-v','error','-y','-i',str(silent),'-i',str(audio),'-map','0:v:0','-map','1:a:0','-t',f'{total:.3f}','-c:v','copy','-c:a','aac','-b:a','192k',str(output)])
 meta={'schema':'beeflow.qinghe-hot-rebuild/2','video_id':video_id,'template_id':profile['template_id'],'template_name':profile['template_name'],'palette':profile['palette'],'presenter':profile['presenter'],'portrait':profile['portrait'],'canvas':{'width':1080,'height':1920,'fps':24},'voice':'qinghe-K','voice_reference':'workspace/batches/20261231-douyin-hot-topic-03/artifacts/source/qinghe-k-reference.wav','timeline':'narration-first','host_method':'full-sentence LTX A2V with exact speech segment, trimmed to speech duration before compositing','host_segments':[{'shot':k,'start':starts[k-1],'speech_end':starts[k-1]+float(segs[k-1]['seconds']),'shot_end':starts[k-1]+durations[k-1],'speech_seconds':float(segs[k-1]['seconds']),'pause_after':float(segs[k-1].get('pause_after',0)),'source':rel(v)} for k,v in host_map.items() if v.is_file()],'output':rel(output)}
 (out/'render_manifest.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2)+'\n',encoding='utf-8'); return output,meta
if __name__=='__main__':
 ap=argparse.ArgumentParser(); ap.add_argument('batch'); ap.add_argument('--video',required=True); a=ap.parse_args(); print(render_video(a.batch,a.video)[0])
