"""Local-only cases for the visual-reference-study record checker."""
import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

path = Path(__file__).resolve().parents[1] / 'workspace/docs/film-library/visual-reference-study/scripts/check.py'
spec = importlib.util.spec_from_file_location('reference_check', path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class Study(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.batch = Path(directory.name).resolve() / 'demo'
        self.index = self.batch / 'docs/视觉研究.json'
        self.index.parent.mkdir(parents=True)
        self.row = dict(type='花',query='花开',url='https://example.org/video/42',author='作者',
                        published='昨天',metrics={'评':'1万'},rating='未显示',choice='动作可辨',
                        pts=[0,0.04],windows=[[0,0.04],[1.2,1.24]],coverage='仅此两窗',
                        observed='从花蕊向外',hypothesis='先开一朵',shot='05',test='待验')
        self.data = dict(platform='测试',time='本地',scope='离线材料',types=['花'],rows=[self.row])

    def details(self, tested=False):
        self.index.write_text(json.dumps(self.data), encoding='utf-8')
        return module.check(self.index, tested)

    def test_proof_and_scope(self):
        self.assertFalse(self.details())
        self.assertTrue(self.details(True))
        self.row.update(proof='frame.jpg',test='待验：试片未出')
        (self.batch/'frame.jpg').write_bytes(b'x')
        self.assertTrue(self.details(True))
        self.row.update(test='花蕊先亮，外围次第展开')
        self.assertFalse(self.details(True))
        self.data['types'].append('鱼')
        self.assertIn('未覆盖 鱼', self.details(True))

    def test_reject_missing_or_escaped_proof(self):
        p = self.batch.parent/'external.jpg'
        p.write_bytes(b'test')
        (self.batch/'escape').symlink_to(p)
        (self.batch/'empty.jpg').touch()
        for proof in ('../external.jpg', 'escape', 'missing', 'empty.jpg', '', None, str(p)):
            self.row.update(test='小样复核',proof=proof)
            self.assertTrue(self.details(True), proof)

    def test_timestamp_sanity(self):
        for invalid in ([0,0],[1,.9],[-1,0],[True,2],None,'012',[0,float('nan')],[0,float('inf')]):
            self.row.update(windows=[[0,.04],invalid])
            self.assertTrue(self.details())
        self.row.update(windows=[[.08,.12]])
        self.assertTrue(self.details())

    def test_bad_input_without_traceback(self):
        for key, invalid in [('url','file:///tmp/clip'),('type',[]),('metrics',[]),('url','http://[bad')]:
            bak = self.row[key]
            self.row[key] = invalid
            self.assertTrue(self.details())
            self.row[key] = bak
        for value in (None, {}, [], {'types':[]}, {'types':['花'],'rows':[None]}):
            self.data = value
            self.assertTrue(self.details())

    def test_report_escapes_text_and_excludes_external_media(self):
        self.data.update(title='<script>untrusted</script>', related={'隐藏': '../outside.md'})
        self.row.update(preview='https://example.org/not-local.jpg', title='<b>外部标题</b>')
        self.assertFalse(self.details())
        command = [sys.executable, str(path.with_name('report.py')), str(self.index)]
        subprocess.run(command, capture_output=True, check=True)
        report = self.index.with_name('拆片.html')
        text = report.read_text(encoding='utf-8')
        self.assertIn('&lt;script&gt;untrusted', text)
        self.assertIn('&lt;b&gt;外部标题', text)
        self.assertNotIn('not-local', text)
        self.assertNotIn('../outside', text)
        self.assertIn('2 个窗口　4 格', text)
        self.assertNotEqual(subprocess.run(command, capture_output=True).returncode, 0)
        self.assertEqual(text, report.read_text(encoding='utf-8'))

    def test_report_requires_evidence_in_tested_mode(self):
        self.assertFalse(self.details())
        command = [sys.executable, str(path.with_name('report.py')), str(self.index), '--tested']
        self.assertNotEqual(subprocess.run(command,capture_output=True).returncode,0)
        self.assertFalse(self.index.with_name('拆片.html').exists())
        self.row.update(test='花苞立住后再亮',proof='image.jpg',preview='image.jpg')
        (self.batch/'image.jpg').write_bytes(b'test')
        self.assertFalse(self.details(True))
        subprocess.run(command,capture_output=True,check=True)
        self.assertIn('src="../image.jpg"',self.index.with_name('拆片.html').read_text(encoding='utf-8'))

    @unittest.skipUnless(shutil.which('node'), '缺少 Node.js')
    def test_window_flags_timestamp_gaps_and_restores_player(self):
        # A continuous callback count can hide a missed presentation time.
        script = path.with_name('window.js').read_text(encoding='utf-8')
        script += r"""
const assert=require('node:assert/strict')
const document={hidden:false,createElement(){return {getContext(){return {
  drawImage(){},fillRect(){},fillText(){}}},toDataURL(){return 'test'}}}}
class HTMLVideoElement {
 constructor(){
  Object.assign(this,{videoWidth:720,videoHeight:1280,duration:8,currentTime:0,
    loop:true,muted:false,paused:true,playbackRate:1})
 }
 requestVideoFrameCallback(cb){
  const i=this.idx++
  queueMicrotask(()=>cb(0,{mediaTime:this.seq[i],presentedFrames:this.counts[i]}))
  return i+1
 }
 pause(){this.paused=true}
 async play(){this.paused=false}
 addEventListener(){}
 removeEventListener(){}
 cancelVideoFrameCallback(){}
}
;(async()=>{
 let v=new HTMLVideoElement()
 for(const [ts,ds,bs,fs,ok] of [
  [[0,.016667,.033333,.066667],[1,2,3,4],[],[3],false],
  [[0,.016667,.033333,.05],[1,2,4,5],[2],[],false],
  [[0,.016667,.033333,.05],[1,2,3,4],[],[],true]
 ]){
  Object.assign(v,{seq:ts,counts:ds,idx:0})
  let r=await studyWindow(v,0,4,2,.2)
  assert.equal(r.rate,.2)
  assert.equal(r.completeWindow,ok)
  assert.deepEqual(r.timeFlags,fs)
  assert.deepEqual(r.breaks,bs)
  assert.deepEqual([v.paused,v.muted,v.loop,v.playbackRate,v.currentTime],[true,false,true,1,0])
 }
 await assert.rejects(studyWindow(v,0,4,2,0))
 v.play=async()=>{throw Error("blocked")}
 v.idx=0
 await assert.rejects(studyWindow(v,0,4,2,.2),/blocked/)
 assert.deepEqual([v.paused,v.muted,v.loop,v.playbackRate,v.currentTime],[true,false,true,1,0])
})().catch(e=>{console.error(e);process.exitCode=1})
"""
        run = subprocess.run(['node', '-e', script], capture_output=True, text=True, timeout=12)
        self.assertEqual(run.returncode, 0, run.stderr)
