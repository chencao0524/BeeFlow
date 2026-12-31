#!/usr/bin/env python3
"""Rebuild the PM lecture after the host PM TTS worker has produced audio.

This script only prepares/submits A2V jobs and assembles local FFmpeg output.
The actual PM video generation remains in external-ltx-mlx on the host.
"""
from __future__ import annotations
import argparse, hashlib, json, math, shutil, subprocess as sp, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BATCH = ROOT / 'workspace/batches/20261230-multi-lecture-02'
RUN = BATCH / 'artifacts/runs/pm-chalk-13-new-doc-pm-v1'
TTS = BATCH / 'artifacts/runs/pm-chalk-12-new-doc-v1/pm-tts-output'
SLIDES = BATCH / 'artifacts/runs/pm-chalk-11/content-driven-19b/slides'
PORTRAIT = BATCH / 'artifacts/source/pm-portrait.png'
FF = '/opt/homebrew/bin/ffmpeg'
FFPROBE = '/opt/homebrew/bin/ffprobe'
SLOTS = {1: 20261291, 15: 20261295, 19: 20261299}
PROMPTS = {
    1: 'A continuous locked medium close-up of the same elegant hand-painted 2D animated adult woman teacher in a bright cobalt blue broadcast studio. Her eyes remain open with a calm alert gaze centered on the lens. She explains a lesson in Mandarin in sync with the supplied voice. Natural gentle lip movement, subtle cheek and jaw movement, one small nod and relaxed breathing. Consistent face and proportions, high dark bun, warm peach complexion, ivory pearl earrings, white tailored blazer, high collar, tiny navy open-book brooch with golden trim. No text, no captions, no hands in view, no scene change, no camera movement, no drama. She warmly opens the lesson and welcomes the class with a small eyebrow lift.',
    15: 'A continuous locked medium close-up of the same elegant hand-painted 2D animated adult woman teacher in a bright cobalt blue broadcast studio. Her eyes remain open with a calm alert gaze centered on the lens. She speaks the supplied Mandarin voice at a normal natural classroom speaking pace, with clear active lip shapes matching the voice continuously and promptly. Keep the mouth movement and jaw movement responsive to every phrase, with natural breathing and brief eye blinks. Do not use slow motion, frozen poses, delayed mouth movement, or long facial holds while the voice continues. One small nod and a gentle confident expression. Consistent face and proportions, high dark bun, warm peach complexion, ivory pearl earrings, white tailored blazer, high collar, tiny navy open-book brooch with golden trim. No text, no captions, no hands in view, no scene change, no camera movement, no drama.',
    19: 'A continuous locked medium close-up of the same elegant hand-painted 2D animated adult woman teacher in a bright cobalt blue broadcast studio. Her eyes remain open with a calm alert gaze centered on the lens. She speaks the supplied Mandarin voice at a normal natural classroom speaking pace, with clear active lip shapes matching the voice continuously and promptly. Keep the mouth movement and jaw movement responsive to every phrase, with natural breathing and brief eye blinks. Do not use slow motion, frozen poses, delayed mouth movement, or long facial holds while the voice continues. One small nod and a gentle confident smile near the closing words. Consistent face and proportions, high dark bun, warm peach complexion, ivory pearl earrings, white tailored blazer, high collar, tiny navy open-book brooch with golden trim. No text, no captions, no hands in view, no scene change, no camera movement, no drama.'
}

def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
    return h.hexdigest()
def run(cmd):
    print(' '.join(map(str,cmd)),flush=True); sp.run([str(x) for x in cmd],check=True)
def rel(p): return str(Path(p).resolve().relative_to(ROOT))
def atomic(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True); tmp=path.with_name('.'+path.name+'.tmp'); tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n'); tmp.replace(path)
def read_manifest():
    p=TTS/'manifest.json'
    if not p.is_file(): raise SystemExit('等待 PM TTS 输出：'+rel(p))
    m=json.loads(p.read_text(encoding='utf-8'))
    if not (TTS/'course.m4a').is_file(): raise SystemExit('PM TTS course.m4a 尚未完成')
    if len(m.get('segments',[])) != 19: raise SystemExit('PM TTS 段数不是 19')
    return m

