import importlib.util
import json
from pathlib import Path
import plistlib
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]

def load(name,path):
    spec=importlib.util.spec_from_file_location(name,ROOT/path)
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

w=load('worker','services/douyin.py')
s=load('manager','scripts/douyin-service.py')

def page(kind,count,end):
    if kind=='videos':
        return dict(AwemeList=[],ItemIds=[],HasMore=False)
    row=dict(ItemInfo=dict(BaseInfo=dict(Id=0,GroupId=93456543,Desc='private-text'),
                           ShareInfo=dict(Url='https://private.invalid/'),
                           StatisticsInfo=dict(CollectCount=4)))
    return dict(ItemIds=[12345678,22345678,32345678][:count],Items=[] if count==1 else [row],HasMore=count<3)

class Test(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name).resolve()
        self.out=self.root/w.REL
        self.state=self.root/'private'
        self.start(patch.object(w,'STATE',self.state))
        self.start(patch.object(w,'invoke',return_value=subprocess.CompletedProcess([],0,b'cli 1.0.12',b'')))
        self.query=self.start(patch.object(w,'query',side_effect=page))

    def start(self,mock):
        x=mock.start()
        self.addCleanup(mock.stop)
        return x

    def read(self,name='latest'):
        return json.loads((self.out/(name+'.json')).read_text())

    def test_sync(self):
        w.sync(self.root,'diagnose')
        r=self.read()
        self.assertEqual(r['favorites']['unmatched_ids'],3)
        self.assertEqual(r['favorites']['Id']['zero'],1)
        self.assertEqual(r['comparison'][0]['details'],0)
        self.assertTrue(r['comparison'][0]['has_more'])
        self.assertEqual(r['comparison'][1]['identical_share_urls'],1)
        self.assertEqual(r['comparison'][1]['identical_texts'],1)
        w.sync(self.root,'scheduled')
        self.assertEqual(self.read()['seen_total'],{'favorites':3})
        self.assertEqual(len(list(self.out.glob('20*.json'))),2)
        for f in list(self.out.glob('*.json'))+[self.state/'history.sqlite']:
            for token in (b'private-text',b'private.invalid',b'93456543',b'12345678'):
                self.assertNotIn(token,f.read_bytes())
        shutil.copy(ROOT/'beeflow',self.root)
        for view in ('status','favorites','videos','insights','diagnosis'):
            result=subprocess.check_output([sys.executable,str(self.root/'beeflow'),'douyin','cli',view])
            self.assertNotIn(b'private-text',result)

    def test_failure(self):
        w.sync(self.root,'once')
        old=self.read()
        for reason in ('timeout','AUTH_REQUIRED','RATE_LIMITED'):
            self.query.side_effect=w.Failure(reason)
            with self.assertRaises(w.Failure):
                w.sync(self.root,'once')
            self.assertEqual(self.read(),old)
            self.assertEqual(self.read('status')['reason'],reason)
            calls=self.query.call_count
            w.sync(self.root,'scheduled')
            self.assertEqual(calls,self.query.call_count)
        self.query.side_effect=page
        w.sync(self.root,'once')
        self.assertEqual(self.read('status')['state'],'ok')

    def test_matched(self):
        p=page('favorites',5,0)
        p['Items'][0]['ItemInfo']['BaseInfo'].update(Id=12345678,GroupId=12345678)
        self.assertEqual(w.info(p)['matched_ids'],1)

    def test_install(self):
        job=plistlib.loads(plistlib.dumps(s.spec(30)))
        self.assertEqual(job['StartInterval'],1800)
        self.assertEqual(job['ProgramArguments'][1],'-I')
        self.assertNotIn('EnvironmentVariables',job)
        self.assertNotIn(str(ROOT/'services'),job['ProgramArguments'][2])

    def test_install_rollback(self):
        with patch.multiple(s,STATE=self.state,WORKER=self.state/'worker.py',PLIST=self.root/'job.plist',
                            STATUS=self.root/'status.json'),patch.object(s,'ctl',return_value=1),patch.object(s,'run',return_value=1):
            with self.assertRaises(SystemExit):
                s.install(30)
            self.assertFalse(s.WORKER.exists())
            self.assertFalse(s.PLIST.exists())

    def test_symlink(self):
        self.out.parent.mkdir(parents=True)
        self.out.symlink_to(self.root)
        with self.assertRaises(w.Failure):
            w.sync(self.root,'once')
        self.query.assert_not_called()

