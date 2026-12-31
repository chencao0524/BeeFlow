"""Offline CLI from a project with no agent files. Tiny generated fixtures only."""
import copy
import hashlib
import os
import json
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'ffmpeg / ffprobe')
class Guide(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.external = Path(temp.name).resolve() / 'empty'
        cls.external.mkdir()
        cls.root = cls.external.parent / 'BeeFlow'
        (cls.root / 'scripts').mkdir(parents=True)
        for name in ('beeflow', 'scripts/film.py', 'scripts/film_guide.py', 'scripts/film_qa.py',
                     'scripts/film_previz.py', 'scripts/film_ltx_set.py'):
            shutil.copy2(ROOT/name, cls.root/name)
        template=Path('workspace/templates/film/single.html.in')
        (cls.root/template).parent.mkdir(parents=True)
        shutil.copy2(ROOT/template,cls.root/template)
        cls.batch = cls.root / 'workspace/batches/example'
        cls.batch.mkdir(parents=True)
        (cls.batch / 'shot.txt').write_text('Turn the fan')
        def make(*args):
            sp.run(['ffmpeg', '-nostdin', '-v', 'error', '-f', 'lavfi', '-i',
                    'testsrc2=size=96x64:rate=24:duration=0.375', *args],
                   cwd=cls.batch, timeout=15, check=True)
        make('-frames:v', '1', 'a.png')
        make('-vf', 'negate', '-frames:v', '1', 'b.png')
        make('-vf', 'format=rgba,colorchannelmixer=aa=0.5', '-frames:v', '1', 'layer.png')
        make('-vf', 'format=rgba,colorchannelmixer=aa=1', '-frames:v', '1', 'opaque.png')
        make('-c:v', 'ffv1', 'move.mkv')
        make('-c:v', 'libx264', '-pix_fmt', 'yuv420p', 'fixture.mp4')
        make('-c:v', 'ffv1', '-vf', 'setpts=PTS+gte(N\\,4)', '-fps_mode', 'passthrough', 'gap.mkv')
        make('-f', 'lavfi', '-i', 'anullsrc=d=0.375', '-c:v', 'ffv1', '-c:a', 'pcm_s16le', 'sound.mkv')
        sp.run(['ffmpeg', '-nostdin', '-v', 'error', '-f', 'lavfi', '-i',
                'anullsrc=r=16000:cl=mono:d=0.375', '-c:a', 'pcm_s16le',
                'speech.wav'], cwd=cls.batch, timeout=15, check=True)
        cls.fixture = json.loads((ROOT / 'workspace/templates/film/guide.json').read_text())
        cls.fixture.update(width=96, height=64, frames=9,
                           checks=[dict(frame=3, expect='one moving fan')])
        cls.fixture['inputs'] = {key:dict(path=name) for key,name in
                                  [('prompt','shot.txt'), ('first','a.png'), ('motion','move.mkv')]}

    def setUp(self):
        self.doc = copy.deepcopy(self.fixture)

    def command(self, *args, name='shot.json', bad=False):
        if name == 'shot.json':
            (self.batch / name).write_text(json.dumps(self.doc))
        res = sp.run([str(self.root / 'beeflow'), 'film', 'guide', 'example', name, *args],
                     cwd=self.external, capture_output=True, text=True, timeout=20)
        self.assertEqual(list(self.external.iterdir()), [])
        self.assertEqual(res.returncode!=0, bad, res.stdout+res.stderr)
        self.assertNotIn('Traceback', res.stderr)
        return res.stderr if bad else json.loads(res.stdout)

    def lock(self, name):
        lock = self.command('--lock', name)
        self.assertEqual(lock['sha256'], hashlib.sha256((self.batch/name).read_bytes()).hexdigest())

    def review(self, run, name, *flags, bad=False):
        proc = sp.run([str(self.root/'beeflow'), 'film', 'qa', 'example', run, '--id', name, *flags],
                      cwd=self.external, capture_output=True, text=True, timeout=20)
        self.assertEqual(bool(proc.returncode), bad, proc.stdout+proc.stderr)
        self.assertNotIn('Traceback', proc.stderr)
        self.assertFalse(list(self.external.iterdir()))
        return proc.stderr if bad else proc.stdout

    def test_guide_review_verifies_inputs_and_escapes_cues(self):
        self.doc['checks'][0]['expect']='测试 </script><b>提示</b>'
        self.lock('view.json')
        self.command('--provider','bundle','--run','empty',name='view.json')
        submitted = self.command('--provider','external-ltx-mlx','--mode','first','--run','gpu-job',name='view.json')
        self.assertEqual(submitted['status'], 'submitted')
        jobs = list((self.root/'workspace/.runtime/external-ltx-mlx/jobs').iterdir())
        self.assertEqual(len(jobs), 1)
        request = json.loads((jobs[0]/'request.json').read_text())
        self.assertEqual(request['model_id'], 'ltx-2.5-mlx-q8-fixed')
        self.assertNotIn('model', request)
        self.assertIn('回执',self.review('empty','no','--viewer',bad=True))
        # Exercise a standalone receipt without loading a model.
        root=self.batch/'artifacts/runs/view'
        root.mkdir()
        sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
        plan=self.command(name='view.json')
        plan.update(brief='view.json',brief_sha=sha(self.batch/'view.json'))
        (root/'plan.json').write_text(json.dumps(plan))
        video=root/'result.mp4'
        shutil.copy2(self.batch/'fixture.mp4',video)
        ticket=dict(status='rendered-unreviewed',video=str(video.relative_to(self.batch)),
                    sha256=sha(video),plan_sha=sha(root/'plan.json'),
                    observed=dict(width=96,height=64,count=9,codec='h264',fps='24/1'))
        (root/'receipt.json').write_text(json.dumps(ticket))
        self.review('view','plate','--plate','--viewer')
        base=root/'qa/plate'
        report=json.loads((base/'report.json').read_text())
        self.assertEqual(report['before']['sha256'],sha(self.batch/'move.mkv'))
        html=(base/report['viewer']['page']).read_text()
        self.assertNotIn('</script><b>',html)
        self.assertIn(r'\u003c/script>',html)
        self.assertEqual(len(report['viewer']['images']),2)
        self.assertIn('另一条',self.review('view','same','--against-run','view',bad=True))
        self.review('view','bad-path','--against-run','../empty',bad=True)
        with (self.batch/'view.json').open('a') as f:f.write(' ')
        self.assertIn('清单已变化',self.review('view','changed',bad=True))
        self.assertEqual([d.name for d in (root/'qa').iterdir()],['plate'])

    def test_external_audio_condition_is_kept_in_gpu_request(self):
        self.doc['inputs']['audio'] = {'path': 'speech.wav'}
        self.doc['inputs'].pop('motion')
        self.doc['mode'] = 'first-audio'
        self.lock('audio.json')
        plan = self.command('--provider', 'external-ltx-mlx', '--mode', 'first-audio',
                            name='audio.json')
        self.assertEqual(plan['mode'], 'first-audio')
        self.assertIn('audio', plan['inputs'])
        self.assertEqual(plan['omitted'], [])
        submitted = self.command('--provider', 'external-ltx-mlx', '--mode', 'first-audio',
                                 '--run', 'gpu-audio', name='audio.json')
        self.assertEqual(submitted['status'], 'submitted')
        jobs = list((self.root / 'workspace/.runtime/external-ltx-mlx/jobs').iterdir())
        request = json.loads((jobs[0] / 'request.json').read_text())
        self.assertEqual(set(request['inputs']), {'prompt', 'first', 'audio'})
        self.assertEqual(request['inputs']['audio']['path'],
                         'workspace/batches/example/speech.wav')
        shutil.rmtree(jobs[0])

    def test_set_checks_all_shots_before_execution(self):
        self.lock('variants.json')
        group = {'schema': 'beeflow.guide-set/1', 'cases': [
            {'id': 'A', 'brief': 'variants.json', 'mode': 'first'},
            {'id': 'B', 'brief': 'variants.json', 'mode': 'motion-first'}]}
        def plan(*args, fail=False):
            (self.batch/'set.json').write_text(json.dumps(group))
            proc = sp.run([str(self.root/'beeflow'), 'film', 'guide-set', 'example',
                           'set.json', *args], cwd=self.external, capture_output=True,
                          text=True, timeout=25)
            self.assertEqual(bool(proc.returncode), fail, proc.stdout+proc.stderr)
            self.assertNotIn('Traceback', proc.stderr)
            self.assertFalse(list(self.external.iterdir()))
            return proc.stderr if fail else json.loads(proc.stdout)
        p = plan()
        self.assertEqual(list(p), ['A', 'B'])
        self.assertTrue(all(not d['online'] for d in p.values()))
        self.assertNotIn('motion', p['A']['inputs'])
        self.assertEqual(p['B']['inputs']['motion']['count'], 9)
        dest = self.batch/'artifacts/runs'
        self.assertFalse((dest/'xx').exists())
        group['cases'][1]['id'] = 'a'
        self.assertIn('重复', plan('--run', 'xx', fail=True))
        group['cases'][1]['id'] = 'B'
        group['cases'][1]['brief'] = '../shot.json'
        self.assertIn('相对路径', plan('--run', 'xx', fail=True))
        group['cases'][1]['brief'] = 'variants.json'
        group['cases'][1]['command'] = 'unsupported'
        self.assertIn('只填', plan('--run', 'xx', fail=True))
        del group['cases'][1]['command']
        (dest/'xx-B').mkdir(parents=True)
        self.assertIn('已存在', plan('--run', 'xx', fail=True))
        self.assertFalse((dest/'xx').exists())
        self.assertFalse((dest/'xx-A').exists())
        self.assertFalse(list((dest/'xx-B').iterdir()))

    def test_real_set_driver_with_disposable_sampler(self):
        # Use a temporary stand-in only for the giant checkpoint and sampler.
        # The offline CLI, plans, subprocess, worker, probes and receipts are real.
        (self.batch/'docs').mkdir(exist_ok=True)
        self.lock('docs/镜头01.json')
        cases = ROOT/'workspace/templates/film/guide-set.json'
        shutil.copy2(cases, self.batch/'pair.json')
        fake = self.root/'scripts/film_ltx.py'
        fake.write_text("""
import json, os, shutil, subprocess, sys
from pathlib import Path
from hashlib import sha256
from film_guide import save, digest
assert sys.flags.isolated and os.getenv("HF_HUB_OFFLINE") == "1"
class Weights:
    def __init__(self, key):
        assert key == "transformer-distilled"
        self.used = set()
        self.n = 0
def text_input(p, folder):
    assert p.read_text() == 'Turn the fan'
    with (Path.cwd() / 'encodes').open('a') as f:
        f.write('1')
    return None, dict(sha256=digest(p))
def drive(path, cached):
    dest = path.parent
    model = cached('transformer-distilled')
    assert not model.used
    model.used.add('weight')
    model.n += 1
    plan = json.loads(path.read_text())
    assert model.n == (1 if plan['mode'] == 'first' else 2)
    out = dest/'result.mp4'
    shutil.copyfile('fixture.mp4', out)
    rgb = subprocess.check_output(['ffmpeg','-v','error','-nostdin','-i', str(out),
                                  '-f','rawvideo','-pix_fmt','rgb24','pipe:1'])
    size = 96*64*3
    frames = [sha256(rgb[i:i+size]).hexdigest() for i in range(0,len(rgb),size)]
    save(dest/'local.json',dict(source=dict(sha256=digest(Path('shot.txt'))),
         engine=plan['engine'],seed=plan['seed'],online=False))
    save(dest/'observed.json',dict(decodedBeforeEncode=frames,sha256=digest(out)))
    if model.n == 2 and plan['series'] == 'changed':
        path.write_text(path.read_text()+' ')
""")
        def start(prefix):
            return sp.run([str(self.root/'beeflow'), 'film', 'guide-set', 'example',
                           'pair.json', '--run', prefix],
                          env=dict(os.environ, BEEFLOW_LTX_PYTHON=sys.executable),
                          cwd=self.external, capture_output=True, text=True, timeout=45)
        proc = start('both')
        self.assertEqual(proc.returncode, 0, proc.stdout+proc.stderr)
        self.assertEqual((self.batch/'encodes').read_text(),'1')
        runs = self.batch/'artifacts/runs'
        summary = json.loads(proc.stdout)
        self.assertEqual(summary, json.loads((runs/'both/receipt.json').read_text()))
        self.assertEqual(summary['status'],'rendered-unreviewed')
        self.assertFalse(summary['online'])
        self.assertEqual([r['run'] for r in summary['cases']], ['both-first','both-motion'])
        for i, entry in enumerate(summary['cases']):
            path = runs/entry['run']/'receipt.json'
            result = json.loads(path.read_text())
            self.assertEqual(entry['receipt_sha'],hashlib.sha256(path.read_bytes()).hexdigest())
            self.assertIs(result['model_load'], i==0)
            self.assertEqual(result['review'], 'pending')
            self.assertEqual(result['observed']['count'], 9)
            self.assertEqual(result['set_sha'], summary['set_sha'])
        self.assertNotEqual(start('both').returncode,0)
        self.assertEqual((self.batch/'encodes').read_text(),'1')
        self.review('both-motion','pair','--against-run','both-first','--viewer')
        base=runs/'both-motion/qa/pair'
        report=json.loads((base/'report.json').read_text())
        self.assertEqual(report['guide']['changes'],['mode','motion'])
        self.assertEqual(report['shot']['timing'],[dict(offset=3,action='one moving fan')])
        self.assertIn('没有使用动作片',self.review('both-first','absent','--plate',bad=True))
        orig=runs/'both-first/receipt.json'
        self.assertEqual(hashlib.sha256(orig.read_bytes()).hexdigest(),summary['cases'][0]['receipt_sha'])
        with (runs/'both-first/result.mp4').open('ab') as f:f.write(b'changed')
        self.assertIn('输出与回执不符',self.review('both-motion','changed-video','--against-run','both-first',bad=True))
        with orig.open('a') as f:f.write(' ')
        self.assertIn('对照组与单条回执不符',self.review('both-motion','changed-ticket','--against-run','both-first',bad=True))
        self.assertFalse((base.parent/'changed-video').exists())
        self.assertFalse((base.parent/'changed-ticket').exists())
        proc = start('changed')
        self.assertNotEqual(proc.returncode,0)
        self.assertIn('中途停止',proc.stderr)
        self.assertTrue((runs/'changed-first/receipt.json').exists())
        self.assertIn('渲染中计划有变化',(runs/'changed-motion/local.log').read_text())
        self.assertFalse((runs/'changed-motion/receipt.json').exists())
        self.assertFalse((runs/'changed/receipt.json').exists())
        self.assertFalse(list(self.external.iterdir()))

    def test_compare_two_modes_and_exclusive_run(self):
        self.lock('compare.json')
        self.assertIn('File exists', self.command('--lock', 'compare.json', bad=True))
        guided = self.command(name='compare.json')
        first = self.command('--mode', 'first', name='compare.json')
        self.assertEqual(guided['inputs']['motion']['count'], 9)
        self.assertEqual(guided['inputs']['first'], first['inputs']['first'])
        self.assertFalse(guided['online'])
        self.assertEqual(first['omitted'], ['motion'])
        self.assertNotIn('motion', first['inputs'])
        self.assertNotIn('last', guided['inputs'])
        self.assertIn('缺少 last', self.command('--mode','first-last',name='compare.json',bad=True))
        opt = ('--provider','bundle','--run','frozen')
        self.assertEqual(self.command(*opt,name='compare.json')['status'],'manifest-only')
        dest = self.batch / 'artifacts/runs/frozen'
        plan = (dest/'plan.json').read_bytes()
        self.command(*opt, name='compare.json', bad=True)
        self.assertEqual(plan,(dest/'plan.json').read_bytes())
        self.assertEqual(sorted(x.name for x in dest.iterdir()),['plan.json','receipt.json'])

    def test_optional_tail_is_explicit(self):
        self.doc['mode'] = 'motion-first-last'
        self.doc['inputs']['last'] = {'path':'b.png'}
        self.lock('end.json')
        self.assertEqual(len(self.command(name='end.json')['inputs']),4)
        self.assertEqual(self.command('--mode','first-last',name='end.json')['omitted'],['motion'])
        self.assertEqual(self.command('--mode','motion-first',name='end.json')['omitted'],['last'])

    def test_transparent_input_requires_compositing(self):
        self.doc['inputs']['first']['path']='layer.png'
        self.assertIn('透明',self.command('--lock','translucent.json',bad=True))
        self.doc['inputs']['first']['path']='opaque.png'
        self.lock('opaque.json')

    def test_blender_is_optional_for_planning(self):
        test=self.batch/'scene.blend'
        test.write_bytes(b'not opened in a dry run')
        res=sp.run([str(self.root/'beeflow'),'film','previz','example','scene.blend',
                    '--start','7','--frames','9'],check=True,capture_output=True,cwd=self.external)
        self.assertEqual(json.loads(res.stdout)['start'],7)
        self.assertEqual(test.read_bytes(),b'not opened in a dry run')
        self.assertFalse(list(self.external.iterdir()))

    def test_local_scene_if_installed(self):
        exe=os.environ.get('BEEFLOW_BLENDER','/Applications/Blender.app/Contents/MacOS/Blender')
        if not Path(exe).is_file():
            self.skipTest('requires Blender for this integration fixture')
        shot=self.batch/'studio.blend'
        setup="""import bpy
s=bpy.context.scene
s.frame_start=5
s.frame_end=13
s.render.fps=24
s.render.resolution_x=96
s.render.resolution_y=64
s.cycles.use_denoising=False
obj=bpy.data.objects['Cube']
for f in range(5,14):
    obj.location.x=(f-9)*0.25
    obj.keyframe_insert(data_path='location',frame=f)
    s.camera.data.shift_x=.01*(f-5)
    s.camera.data.keyframe_insert(data_path='shift_x',frame=f)
bpy.ops.wm.save_as_mainfile(filepath=%r)
from mathutils import Vector
s.camera.location += s.camera.matrix_world.to_quaternion() @ Vector((.12,0,0))
bpy.ops.wm.save_as_mainfile(filepath=%r)
for f in range(5,14):
    s.camera.data.shift_y = .027 if f==9 else 0.
    s.camera.data.keyframe_insert(data_path='shift_y', frame=f)
bpy.ops.wm.save_as_mainfile(filepath=%r)""" % tuple(str(self.batch/name) for name in
                                                  ('studio.blend','moved.blend','drift.blend'))
        sp.run([exe,'--background','--factory-startup','--offline-mode','--disable-autoexec',
                '--python-exit-code','3','--python-expr',setup],capture_output=True,check=True,timeout=45)
        domain=hashlib.sha256(shot.read_bytes()).hexdigest()
        cmd=[str(self.root/'beeflow'),'film','previz','example','studio.blend',
             '--start','5','--frames','9','--width','96','--height','64','--samples','1',
             '--first-scale','2','--first-samples','2','--run','test-render']
        res=sp.run(cmd,cwd=self.external,check=True,capture_output=True,timeout=60)
        receipt=json.loads(res.stdout)
        self.assertEqual(receipt['observed']['count'],9)
        self.assertEqual(domain,hashlib.sha256(shot.read_bytes()).hexdigest())
        run=self.batch/'artifacts/runs/test-render'
        shots=json.loads((run/'camera.json').read_text())['frames']
        self.assertEqual([s['frame'] for s in shots],list(range(5,14)))
        self.assertAlmostEqual(shots[-1]['shift'][0],.08,5)
        self.assertIn('sensor',shots[0])
        self.assertIn('aperture',shots[0])
        self.doc['inputs']['first']={'path':receipt['first']['path']}
        self.doc['inputs']['motion']={'path':receipt['file']}
        self.lock('studio.json')
        self.assertEqual(self.command(name='studio.json')['inputs']['first']['width'],192)
        def compare(label, *args):
            return sp.run([str(self.root/'beeflow'),'film','camera-check','example',
                           'test-render',label,*args],cwd=self.external,timeout=10,capture_output=True,text=True)
        for label in ('moved','drift'):
            alternate=list(cmd)
            alternate[4]=label+'.blend'
            alternate[-1]=label
            sp.run(alternate,check=True,cwd=self.external,capture_output=True,timeout=60)
        self.assertEqual(compare('moved').returncode,1)
        ok=compare('moved','--right','.12')
        self.assertEqual(ok.returncode,0,ok.stdout+ok.stderr)
        self.assertEqual(json.loads(ok.stdout)['differences'],{})
        bad=compare('drift','--right','.12')
        self.assertEqual(bad.returncode,1)
        delta=json.loads(bad.stdout)['differences']
        self.assertEqual(list(delta),['shift_y'])
        self.assertEqual(delta['shift_y']['first'],9)
        self.assertEqual(delta['shift_y']['count'],1)
        self.assertAlmostEqual(delta['shift_y']['actual'],.027,6)
        self.assertIn('有限数值', compare('moved','--right','NaN').stderr)
        camera=run.parent/'moved/camera.json'
        camera.write_text(camera.read_text()+' ')
        self.assertIn('有变动',compare('moved','--right','.12').stderr)
        self.assertFalse(list(self.external.iterdir()))

    def test_invalid_clock_audio_size_and_checks(self):
        cases = (('sound.mkv',{},'静音'), ('gap.mkv',{},'时间戳'), ('move.mkv',{'frames':17},'帧数或帧率'),
                 ('move.mkv',{'fps':25},'帧数或帧率'), ('move.mkv',{'height':32},'宽高比'),
                 ('move.mkv',{'width':95},'32'), ('move.mkv',{'seed':True},'种子'),
                 ('move.mkv',{'checks':[dict(frame=9,expect='look')]},'越界'),
                 ('move.mkv',{'checks':[dict(frame=0,expect='look')]},'中间'))
        for clip,changes,needle in cases:
            with self.subTest(clip=clip,changes=changes):
                self.doc = copy.deepcopy(self.fixture)
                self.doc.update(changes)
                self.doc['inputs']['motion']['path'] = clip
                self.assertIn(needle,self.command('--lock','invalid.json',bad=True))
                self.assertFalse((self.batch/'invalid.json').exists())

    def test_refuse_mismatched_or_unsafe_files_and_provider(self):
        self.doc['inputs']['prompt']['sha256'] = '0'*64
        for args in ((), ('--lock','no.json')):
            self.assertIn('不符' if args else '变化',self.command(*args,bad=True))
        (self.batch/'link').symlink_to(self.batch/'shot.txt')
        for path in ('link','../file','https://example.invalid','/tmp/shot'):
            self.doc['inputs']['prompt'] = {'path':path}
            self.command('--lock','no.json',bad=True)
        self.doc = copy.deepcopy(self.fixture)
        self.command('--provider','remote',bad=True)
        self.doc['provider']='remote'
        self.assertIn('未知字段',self.command('--lock','no.json',bad=True))
        self.command('--lock','no.json','--run','no',bad=True)
        self.assertFalse((self.batch/'no.json').exists())


if __name__ == '__main__':
    unittest.main()
