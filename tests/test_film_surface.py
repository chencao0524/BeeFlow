"""Object passes are exact ID colors, never luminance or a chroma key."""
import json
import hashlib
from pathlib import Path
import shutil
import subprocess as sp
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'requires FFmpeg')
class Surface(unittest.TestCase):
    w, h, n = 16, 12, 9

    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        base = Path(temp.name).resolve()
        cls.empty = base/'no-config'
        cls.empty.mkdir()
        cls.root = base/'BeeFlow'
        (cls.root/'scripts').mkdir(parents=True)
        for rel in ('beeflow','scripts/film.py','scripts/film_guide.py','scripts/film_surface.py'):
            shutil.copy2(ROOT/rel, cls.root/rel)
        cls.batch = cls.root/'workspace/batches/small'
        cls.batch.mkdir(parents=True)
        w,h,n = cls.w,cls.h,cls.n
        def clip(name, data, rate='24', fmt='bgr0'):
            sp.run(['ffmpeg','-v','error','-nostdin','-f','rawvideo','-s',f'{w}x{h}',
                    '-r',rate,'-pix_fmt','rgb24','-i','pipe:0','-an','-c:v','ffv1',
                    '-pix_fmt',fmt,str(cls.batch/name)],input=data,timeout=15,check=True)
        def gen(fn):
            return b''.join(bytes(fn(i,x,y)) for i in range(n) for y in range(h) for x in range(w))
        def ident(i,x,y):
            if y==0:return (0,255,0)
            if i==0:return (0,0,0)
            if x==15:return (255,1,0)  # mixed ID at the border
            if i<=x<i+7 and 2<=y<=8 and not (x==i+2 and y==4):return (255,0,0)
            return (0,0,255)
        cls.base = gen(lambda i,x,y: (x,y,i))
        cls.overlay = gen(lambda i,x,y: (255-x,222-y,222-i))
        cls.matte = gen(ident)
        clip('original.mkv', cls.base)
        clip('candidate.mkv', cls.overlay)
        clip('surface.mkv',cls.matte)
        clip('short.mkv',cls.matte[:-w*h*3])
        clip('slow.mkv',cls.matte,'12')
        clip('ambiguous.mkv',gen(lambda i,x,y:(255,1,1)))
        clip('open.mkv',gen(lambda i,x,y:(255,0,0)))
        clip('yuv.mkv',cls.matte,fmt='yuv420p')
        sp.run(['ffmpeg','-v','error','-nostdin','-i',str(cls.batch/'surface.mkv'),
                '-c:v','libx264','-crf','21','-pix_fmt','yuv420p',str(cls.batch/'lossy.mp4')],
               timeout=15,check=True)

    def call(self,*extra,mask='surface.mkv',bad=False):
        proc=sp.run([str(self.root/'beeflow'),'film','surface','small','original.mkv',
                    'candidate.mkv',mask,*extra],capture_output=True,text=True,cwd=self.empty,timeout=15)
        self.assertEqual(proc.returncode!=0,bad,proc.stderr)
        self.assertFalse(list(self.empty.iterdir()))
        self.assertNotIn('Traceback',proc.stderr)
        return proc.stderr if bad else json.loads(proc.stdout)

    def test_real_round_trip(self):
        run='paint'
        folder=self.batch/'artifacts/runs'/run
        plan=self.call()
        self.assertFalse(folder.exists())
        self.assertFalse(plan['online'])
        result=self.call('--run',run)
        self.assertEqual(result['outside'],0)
        self.assertEqual(result['observed']['count'],self.n)
        self.assertGreater(result['changed'],0)
        self.assertEqual(result['frames_sha'],hashlib.sha256((folder/'pixels.json').read_bytes()).hexdigest())
        file=self.batch/result['file']
        def read():
            return sp.check_output(['ffmpeg','-v','error','-i',str(file),'-an',
                '-fps_mode','passthrough','-pix_fmt','rgb24','-f','rawvideo','pipe:1'])
        bits=read()
        self.assertEqual(len(bits),len(self.base))
        # Brute force independent Chebyshev distances including a hole, the blank
        # frame and a moving shape that comes up against the right image edge.
        def index(i,x,y):return ((i*self.h+y)*self.w+x)*3
        def inside(i,x,y):
            if not (0<=x<self.w and 0<=y<self.h):return False
            t=index(i,x,y)
            return self.matte[t:t+3]==bytes([255,0,0])
        for i in range(self.n):
            for y in range(self.h):
                for x in range(self.w):
                    n=sum(all(inside(i,tx,ty)for tx in range(x-r,x+r+1)for ty in range(y-r,y+r+1))
                          for r in [1,2,3])
                    for j in range(index(i,x,y),index(i,x,y)+3):
                        self.assertEqual(bits[j],(self.overlay[j]*n+self.base[j]*(3-n)+1)//3)
        self.call('--run',run,bad=True)
        self.assertEqual(bits,read())

    def test_pure_selection(self):
        result=self.call('--run','green','--rim','0','--feather','0','--channel','green')
        self.assertEqual(result['changed'],self.w*self.n)
        self.assertIn('未选中',self.call('--run','mixed',mask='ambiguous.mkv',bad=True))
        self.assertIn('全开',self.call('--run','all',mask='open.mkv',bad=True))
        for key in ['mixed','all']:
            self.assertFalse((self.batch/'artifacts/runs'/key/'receipt.json').exists())

    def test_mismatched_inputs_are_not_fitted(self):
        for name,why in [('slow.mkv','帧率'),('short.mkv','帧数'),('yuv.mkv','RGB'),('lossy.mp4','无损'),
                         ('original.mkv','单独'),('../x.mkv','相对路径')]:
            with self.subTest(mask=name):
                self.assertIn(why,self.call('--run','bad',mask=name,bad=True))
        self.assertIn('边缘',self.call('--feather','-1',bad=True))
        self.assertFalse((self.batch/'artifacts/runs/bad').exists())


if __name__=='__main__':
    unittest.main()
