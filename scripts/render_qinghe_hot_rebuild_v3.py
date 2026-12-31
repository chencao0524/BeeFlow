#!/usr/bin/env python3
"""Qinghe v3 renderer.

This version follows the archived Qinghe production method more faithfully.
Each video has a separate visual template, palette and presenter. Watermarks
are part of the page design, shot labels are omitted, and the A2V host clip is
kept inside an inner padded frame and trimmed to the exact spoken segment.
"""
from __future__ import annotations
import argparse, hashlib, json, shlex, subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SEQ=ROOT/'workspace/.runtime/qinghe-sequence-v3'
PROFILES={
 'video-01': {
  'template_id':'qinghe-radio-burst-editorial-v3','template_name':'紫色放射·热点编辑台','theme':'burst',
  'palette':'紫罗兰 / 粉红 / 荧光黄绿','portrait':'artifacts/source/qinghe-cast1.png','presenter':'cast1·酒红针织',
  'host_map':{1:'host-01-v3a',7:'host-07-v3a'},'cover_badge':'国补判断清单'
 },
 'video-02': {
  'template_id':'qinghe-radio-editorial-paper-v3','template_name':'青绿色纸张·机制流程卡','theme':'editorial',
  'palette':'青绿色 / 米白 / 琥珀橙','portrait':'artifacts/source/qinghe-cast2.png','presenter':'cast2·琥珀工装',
  'host_map':{1:'host-01-v3a',6:'host-06-v3a'},'cover_badge':'油价机制三步'
 }
}
CARD_TEXT={
 'video-01':[
  '明年国补继续？\n先别把它理解成“什么都能补”','官方通知：2027年继续实施\n并优化“两新”政策','按品类  ·  按条件  ·  有上限','能不能领 = 地区细则\n+ 参与商家 + 官方入口','买前四查：目录  ·  比例上限\n开放时间  ·  官方入口','政策继续 ≠ 所有商品自动补贴','先查清楚，再下单'],
 'video-02':[
  '油价“预计上调”\n= 最终价格吗？','每10个工作日调整\n发布日24时生效','不足50元/吨\n可能不调，金额可累加','按行程决定\n不为“预计”盲目排队','最终价格\n以官方公告为准','先看机制 → 再看公告\n最后按行程决定']
}

def load(p): return json.loads(Path(p).read_text(encoding='utf-8'))
def run(cmd):
 p=subprocess.run(cmd,cwd=ROOT,capture_output=True,text=True)
 if p.returncode: raise RuntimeError(p.stderr[-3000:] or 'command failed')
