import json
import os
import plistlib
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from test_requests import worker,client
from test_douyin import ROOT,load

links=load('link_module','services/douyin_links.py')
short='https://v.douyin.com/abc123/'
key='1234567890123456789'
long='https://www.douyin.com/video/'+key

class Links(unittest.TestCase):
    def test_restricted(self):
        for url in ['http://v.douyin.com/aaaa/','https://v.douyin.com@localhost/abcd/',
                    'https://v.douyin.com/../abcd','https://www.douyin.com:443/video/'+key,
                    'https://other.test/video/'+key]:
            with self.assertRaises(ValueError):
                links.canonical(url)
        self.assertEqual(links.canonical(short+'?signed=123'),short)
        for data in [dict(operation='upload',links=[short]),dict(operation='resolve',links=[short],cmd='x'),
                     dict(operation='public',links=[short]*6),dict(operation='text-check',links=[long,short])]:
            self.assertFalse(links.validate(dict(data,request='x')))

    def test_redirect(self):
        with patch.object(links,'get',return_value=('redirect','https://www.iesdouyin.com/share/video/'+key+'/?private=1')):
            self.assertEqual(links.resolve(short),(key,'video'))
        with patch.object(links,'get',return_value=('redirect','https://other.test/')) as call:
            self.assertIsNone(links.resolve(short)[0])
            self.assertEqual(call.call_count,1)

    def test_public(self):
        with patch.object(links,'get',side_effect=[('html','<title>抖音</title>'),('html','<title>作品名</title>')]):
            self.assertEqual(links.metadata(key,'video',worker.clean)['title'],'作品名')
        with patch.object(links,'get',return_value=('html','<title>安全验证</title>')) as call:
            self.assertEqual(links.metadata(key,'video',worker.clean)['state'],'verification')
            self.assertEqual(call.call_count,1)

    def test_probe(self):
        payload={'ok':True,'data':{'err_no':0,'data':{'high_quality_text':'SECRET'}}}
        def invoke(*args):
            self.assertEqual(args,('video','text','--video-id',key))
            return subprocess.CompletedProcess([],0,json.dumps(payload),'')
        with patch.dict(worker.base,invoke=invoke):
            result=links.execute(dict(operation='text-check',links=[long]),b'k',worker.base,worker.clean)
            self.assertNotIn('SECRET',json.dumps(result))
            self.assertEqual(result['links'][0]['text_status'],'nonempty')

    def test_upgrade_and_real_subprocess(self):
        with tempfile.TemporaryDirectory() as tmp:
            home=Path(tmp).resolve()
            install=home/'Library/Application Support/BeeFlow/douyin/query'
            install.mkdir(parents=True)
            out=home/worker.REL
            out.mkdir(parents=True)
            shutil.copyfile(ROOT/'services/douyin.py',install/'douyin.py')
            old=install/'douyin_request.py'
            old.write_text('old')
            def ctl(op,*args):
                if op=='kickstart':
                    subprocess.run(['/usr/bin/python3','-I','-B',str(old),str(home)],
                                   env=dict(HOME=str(home),PATH='/usr/bin:/bin'),check=True)
                return 0
            prev=os.umask(0o077)
            self.addCleanup(os.umask,prev)
            with patch.multiple(client,INSTALL=install,PLIST=home/'test.plist',OUT=out,ctl=ctl):
                client.PLIST.write_bytes(plistlib.dumps(client.spec()))
                with patch.object(client,'request',side_effect=RuntimeError('failed')):
                    with self.assertRaises(RuntimeError):
                        client.upgrade()
                self.assertEqual(old.read_text(),'old')
                self.assertFalse((install/'douyin_links.py').exists())
                client.upgrade()
                report=client.request(0,'resolve',[long])
                self.assertNotIn(key,json.dumps(report))
                self.assertEqual(list(client.history()),[])
                self.assertFalse((out/'pending.json').exists())
                tag=report['links'][0]['tag']
                matched=client.match_links(report,dict(rows=[dict(tag=tag,matched=False)]))
                self.assertEqual(matched[0]['position'],1)
                self.assertFalse(matched[0]['matched'])

class SupplementalTitles(unittest.TestCase):
    def test_title_does_not_change_match_or_leak_id(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(worker,'STATE',Path(tmp).resolve()):
            def fake(kind,count,until):
                return dict(ItemIds=[int(key)],Items=[],HasMore=False)
            with patch.dict(worker.links,metadata=lambda *args:{'state':'title','title':'示例标题'}):
                a=worker.collect(9,b'k',fake,worker.supplement)
            with patch.dict(worker.links,metadata=lambda *args:self.fail('重复请求')):
                b=worker.collect(9,b'k',fake,worker.supplement)
            self.assertEqual(a['matched'],0)
            self.assertTrue(b['rows'][0]['public']['cached'])
            self.assertNotIn(key,json.dumps(b))
            self.assertNotIn(key,next((worker.STATE/'title-cache').glob('*.json')).read_text())
            with patch.object(client,'OUT',Path(tmp)),patch.object(client,'history',return_value=[]):
                self.assertEqual(next(client.named_rows(a))['name_source'],'公开页标题')
                (client.OUT/'aliases.json').write_text(json.dumps({a['rows'][0]['tag']:'已核对'}))
                x=next(client.named_rows(b))
                self.assertEqual(x['display_name'],'已核对')
                self.assertFalse(x['matched'])

    def test_no_automatic_text_or_download(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(worker,'STATE',Path(tmp).resolve()):
            rows={str(int(key)+n):dict(tag=str(n),matched=False) for n in range(7)}
            with patch.dict(worker.links,metadata=lambda *args:{'state':'verification'}):
                worker.supplement(rows)
            self.assertEqual([r['public']['state'] for r in rows.values()],['verification']+['deferred']*6)

    def test_web_unavailable(self):
        def fake(kind,count,until):
            return dict(ItemIds=[int(key)],Items=[],HasMore=False)
        def error(rows):
            raise OSError()
        r=worker.collect(9,b'k',fake,error)
        self.assertEqual(r['rows'][0]['public']['state'],'supplement_unavailable')
        self.assertTrue(r['complete'])

class BrowserTitles(unittest.TestCase):
    def test_browser_fields(self):
        data=dict(state='title',title='示例 '+key,date='2026-12-03 21:24',metrics=['1.3万','624',key,None])
        with patch.object(subprocess,'run',return_value=subprocess.CompletedProcess([],0,json.dumps(data))):
            result=worker.render(key)
        self.assertNotIn(key,json.dumps(result))
        self.assertEqual(result['display_metrics'],dict(likes='1.3万',comments='624'))
        self.assertEqual(result['source'],'browser')

    def test_retry_after_browser_offline(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(worker,'STATE',Path(tmp).resolve()),patch.dict(
                worker.links,metadata=lambda *args:dict(state='no_metadata')),patch.object(worker,'render') as render:
            rows={key:dict(tag='abc',matched=False)}
            render.side_effect=[dict(state='browser_unavailable'),dict(state='title',source='browser',title='示例')]
            for _ in range(3):
                worker.supplement(rows)
            self.assertEqual(render.call_count,2)
            self.assertTrue(rows[key]['public']['cached'])
            self.assertFalse(rows[key]['matched'])