def make_audio_clips(m):
    auddir=RUN/'a2v-audio'; auddir.mkdir(parents=True,exist_ok=True)
    for page in SLOTS:
        src=TTS/'segments'/f'{page:02d}.wav'; dst=auddir/f'pm-{page:02d}.wav'
        if not src.is_file(): raise SystemExit('缺少旁白段 '+rel(src))
        run([FF,'-y','-v','error','-i',src,'-t','6.0','-ar','24000','-ac','1','-c:a','pcm_s24le',dst])
    return auddir

def submit_jobs(m, auddir):
    queue_root=ROOT/'workspace/.runtime/external-ltx-mlx/jobs'; queue_root.mkdir(parents=True,exist_ok=True)
    outroot=RUN/'pm-jobs'; outroot.mkdir(parents=True,exist_ok=True)
    for page in SLOTS:
        job_id=f'pm-chalk-13-pm-{page:02d}'
        q=queue_root/job_id; output=outroot/f'pm-{page:02d}'; output.mkdir(parents=True,exist_ok=True)
        receipt=q/'receipt.json'
        if receipt.is_file(): continue
        if q.exists() and (q/'request.json').is_file(): continue
        q.mkdir(parents=True,exist_ok=False)
        prompt=outroot/f'pm-{page:02d}.txt'; prompt.write_text(PROMPTS[page]+'\n',encoding='utf-8')
        audio=auddir/f'pm-{page:02d}.wav'
        def item(p): return {'path':rel(p),'sha256':sha(p)}
        req={'schema':'beeflow.external-ltx-mlx/1','job_id':job_id,'provider':'external-ltx-mlx','model_id':'ltx-2.5-mlx-q8-fixed','inputs':{'prompt':item(prompt),'first':item(PORTRAIT),'audio':item(audio)},'output_dir':rel(output),'params':{'width':768,'height':768,'frames':145,'frame_rate':24,'seed':SLOTS[page]},'notes':f'PM 数字人第 {page} 页，使用新文稿对应旁白前 6 秒'}
        atomic(q/'request.json',req); print('submitted',job_id)

def wait_jobs(timeout):
    if timeout<=0: return False
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        missing=[]
        for page in SLOTS:
            q=ROOT/'workspace/.runtime/external-ltx-mlx/jobs'/f'pm-chalk-13-pm-{page:02d}'
            rec=q/'receipt.json'
            if not rec.is_file(): missing.append(page); continue
            data=json.loads(rec.read_text())
            if data.get('status')!='done': raise SystemExit('A2V 失败：'+str(data))
        if not missing: return True
        time.sleep(2)
    return False

