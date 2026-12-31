"""Local frame inventory and review receipts. Python 3 + ffmpeg/ffprobe."""
import argparse,csv,hashlib,json,math,subprocess as sp,sys,statistics,html
from pathlib import Path
def sha(f):
 h=hashlib.sha256()
 with f.open('rb') as a:
  for b in iter(lambda:a.read(1048576),b''):h.update(b)
 return h.hexdigest()
def check(ok,why):
 if not ok:raise ValueError(why)
def probe(f):
 data=json.loads(sp.check_output(['ffprobe','-v','error','-protocol_whitelist','file','-show_streams','-show_format','-show_entries','stream=index,codec_type,codec_name,width,height,duration,sample_rate,channels,avg_frame_rate,nb_frames,start_time:format=duration,format_name','-of','json',f]))
 return data['streams']
def ff(f):
 return ['ffmpeg','-nostdin','-v','error','-xerror','-protocol_whitelist','file','-i',str(f)]
def audio(f):
 return sp.check_output(ff(f)+['-map','0:a:0','-c','copy','-f','hash','-hash','sha256','-'],text=True).strip()
def timing(f):
 return hashlib.sha256(sp.check_output(['ffprobe','-v','error','-protocol_whitelist','file','-select_streams','a:0','-show_packets','-show_entries','packet=pts_time,dts_time,duration_time','-of','csv',f])).hexdigest()