def rel(p): return str(Path(p).relative_to(ROOT))
def probe_duration(p):
 return float(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','default=nw=1:nk=1',str(p)],cwd=ROOT))

def render_video(batch_name,video_id):
 profile=PROFILES[video_id]; batch=ROOT/'workspace/batches'/batch_name
 plan_path=batch/'docs/videos'/video_id/'production_plan.json'; plan=load(plan_path); decision=None
 if plan.get('method_profile'):
  decision_ref=plan.get('agent_decision')
  if plan.get('method_runtime_bound') is not True or not isinstance(decision_ref,str):
   raise RuntimeError(f'{video_id}: method profile is recorded but not runtime-bound to an Agent decision')
  decision_path=Path(decision_ref)
  if not decision_path.is_absolute():
   batch_candidate=batch/decision_path
   decision_path=batch_candidate if batch_candidate.is_file() else ROOT/decision_path
  if not decision_path.is_file(): raise RuntimeError(f'{video_id}: missing agent decision {decision_ref}')
  decision=load(decision_path)
  if decision.get('status') not in ('approved','adopted','pass') or decision.get('runtime_bound') is not True:
   raise RuntimeError(f'{video_id}: agent decision is not approved for runtime execution')
  if not isinstance(decision.get('shot_bindings'),list) or not decision.get('shot_bindings'):
   raise RuntimeError(f'{video_id}: approved agent decision lacks shot_bindings')
  if not isinstance(decision.get('host_segments'),list):
   raise RuntimeError(f'{video_id}: approved agent decision lacks host_segments')
 scripts={x['id']:x for x in load(batch/'docs/film/scripts.json')}; row=scripts[video_id]
 run_id=str(plan.get('run_id') or 'qinghe-rebuild-03')
 root_run=batch/'artifacts/runs'/run_id/video_id
 tts_ref=str(plan.get('tts_output_dir') or '').strip()
 tts=Path(tts_ref) if tts_ref else root_run/'tts-output-qinghe-v1'
 if not tts.is_absolute():
  candidate=batch/tts
  tts=candidate if candidate.is_dir() else ROOT/tts
 manifest=load(tts/'manifest.json')
 shots=list(row['shots']); segs=manifest['segments']
 if decision is not None and len(decision['shot_bindings']) != len(shots):
  raise RuntimeError(f'{video_id}: agent decision shot_bindings do not match scripts.json')
 if len(segs)==len(shots)+1:
  last=dict(shots[-1]); last.update({'shot':len(shots)+1,'spoken':segs[-1]['text'],'onscreen':'先查清楚，再下单。','visual':'把核验清单转给准备买大件的家人。','transition':'来源标注停留后淡出。'}); shots.append(last)
 if len(segs)!=len(shots): raise ValueError(f'{video_id}: shot/TTS mismatch')
 out=root_run/'final'; out.mkdir(parents=True,exist_ok=True); shot_dir=out/'shots'; shot_dir.mkdir(exist_ok=True)
 selected_template_id=str((decision or {}).get('selected_template_id') or plan.get('selected_template_id') or profile['template_id'])
 selected_template_name=str((decision or {}).get('template_name') or plan.get('template_name') or profile['template_name'])
 selected_palette=str((decision or {}).get('palette') or plan.get('palette') or profile['palette'])
 selected_presenter=str((decision or {}).get('presenter') or plan.get('presenter') or profile['presenter'])
 selected_theme=str((decision or {}).get('theme') or profile['theme'])
 host_root=root_run/'digital-human'
 host_map={int(item['shot']):host_root/str(item['job'])/'result.mp4' for item in (decision or {}).get('host_segments',[]) if isinstance(item,dict) and item.get('shot') and item.get('job')}
 if not host_map: host_map={k:host_root/v/'result.mp4' for k,v in profile['host_map'].items()}
 durations=[float(s['seconds'])+float(s.get('pause_after',0)) for s in segs]; starts=[]; cur=0
 for d in durations: starts.append(cur); cur+=d
 outs=[]; frame_root=root_run/'frames'; frame_root.mkdir(parents=True,exist_ok=True); cards=CARD_TEXT[video_id]
 for idx,(shot,duration,seg) in enumerate(zip(shots,durations,segs),1):
  fs=frame_root/f'shot-{idx:02d}'; fs.mkdir(parents=True,exist_ok=True); frames=max(1,round(duration*24))
  binding=(decision['shot_bindings'][idx-1] if decision is not None else {})
  onscreen=binding.get('onscreen') or (cards[idx-1] if idx-1<len(cards) else shot.get('onscreen','')); visual=binding.get('visual') or shot.get('visual',''); label=f'{idx}/{len(shots)}'
  run([str(SEQ),str(fs),row['title'],onscreen,visual,label,selected_theme,str(frames)])
  shot_file=shot_dir/f'shot-{idx:02d}.mp4'; base_cmd=['ffmpeg','-v','error','-y','-framerate','24','-i',str(fs/'frame-%06d.png'),'-t',f'{duration:.3f}']
  host=host_map.get(idx); speech=float(seg['seconds'])
  if host and host.is_file():
   x,y=(720,260) if profile['theme']=='burst' else (720,260)
   fadeout=max(0.12,speech-0.16)
   border='ff8bc2' if profile['theme']=='burst' else 'ffc04a'
   graph=(f'[0:v]format=yuv420p[bg];[1:v]trim=duration={speech:.3f},setpts=PTS-STARTPTS,'
          f'scale=260:347,setsar=1,format=rgba,pad=280:360:10:6:color=black@0,'
          f'drawbox=x=0:y=0:w=279:h=359:color={border}@0.95:t=5,'
          f'fade=t=in:st=0:d=0.14:alpha=1,fade=t=out:st={fadeout:.3f}:d=0.14:alpha=1[host];'
          f'[bg][host]overlay=x={x}:y={y}:eof_action=pass:eval=frame,'
          f'drawbox=x={x}:y={y}:w=280:h=360:color={border}@0.95:t=5:enable=\'between(t,0,{fadeout:.3f})\'[out]')
   cmd=base_cmd+['-i',str(host),'-filter_complex',graph,'-map','[out]']
  else: cmd=base_cmd+['-map','0:v']
  cmd += ['-r','24','-t',f'{duration:.3f}','-c:v','libx264','-preset','veryfast','-crf','18','-pix_fmt','yuv420p',str(shot_file)]
  run(cmd); outs.append(shot_file)
 concat=out/'concat.txt'; concat.write_text(''.join(f"file {shlex.quote(str(x))}\n" for x in outs),encoding='utf-8')
 silent=out/'picture.mp4'; run(['ffmpeg','-v','error','-y','-f','concat','-safe','0','-i',str(concat),'-c','copy',str(silent)])
 output=out/'正式成片-青禾声线-v4.mp4'; audio=tts/'course.wav'; total=sum(durations)
 run(['ffmpeg','-v','error','-y','-i',str(silent),'-i',str(audio),'-map','0:v:0','-map','1:a:0','-t',f'{total:.3f}','-vf','tpad=stop_mode=clone:stop_duration=0.2','-r','24','-c:v','libx264','-preset','veryfast','-crf','18','-pix_fmt','yuv420p','-c:a','aac','-b:a','192k','-movflags','+faststart',str(output)])
 bindings=[]
 for idx, shot in enumerate(shots, 1):
  frame=frame_root/f'shot-{idx:02d}'/'frame-000001.png'
  binding=(decision['shot_bindings'][idx-1] if decision is not None else {})
  bindings.append({'shot':idx,'spoken':str(shot.get('spoken') or ''),'visual':str(binding.get('visual') or shot.get('visual') or ''),'onscreen':str(binding.get('onscreen') or shot.get('onscreen') or ''),'frame':rel(frame),'frame_sha256':hashlib.sha256(frame.read_bytes()).hexdigest()})
 meta={'schema':'beeflow.qinghe-hot-rebuild/4','status':'pass','video_id':video_id,'template_id':selected_template_id,'selected_template_id':selected_template_id,'template_name':selected_template_name,'template_workdir':(decision or {}).get('template_workdir') or plan.get('template_workdir'),'palette':selected_palette,'presenter':selected_presenter,'portrait':(decision or {}).get('portrait') or profile['portrait'],'canvas':{'width':1080,'height':1920,'fps':24},'voice':'qinghe-K','voice_reference':'new external-tts-mlx run','timeline':'narration-first','host_method':'full-sentence LTX A2V with exact speech segment, exact frame count and inner padded frame, transparent fade','watermarks':(decision or {}).get('brand_layers') or ['BeeMedia | 蜂羽映境','青禾'],'shot_label':False,'method_runtime_bound':bool(decision),'agent_decision_sha256':hashlib.sha256(decision_path.read_bytes()).hexdigest() if decision is not None else None,'bindings':bindings,'host_segments':[{'shot':k,'start':starts[k-1],'speech_end':starts[k-1]+float(segs[k-1]['seconds']),'shot_end':starts[k-1]+durations[k-1],'speech_seconds':float(segs[k-1]['seconds']),'pause_after':float(segs[k-1].get('pause_after',0)),'source':rel(v),'inner_frame':'260x347 inside 280x360 padded frame'} for k,v in host_map.items() if v.is_file()],'output':rel(output)}
 (out/'render_manifest.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2)+'\n',encoding='utf-8'); return output,meta
if __name__=='__main__':
 ap=argparse.ArgumentParser(); ap.add_argument('batch'); ap.add_argument('--video',required=True); a=ap.parse_args(); print(render_video(a.batch,a.video)[0])