def build_video(m):
    out=RUN/'video-build'; segdir=out/'segments'; segdir.mkdir(parents=True,exist_ok=True)
    timeline=[]; cursor=0
    for i,row in enumerate(m['segments'],1):
        frames=max(1,round(float(row['seconds'])*24)); pause=round(float(row.get('pause_after',0))*24)
        timeline.append({'page':i,'start_frame':cursor,'content_frames':frames,'pause_after_frames':pause,'end_frame':cursor+frames+pause,'seconds':row['seconds'],'text':row['text']}); cursor += frames+pause
    atomic(out/'timeline.json',{'fps':24,'duration_frames':cursor,'duration_seconds':cursor/24,'segments':timeline,'source_tts':rel(TTS/'manifest.json')})
    for row in timeline:
        i=row['page']; base=segdir/f'{i:02d}-base.mp4'; n=row['content_frames']+row['pause_after_frames']
        run([FF,'-y','-v','error','-loop','1','-i',SLIDES/f'p{i:02d}.png','-frames:v',n,'-vf','format=yuv420p','-r','24','-c:v','libx264','-preset','veryfast','-crf','16','-pix_fmt','yuv420p','-movflags','+faststart',base])
        final=segdir/f'{i:02d}.mp4'
        if i not in SLOTS: shutil.copy2(base,final); continue
        clip=RUN/'pm-jobs'/f'pm-{i:02d}'/'result.mp4'; s=544 if i in (1,15,19) else 300; x=1226 if s==544 else 1500; y=266 if s==544 else 700
        filt=(f"[1:v]trim=duration=6,setpts=PTS-STARTPTS,scale={s}:{s}:force_original_aspect_ratio=increase,crop={s}:{s},format=rgba,"
              f"geq=r='r(X\\,Y)':g='g(X\\,Y)':b='b(X\\,Y)':a='if(lte((X-{s}/2)*(X-{s}/2)+(Y-{s}/2)*(Y-{s}/2)\\,({s}/2)*({s}/2))\\,255\\,0)',fade=t=in:st=0:d=0.25:alpha=1,fade=t=out:st=5.5:d=0.5:alpha=1[pm];"
              f"[pm]split=2[m][r];[r]geq=r='150':g='180':b='170':a='if(lte((X-{s}/2)*(X-{s}/2)+(Y-{s}/2)*(Y-{s}/2)\\,({s}/2)*({s}/2))\\,if(gte((X-{s}/2)*(X-{s}/2)+(Y-{s}/2)*(Y-{s}/2)\\,({s}/2-4)*({s}/2-4))\\,220\\,0)\\,0)'[ring];"
              f"[0:v][m]overlay=x={x}:y={y}:eof_action=pass:repeatlast=0:enable='between(t,0,6)'[bg];[bg][ring]overlay=x={x}:y={y}:eof_action=pass:repeatlast=0:enable='between(t,0,6)',format=yuv420p[v]")
        run([FF,'-y','-v','error','-i',base,'-i',clip,'-filter_complex',filt,'-map','[v]','-an','-c:v','libx264','-preset','veryfast','-crf','16','-pix_fmt','yuv420p','-r','24','-movflags','+faststart',final])
    txt=out/'segments.txt'; txt.write_text(''.join(f"file '{(segdir/f'{r['page']:02d}.mp4').as_posix()}'\n" for r in timeline))
    slides=out/'slides.mp4'; run([FF,'-y','-v','error','-f','concat','-safe','0','-i',txt,'-c','copy','-movflags','+faststart',slides])
    release=BATCH/'artifacts/delivery/媒体与传播基础说课'; release.mkdir(parents=True,exist_ok=True); final=release/'媒体与传播基础说课-粉笔板书-新文稿-PM同步版-v1.mp4'
    run([FF,'-y','-v','error','-i',slides,'-i',TTS/'course.m4a','-map','0:v:0','-map','1:a:0','-c:v','copy','-c:a','copy','-shortest','-movflags','+faststart',final])
    data={'video':rel(final),'sha256':sha(final),'audio':rel(TTS/'course.m4a'),'audio_sha256':sha(TTS/'course.m4a'),'timeline':rel(out/'timeline.json'),'pm_pages':sorted(SLOTS),'pptx':rel(BATCH/'artifacts/delivery/媒体与传播基础说课/媒体与传播基础说课-粉笔板书-新文稿重制版-v1.pptx'),'duration_seconds':cursor/24}
    atomic(out/'manifest.json',data); print(json.dumps(data,ensure_ascii=False,indent=2))

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--wait-seconds',type=int,default=0); ap.add_argument('--build',action='store_true'); a=ap.parse_args(); m=read_manifest(); aud=make_audio_clips(m); submit_jobs(m,aud); ready=wait_jobs(a.wait_seconds); print('A2V ready=',ready); 
    if a.build:
        if not ready: raise SystemExit('A2V 尚未全部完成，先等待 worker 回执')
        build_video(m)
if __name__=='__main__': main()