def save(p,x):p.write_text(json.dumps(x,indent=2,ensure_ascii=False)+'\n')
def audit(f,d,lock=None,digital_human=False):
 f=f.resolve();check(f.is_file(),'输入须为本地文件')
 streams=probe(f);v=next((z for z in streams if z['codec_type']=='video'),None)
 check(v,'缺少图片或视频流');a=[z for z in streams if z['codec_type']=='audio']
 if lock:check(len(a)==1 and audio(f)==audio(lock) and timing(f)==timing(lock),'指定音轨数据或时间戳不符，或并非单音轨')
 check(not d.exists(),'使用新目录，保留旧审查')
 d.mkdir(parents=True)
 srcsha=sha(f)
 info=json.loads(sp.check_output(['ffprobe','-v','error','-protocol_whitelist','file','-select_streams','v:0','-show_frames','-show_entries','frame=best_effort_timestamp_time,duration_time','-of','json',f]))['frames']
 n=len(info);check(n>0,'无实帧')
 check(v.get('nb_frames') in (None,'N/A',str(n)),'声明帧数与解码不一致')
 ts=[float(z.get('best_effort_timestamp_time',0)) for z in info]
 check(all(math.isfinite(t) for t in ts) and all(y>x for x,y in zip(ts,ts[1:])),'呈现时间缺失或非递增')
 step=statistics.median([y-x for x,y in zip(ts,ts[1:])]) if n>1 else 0
 page=64;w,h=144,192
 # Preserve presentation order and VFR. The thumbnail and metric streams share a decoder.
 vf=f'[0:v:0]split=2[x][y];[x]scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,tile=8x8:nb_frames={page}:padding=1[t];[y]scale=64:64,format=gray[g]'
 cmd=ff(f)+['-filter_complex',vf,'-map','[t]','-fps_mode','passthrough','-q:v','2',str(d/'sheet-%04d.jpg'),'-map','[g]','-fps_mode','passthrough','-f','rawvideo','-pix_fmt','gray','-']
 if a:cmd+=['-map','0:a','-f','null','-']
 prev=None;rows=[]
 with sp.Popen(cmd,stdout=sp.PIPE) as p:
  for i,t in enumerate(ts):
   b=p.stdout.read(4096)
   if len(b)!=4096:break
   delta=sum(abs(x-y) for x,y in zip(b,prev))/4096 if prev else 0
   detail=sum(abs(x-y) for x,y in zip(b[64:],b))/4032
   rows.append([i,t,round(t-ts[0],6),i//page+1,i%page+1,round(sum(b)/4096,2),round(detail,3),round(delta,3),int(prev==b)])
   prev=b
  extra=p.stdout.read();check(p.wait()==0 and not extra and len(rows)==n,'全解码不完整')
 with (d/'frames.csv').open('w',newline='') as out:
  wr=csv.writer(out);wr.writerow('frame,pts,relative_seconds,sheet,cell,luma,vertical_detail,delta,same_thumbnail'.split(','));wr.writerows(rows)
 pages=sorted(d.glob('sheet-*.jpg'));check(len(pages)==math.ceil(n/page),'缺少检查页')
 notes=[];elapsed=ts[-1]-ts[0]+float(info[-1].get('duration_time',step))
 for z in a:
  if 'duration' not in z:notes.append('音轨时长待核')
  elif abs(float(z['duration'])-elapsed)>max(step,.045):notes.append('音画时长差待核')
 if n>1 and not a:notes.append('未带音轨，核对是否预期')
 if any(abs(y-x-step)>.00001 for x,y in zip(ts,ts[1:])):notes.append('帧间隔变化，按实际呈现时间复核')
 check(srcsha==sha(f),'输入在检查期间发生变化')
 report=dict(file=f.name,sha256=srcsha,frames=n,streams=streams,duration=elapsed,audio_hash=audio(f) if a else None,audio_timing=timing(f) if a else None,lock=sha(lock) if lock else None,review=notes,digital_human_required=bool(digital_human),files={p.name:sha(p) for p in pages+[d/'frames.csv']})
 save(d/'audit.json',report)
 save(d/'review.json',dict(sha256=srcsha,windows=[],playback='',listening='',digital_human=[] if digital_human else None,findings=[]))
 body='<meta charset=utf-8><title>逐帧检查</title><style>body{background:#151619;color:#fff;font:16px system-ui;max-width:1160px;margin:auto}img{width:100%}h3{position:sticky;top:0;background:#151619;padding:8px}</style><h1>'+html.escape(f.name)+'</h1><p>每行 8 帧，自左至右。末页多余黑格不计入。缩略图仅定位，需回看原片。<a style="color:skyblue" href="frames.csv">帧号与呈现时间</a></p>'
 for i,p in enumerate(pages):
  j=i*page;k=min(n,j+page)-1
  body+=f'<h3 id="p{i+1}">第 {i+1} 页 · 帧 {j}–{k} · {ts[j]:.3f}–{ts[k]:.3f} 秒</h3><img loading="lazy" src="{p.name}">'
 (d/'index.html').write_text(body)
 print(n,'帧，证据已生成，视觉与听感待复核',d)
def verify(f,d):
 x=json.loads((d/'audit.json').read_text());r=json.loads((d/'review.json').read_text())
 check(x['sha256']==sha(f)==r['sha256'],'版本变化，须重新逐帧复核')
 check(set(x['files'])=={'frames.csv'}|{f'sheet-{j+1:04d}.jpg' for j in range(math.ceil(x['frames']/64))},'证据列表不完整')
 check(isinstance(r['findings'],list) and isinstance(r['windows'],list),'记录格式错误')
 for name,h in x['files'].items():
  check(Path(name).name==name and (d/name).is_file() and sha(d/name)==h,'检查证据缺失或变化')
 pos=0
 for w in r['windows']:
  check(type(w['a'])==type(w['b'])==int and w['a']==pos and pos<w['b']<=x['frames'],'区间遗漏、重叠或越界')
  check(w['state']=='已核' and w['evidence'].strip() and w['note'].strip(),'区间待核或缺证据')
  pos=w['b']
 check(pos==x['frames'],'未覆盖全部帧')
 if x.get('digital_human_required'):
  humans=r.get('digital_human')
  check(isinstance(humans,list) and humans,'含数字人的成片必须逐段填写 digital_human 硬门禁记录')
  previous_end=-1
  required=('a','b','start_seconds','end_seconds','dialogue','source','visual_silent','audio_only','av_lipsync','timing_speed','occlusion','entry_exit','state','evidence')
  for h in humans:
   check(isinstance(h,dict) and all(k in h for k in required),'数字人出镜记录字段不完整')
   check(type(h['a']) is int and type(h['b']) is int and 0<=h['a']<h['b']<=x['frames'],'数字人帧区间越界')
   check(h['a']>=previous_end,'数字人出镜区间重叠或未按时间排序')
   previous_end=h['b']
   check(all(isinstance(h[k],str) and h[k].strip() for k in required if k not in ('a','b')),'数字人出镜记录缺少实际结论或证据')
   for k in ('visual_silent','audio_only','av_lipsync','timing_speed','occlusion','entry_exit'):
    check(h[k] in ('已核','待验','退回'),'数字人字段状态必须是已核、待验或退回')
   check(h['state']=='已核' and all(h[k]=='已核' for k in ('visual_silent','audio_only','av_lipsync','timing_speed','occlusion','entry_exit')),'数字人硬门禁未通过')
 for k in (['playback'] if pos>1 else [])+(['listening'] if x['audio_hash'] else [])+(['exceptions'] if x['review'] else []):
  check(r.get(k,{} ) and isinstance(r[k],dict) and r[k]['state']=='已核' and r[k]['note'].strip(),k+' 待验')
 for issue in r['findings']:check(issue['state']=='已复查' and all(issue.get(k,'').strip() for k in ['time','action','fix','evidence']),'仍有未关闭问题')
 print('证据及记录覆盖完整。审片判断以记录为准，发行权限另核。')
def options(p):
 p.add_argument('file');p.add_argument('--lock-audio');p.add_argument('--digital-human',action='store_true',help='声明成片含数字人，启用逐段口型、速度、遮挡与出入场硬门禁');p.add_argument('--verify',action='store_true')
def cli():
 p=argparse.ArgumentParser();options(p);p.add_argument('--out',required=True,type=Path);a=p.parse_args()
 if a.verify:verify(Path(a.file),a.out)
 else:audit(Path(a.file),a.out,Path(a.lock_audio) if a.lock_audio else None,a.digital_human)
if __name__=='__main__':
 try:cli()
 except (ValueError,OSError,KeyError,TypeError,sp.CalledProcessError) as e:sys.exit(str(e))
