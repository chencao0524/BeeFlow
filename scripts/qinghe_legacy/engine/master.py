"""Lossless video remux, AAC from our all-local stems, meter actual file and decode validation copies."""
import subprocess as sp, numpy as np,os,json,sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from paths import runtime_path, load_story, relative_to_root
import hashlib
def launch(argv):
    j=sp.run(argv,capture_output=True,text=True)
    if j.returncode:
        print(j.stderr[-450:])
        raise RuntimeError(j.returncode)
    return j
def stats(p):
    j=launch(['ffmpeg','-i',str(p),'-map','0:a:0','-af','loudnorm=I=-16:TP=-1.5:LRA=10:print_format=json','-f','null','-']).stderr
    return json.loads(j[j.rfind('{'):j.rfind('}')+1])
def dump(path,data):
    Path(path).write_text(json.dumps(data,indent=1,ensure_ascii=False))
import before
before.run(True)
stories=load_story()
def render(k):
    opt=os.environ.get('MASTER','master1')
    key=stories[k-1]['key']
    tl=json.loads(runtime_path('work','live',f'timeline{k}.json').read_text())
    source=runtime_path('work',os.environ.get('RENDER','play1'),key,'0000-%04d.mp4'%tl['n'])
    audio=runtime_path('work',os.environ.get('MIX','sound1'),str(k),'mix.wav')
    dst=runtime_path('output',opt);dst.mkdir(parents=True,exist_ok=True)
    out=dst/(key+'.mp4')
    assert not out.exists() and source.exists() and audio.exists()
    before=stats(audio)
    gain=round(min(-16.1-float(before['input_i']),-2.44-float(before['input_tp'])),2)
    launch(['ffmpeg','-v','error','-n','-i',str(source),'-i',str(audio),'-map','0:v:0','-map','1:a:0','-c:v','copy','-af',f'volume={gain}dB','-ar','48000','-ac','2','-c:a','aac','-b:a','256k','-map_metadata','-1','-movflags','+faststart',str(out)])
    after=stats(out)
    d=json.loads(launch(['ffprobe','-v','error','-show_format','-show_streams','-of','json',str(out)]).stdout)
    v,a=d['streams']
    assert v['codec_name']=='h264' and v['width']==1080 and v['height']==1920 and v['avg_frame_rate']=='24/1' and v['pix_fmt']=='yuv420p'
    assert a['codec_name']=='aac' and a['sample_rate']=='48000' and a['channels']==2
    assert v['color_space']=='bt709'
    assert int(v['nb_frames'])==tl['n']
    assert max(abs(float(u['duration'])-tl['duration']) for u in [v,a])<.023
    assert max(abs(float(u['start_time'])) for u in [v,a])<.0001
    assert float(after['input_tp'])< -1.45 and -16.6<=float(after['input_i'])<-15.6
    assert out.read_bytes()[:8192].find(b'moov')>=0
    qa=runtime_path('qa',opt)
    qa.mkdir(parents=True,exist_ok=True)
    launch(['ffmpeg','-v','error','-xerror','-i',str(out),'-map','a','-acodec','pcm_s24le',str(qa/f'm{k}.wav')])
    rec=dict(key=key,file=str(out),video_input=str(source),audio_input=str(audio),bytes=out.stat().st_size,sha256=hashlib.sha256(out.read_bytes()).hexdigest(),input=before,gain=gain,meter=after,ffprobe=d)
    dump(qa/f'summary{k}.json',rec)
    print(k,key,tl['duration'],tl['n'],rec['bytes'],after['input_i'],after['input_tp'],flush=True)
if __name__=='__main__':
    with ThreadPoolExecutor(max_workers=2)as pool:list(pool.map(render,[int(v) for v in sys.argv[1:]] or range(1,10)))
