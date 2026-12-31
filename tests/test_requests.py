import json
import importlib.util
import os
from pathlib import Path
import plistlib
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from test_douyin import load

worker=load('on_demand_worker','services/douyin_request.py')
client=load('on_demand_client','scripts/douyin-on-demand.py')

def page(keys,matched,more,cursor):
    return dict(ItemIds=keys,Items=[{'ItemInfo':{'BaseInfo':{'Id':k,'ItemTitle':'title https://example.org/SECRET','OpenUserId':'ACCOUNT'},
                            'StatisticsInfo':{'DiggCountI64':0}}} for k in matched],
                            HasMore=more,Cursor=cursor)

class RequestTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name).resolve()
        self.out=self.root/'out'
        self.out.mkdir()
        self.state=self.root/'state'
        self.state.mkdir()

    def test_pagination_and_privacy(self):
        pages=iter([page([11111111],[],True,1700000000000000),
                    page([11111111,22222222],[22222222],False,0)])
        report=worker.collect(0,b'k',lambda *a:next(pages))
        self.assertTrue(report['complete'])
        self.assertEqual(report['total'],2)
        self.assertEqual(report['matched'],1)
        self.assertEqual(report['rows'][1]['metrics']['DiggCountI64'],0)
        for value in ['11111111','22222222','SECRET','ACCOUNT']:
            self.assertNotIn(value,json.dumps(report))
        other=worker.collect(2,b'k',lambda *a:page([22222222,11111111],[11111111],True,0))
        self.assertEqual(other['stop'],'count')
        diff=client.compare(report,other)
        self.assertEqual(len(diff['补回详情']),1)
        self.assertEqual(len(diff['本轮缺失']),1)

    def test_cursor_guard(self):
        r=worker.collect(0,b'k',lambda k,n,t:page([12],[],True,t))
        self.assertFalse(r['complete'])
        self.assertEqual(r['stop'],'invalid_cursor')

    def test_reject(self):
        path=self.out/'pending.json'
        for invalid in [dict(count=-1),dict(count=1001),dict(count=True),dict(count=1,command='login'),dict(count=5,request='../outside')]:
            path.write_text(json.dumps({'request':'a'*32,**invalid}))
            path.chmod(0o600)
            with self.assertRaises(worker.Failure):
                worker.read_request(self.out)
        path.unlink()
        path.symlink_to(self.root/'outside')
        with self.assertRaises(OSError):
            worker.read_request(self.out)

    def test_end_to_end(self):
        def launch(operation,*args):
            if operation=='kickstart':
                worker.process(self.out)
            return 0
        def fetch(kind,count,end):
            self.assertEqual(kind,'favorites')
            self.assertEqual(count,9)
            return page([1,2],[1],False,0)
        old=os.umask(0o077)
        self.addCleanup(os.umask,old)
        with patch.object(worker,'STATE',self.state),patch.object(client,'OUT',self.out),patch.object(client,'ctl',side_effect=launch),patch.dict(worker.base,query=fetch):
            r=client.request(9)
            self.assertEqual(r['state'],'ok')
            self.assertEqual(next(client.history()),r)
            self.assertFalse((self.out/'pending.json').exists())
            with patch.dict(worker.base,query=lambda *a:(_ for _ in ()).throw(worker.Failure('AUTH_REQUIRED'))):
                with self.assertRaisesRegex(RuntimeError,'AUTH_REQUIRED'):
                    client.request(9)
            self.assertFalse((self.out/'pending.json').exists())
            self.assertEqual(client.request(9)['rows'],r['rows'])

    def test_installer(self):
        active=[]
        def control(op,*args):
            if op=='print':
                return 0 if active else 1
            if op=='bootstrap':
                active.append(True)
            if op=='bootout':
                active.clear()
            return 0
        with patch.multiple(client,INSTALL=self.state/'query',PLIST=self.root/'job.plist'),patch.object(client,'ctl',side_effect=control):
            with patch.object(client,'request',side_effect=RuntimeError('failed')):
                with self.assertRaises(RuntimeError):
                    client.install()
            self.assertFalse(client.INSTALL.exists())
            self.assertFalse(client.PLIST.exists())
            with patch.object(client,'request',return_value={'state':'ok','total':9,'matched':6}):
                client.install()
            self.assertEqual(plistlib.loads(client.PLIST.read_bytes()),client.spec())
            subprocess.run(['/usr/bin/plutil','-lint',str(client.PLIST)],check=True)
            client.uninstall()
            self.assertFalse(active)

    def test_isolated_worker_process(self):
        # Exercise the installed file layout, isolated interpreter and CLI protocol in a disposable home.
        import shutil
        from test_douyin import ROOT
        run=self.state/'query'
        run.mkdir()
        for file in client.FILES:
            shutil.copyfile(ROOT/'services'/file,run/file)
        home=self.root/'home'
        cli=home/'.local/bin/douyin-open-cli'
        cli.parent.mkdir(parents=True)
        (home/'Library/Application Support/BeeFlow/douyin').mkdir(parents=True)
        cli.write_text("""#!/usr/bin/python3
import json,sys
assert sys.argv[1:5]==['user','favorites','--count','9']
print(json.dumps({'ok':True,'data':{'err_no':0,'data':{'ItemIds':[11111,22222],'Items':[], 'HasMore':False}}}))
""")
        cli.chmod(0o700)
        out=self.root/worker.REL
        out.mkdir(parents=True)
        pending=out/'pending.json'
        pending.write_text(json.dumps(dict(request='b'*32,count=9)))
        pending.chmod(0o600)
        subprocess.run(['/usr/bin/python3','-I','-B',str(run/'douyin_request.py'),str(self.root)],
                       env=dict(HOME=str(home),PATH='/usr/bin:/bin'),check=True)
        r=json.loads((out/('b'*32+'.json')).read_text())
        self.assertEqual((r['total'],r['matched'],r['state']),(2,0,'ok'))
        self.assertNotIn('11111',json.dumps(r))

class ShareLink(unittest.TestCase):
    def test_mapping(self):
        m=load('share','scripts/douyin-link.py')
        key='1234567890123456789'
        r=worker.collect(1,b'k',lambda *args:page([int(key)],[],False,0))
        self.assertEqual(m.identify(key,b'k',r)['position'],1)
        self.assertIsNone(m.identify(key,b'wrong',r)['position'])
        self.assertEqual(m.resolve('https://www.iesdouyin.com/share/video/'+key+'/?x=y'),(key,'video'))
        with self.assertRaises(ValueError):
            m.resolve('https://v.douyin.com.example.org/share/video/'+key)
