"""Offline smoke tests. Generates only synthetic pictures and silence."""
import tempfile,json,subprocess as sp
from pathlib import Path
from audit import audit,verify,save,sha
def reject(fn,msg):
 try:fn()
 except ValueError as e:
  assert msg in str(e),str(e)
  print('预期拦截',e);return
 raise AssertionError(msg)
with tempfile.TemporaryDirectory() as work:
 root=Path(work);f=root/'v.mp4';d=root/'receipt'
 sp.run(['ffmpeg','-v','error','-f','lavfi','-i','testsrc2=s=160x96:r=24:d=3','-f','lavfi','-i','anullsrc=d=3','-vf',"select=not(eq(n\\,24))",'-fps_mode','vfr','-c:v','libx264','-c:a','aac',f],check=True)
 audit(f,d,f);report=json.loads((d/'audit.json').read_text())
 assert report['frames']==71 and report['review']
 reject(lambda:audit(f,d),'新目录')
 reject(lambda:verify(f,d),'未覆盖')
 p=d/'review.json';r=json.loads(p.read_text())
 w=dict(a=0,b=71,state='已核',note='测试桩',evidence='sheets 1-2')
 r.update(windows=[dict(w,a=1)])
 save(p,r);reject(lambda:verify(f,d),'区间')
 r['windows']=[w];save(p,r);reject(lambda:verify(f,d),'playback')
 for k in ['playback','exceptions','listening']:r[k]=dict(state='已核',note='测试桩')
 save(p,r);verify(f,d)
 other=root/'muted.mp4'
 sp.run(['ffmpeg','-v','error','-i',f,'-an','-c:v','copy',other],check=True)
 reject(lambda:audit(other,root/'bad',f),'音轨')
 reject(lambda:verify(other,d),'版本变化')
 (d/'sheet-0002.jpg').write_bytes(b'')
 reject(lambda:verify(f,d),'证据缺失')
 d2=root/'digital-human'
 audit(f,d2,digital_human=True)
 r2=json.loads((d2/'review.json').read_text())
 for k in ['playback','listening','exceptions']:r2[k]=dict(state='已核',note='测试桩')
 r2['windows']=[dict(a=0,b=71,state='已核',note='测试桩',evidence='sheets 1-2')]
 r2['digital_human']=[dict(a=0,b=71,start_seconds='0',end_seconds='3',dialogue='测试台词',source='synthetic',visual_silent='待验',audio_only='已核',av_lipsync='已核',timing_speed='已核',occlusion='已核',entry_exit='已核',state='待验',evidence='synthetic')]
 save(d2/'review.json',r2);reject(lambda:verify(f,d2),'数字人硬门禁')
 for k in ['visual_silent','audio_only','av_lipsync','timing_speed','occlusion','entry_exit']:r2['digital_human'][0][k]='已核'
 r2['digital_human'][0]['state']='已核';save(d2/'review.json',r2);verify(f,d2)
 print('自检通过')