class Lifecycle(unittest.TestCase):
    def test_background(self):
        for ok in (False,True):
            with tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp).resolve()
                loaded=[]
                def launch(action,*args):
                    if action=='print':
                        return 0 if loaded else 1
                    if action=='bootstrap':
                        loaded.append(1)
                        s.STATUS.write_text(json.dumps({'mode':'scheduled','state':'ok' if ok else 'failed'}))
                    elif action=='bootout':
                        loaded.clear()
                    return 0
                with patch.multiple(s,STATE=root/'state',WORKER=root/'state/worker.py',PLIST=root/'job.plist',
                                    STATUS=root/'status.json'),patch.object(s,'ctl',side_effect=launch),patch.object(s,'run',return_value=0),patch.object(s.time,'sleep'):
                    s.STATUS.write_text('{}')
                    if ok:
                        s.install(30)
                        self.assertTrue(loaded)
                        self.assertEqual(s.WORKER.read_bytes(),(ROOT/'services/douyin.py').read_bytes())
                        s.uninstall()
                    else:
                        with self.assertRaises(SystemExit):
                            s.install(30)
                    self.assertFalse(loaded)
                    self.assertFalse(s.WORKER.exists())
                    self.assertFalse(s.PLIST.exists())

    def test_api_contract(self):
        for code,response,reason in [
            (1,{'ok':False,'error':{'code':'AUTH_REQUIRED'}},'AUTH_REQUIRED'),
            (0,{'ok':True,'data':{'err_no':1}},'api_error'),
            (0,{'ok':True,'data':{'err_no':0,'data':{}}},'unexpected_schema')]:
            with patch.object(w,'invoke',return_value=subprocess.CompletedProcess([],code,json.dumps(response),'')):
                with self.assertRaisesRegex(w.Failure,reason):
                    w.query('favorites',5,9000)

    def test_cli_protocol(self):
        calls=[]
        def fake(*args):
            calls.append(args)
            if args==('--version',):
                return subprocess.CompletedProcess([],0,b'1.0.12',b'')
            body=page('videos' if args[0]=='video' else 'favorites',int(args[3]),int(args[5]))
            response={'ok':True,'data':{'err_no':0,'data':body}}
            return subprocess.CompletedProcess([],0,json.dumps(response).encode(),b'')
        with patch.object(w,'invoke',side_effect=fake):
            w.collect(True)
        self.assertEqual([c[:2] for c in calls[1:]],[('user','favorites'),('video','list'),('user','favorites'),('user','favorites')])
        self.assertEqual([c[3] for c in calls[1:]],['5','5','1','2'])
        self.assertEqual(int(calls[1][-1])//1000,int(calls[2][-1]))
        self.assertEqual(calls[1][-1],calls[4][-1])

class CoverageRegression(unittest.TestCase):
    def test_nested_base_info(self):
        coverage = load('coverage_check','scripts/douyin-coverage.py')
        p = page('favorites',5,0)
        item = p['Items'][0]['ItemInfo']
        item['BaseInfo'].update(Id='12345678',GroupId=12345678)
        item['Id']=98765
        result = coverage.compare([p,page('favorites',1,0)])
        for key in ('Id','GroupId'):
            self.assertEqual(result[key]['first_matches'],1)
            self.assertEqual(result[key]['combined_matches'],1)
        self.assertEqual(result['pages'][1]['matched_id'],0)

class Selection(unittest.TestCase):
    def setUp(self):
        self.m=load('selection','scripts/douyin-sample.py')
        self.end=1797900000000000

    def test_recovery(self):
        def fetch(kind,count,t):
            p=page('favorites',5,0)
            if count==5:
                p['Items'][0]['ItemInfo']['BaseInfo']['Id']=22345678
                return p
            idx=self.end-t
            key=p['ItemIds'][idx]
            p.update(ItemIds=[key],Cursor=t-1,HasMore=idx<2)
            p['Items'][0]['ItemInfo']['BaseInfo']['Id']=key
            if not idx:
                p['Items']=[]
            return p
        report,rows=self.m.compare(fetch,self.end)
        self.assertEqual((report['single_page_ids'],report['recovered'],len(rows)),(3,1,2))
        self.assertNotIn('12345678',json.dumps(report))
        self.assertNotIn('private',json.dumps(report))

    def test_stuck(self):
        report,rows=self.m.compare(lambda k,n,t:dict(page(k,n,t),Cursor=t),self.end)
        self.assertEqual(report['stop'],'cursor_not_advancing_or_wrong_unit')
        self.assertEqual(len(report['pages']),1)
        self.assertFalse(rows)

    def test_sample(self):
        row=page('favorites',5,0)['Items'][0]['ItemInfo']
        row['BaseInfo']['Desc']='hello https://private.invalid/?key=secret'
        s=self.m.sample(row)
        self.assertNotIn('private',json.dumps(s))
        self.assertNotIn('93456543',json.dumps(s))
        self.assertEqual(s['metrics']['CollectCount'],4)
        self.assertIsNone(s['metrics']['ShareCountI64'])

    def test_ambiguous(self):
        p=page('favorites',5,0)
        p['Items'][0]['ItemInfo']['BaseInfo'].update(Id=12345678,GroupId=22345678)
        self.assertEqual(list(self.m.matched(p,{'12345678','22345678'})),[])

class Analysis(unittest.TestCase):
    def test_evidence(self):
        analysis=load('analysis','scripts/douyin-analysis.py')
        row=dict(text={'ItemTitle':'如何用3步完成？','Caption':'如何用3步完成？'},
                 sample='S-123456789abc',sampled_at='test',metrics={'DiggCountI64':0})
        with self.assertRaises(ValueError):
            analysis.analyze(row)
        row['use']='internal_analysis_only'
        result=analysis.analyze(row)
        self.assertEqual(result['distinct_texts'],1)
        self.assertEqual(result['signals'],['提问','数字'])
        self.assertEqual(result['metrics']['点赞'],0)
        self.assertIsNone(result['metrics']['收藏'])
        self.assertNotIn('如何用',json.dumps(result,ensure_ascii=False))

class SampleEvidence(unittest.TestCase):
    def test_caption_and_description(self):
        analysis=load('analysis','scripts/douyin-analysis.py')
        row=dict(sample='S-123456789abc',sampled_at='test',metrics={},use='internal_analysis_only',
                 text={'ItemTitle':'如何选题？','Caption':'#技术 #创意','Desc':'如何选题？ #技术 #创意'})
        result=analysis.analyze(row)
        self.assertEqual((result['distinct_texts'],result['hashtags']),(1,2))
        row['text']={'Caption':'#技术'}
        self.assertFalse(analysis.analyze(row)['signals'])

    def test_probe_status_only(self):
        module=load('selection','scripts/douyin-sample.py')
        for payload,expected in [
            ({'error':{'code':'AUTH_REQUIRED'}},'auth_required'),
            ({'data':{'err_no':1,'err_msg':'item_id not available'}},'item_unavailable'),
            ({'data':{'err_no':2,'err_msg':'private'}},'api_error'),
            ({'ok':True,'data':{'err_no':0,'data':{'high_quality_text':'private'}}},'nonempty')]:
            with patch.dict(module.worker,invoke=lambda *a:subprocess.CompletedProcess([],0,json.dumps(payload),'')):
                self.assertEqual(module.probe('123'),expected)

class MissingDetails(unittest.TestCase):
    def test_missing_diagnostic(self):
        m=load('missing','scripts/douyin-missing.py')
        def response(ids,rows,more):
            body=dict(ItemIds=ids,Items=rows,HasMore=more,FilterReason={},Cursor=1797900000000000-ids[0])
            return m.inspect(dict(ok=True,data=dict(err_no=0,log_id='private-request-ref',data=body)),0)
        row={'ItemInfo':{'BaseInfo':{'Id':2,'Desc':'private-text'}}}
        pages=iter([response([1,2,3],[row],False),response([1],[],True),
                    response([2],[row],True),response([3],[],False)])
        report,refs=m.run(lambda *args: next(pages),1797900000000000)
        self.assertTrue(report['same_ids'])
        self.assertEqual(report['missing_both'],2)
        self.assertEqual([r['state'] for r in report['requests']],
                         ['partial_items','ids_without_items','complete','ids_without_items'])
        self.assertNotIn('private',json.dumps(report))
        self.assertEqual(len(refs),4)
        self.assertEqual(response([1],[row],False)[0]['state'],'check_mapping')
        self.assertEqual(m.inspect({'ok':False,'data':{'err_no':42}},0)[0]['state'],'query_failed')

class NineFavorites(unittest.TestCase):
    def test_cursor_comparison(self):
        mod=load('recheck','scripts/douyin-recheck.py')
        end=1797900000000000
        def fetch(n,t):
            start=end-t
            keys=set(range(start,start+n))
            return {'has_more':start+n<9},(keys,keys-{0,6,8},t-n),None
        r=mod.compare(fetch,end)
        self.assertEqual([v['requested'] for v in r['requests']],[9,5,4])
        self.assertTrue(r['verified_nine'])
        self.assertEqual(r['missing_in_both'],3)
        self.assertEqual(r['paged_matches'],6)
        def stalled(n,t):
            return {'has_more':True},({1},set(),t),None
        self.assertFalse(mod.compare(stalled,end)['verified_nine'])

class DiagnosticOrder(unittest.TestCase):
    def test_missing_positions_and_private_refs(self):
        mod=load('check_order','scripts/douyin-recheck.py')
        def fetch(n,t):
            body={'ItemIds':[98111,98222,98333],'HasMore':False,'Items':[
                {'ItemInfo':{'BaseInfo':{'Id':98333}}},{'ItemInfo':{'BaseInfo':{'Id':98111}}}]}
            return mod.diag['inspect']({'ok':True,'data':{'err_no':0,'data':body,'log_id':'private-ref-123'}},0)
        refs=[]
        r=mod.compare(fetch,1797900000000000,expected=3,refs=refs)
        self.assertEqual(r['requests'][0]['missing_positions'],[2])
        self.assertEqual(len(refs),2)
        self.assertNotIn('private-ref',json.dumps(r))
        self.assertNotIn('98222',json.dumps(r))

class Inventory(unittest.TestCase):
    def test_titles(self):
        mod=load('inventory','scripts/douyin-names.py')
        def entry(key,**fields):
            return {'ItemInfo':{'BaseInfo':dict(Id=key,**fields)}}
        p=dict(ItemIds=[11111,22222,33333],Items=[entry(33333,Desc='描述 https://example.com/private'),entry(11111,ItemTitle='标题')])
        rows=mod.inventory(p,lambda k:('page_title','网页') if k=='22222' else ('no_metadata',''))
        self.assertEqual([r['source'] for r in rows],['作品标题','网页标题','描述摘要'])
        self.assertFalse(rows[1]['matched'])
        self.assertNotIn('private',json.dumps(rows))
        self.assertNotIn('11111',json.dumps(rows))
