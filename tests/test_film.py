"""Run the public CLI in a disposable BeeFlow tree. No network or models."""
import csv
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]


class Film(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        (self.root/'scripts').mkdir()
        for f in ('beeflow','scripts/film.py','scripts/film_qa.py'):
            shutil.copy2(ROOT/f,self.root/f)
        t=self.root/'workspace/templates'
        shutil.copytree(ROOT/'workspace/templates/film',t/'film')
        for f in ('handoff.md','manifest.csv','短视频检查.md'):
            shutil.copy2(ROOT/'workspace/templates'/f,t/f)
        self.batch=self.root/'workspace/batches/demo'
        self.draft=self.batch/'docs/film/brief.json'
        self.runs=self.batch/'artifacts/runs'
        self.action('init','demo','--example')
        self.card=json.loads(self.draft.read_text())

    def action(self,*args,fail=False):
        r=subprocess.run([str(self.root/'beeflow'),'film',*args],cwd=self.root,
                encoding='utf-8',stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=45)
        self.assertEqual(r.returncode!=0,fail,r.stdout)
        self.assertNotIn('Traceback',r.stdout)
        return r.stdout

    def plan(self,name='r1',fail=False):
        self.draft.write_text(json.dumps(self.card))
        return self.action('plan','demo','--run',name,fail=fail)

    def mark(self,name,result='accept',file='proof',fail=False):
        return self.action('review','demo','r1',name,result,'--file',file,'--note','只检查当前样本',fail=fail)

    def test_setup_and_frozen_plan(self):
        self.assertTrue((self.batch/'handoff.md').is_file())
        self.assertTrue((self.batch/'artifacts/manifest.csv').is_file())
        self.action('init','demo',fail=True)
        self.assertEqual(self.card,json.loads(self.draft.read_text()))
        self.plan()
        run=self.runs/'r1'
        first=(run/'plan.json').read_bytes()
        self.plan(fail=True)
        self.assertEqual(first,(run/'plan.json').read_bytes())
        self.assertEqual(len(list((run/'prompts').glob('*.txt'))),8)
        with (run/'timeline.csv').open(encoding='utf-8-sig') as f:
            self.assertEqual([(x['start_frame'],x['end_exclusive']) for x in csv.DictReader(f)],
                             [('0','64'),('64','144'),('144','240')])
        edited=json.loads(first)
        edited['jobs'].pop()
        (run/'plan.json').write_text(json.dumps(edited))
        self.assertIn('计划或输入',self.action('next','demo','r1',fail=True))

    def test_performance_sheet_per_run(self):
        self.card['audio']='青禾口播，关键日期后留白'
        self.plan()
        first=self.runs/'r1'/'配音与水印.md'
        body=first.read_text()
        self.assertIn(self.card['title'],body)
        for section in ('逐句演绎','结尾单独试读','整片回听','水印与手机预览'):
            self.assertIn(section,body)
        self.assertIn('](配音与水印.md)',(first.parent/'board.md').read_text())
        first.write_text('保留上轮听审')
        self.card['audio']='纯器乐，无旁白'
        self.plan('r2')
        self.assertEqual(first.read_text(),'保留上轮听审')
        self.assertIn('无配音时',(self.runs/'r2'/'配音与水印.md').read_text())

    def test_video_checklist_follows_the_current_run(self):
        self.plan()
        sheet=self.runs/'r1'/'短视频检查.md'
        body=sheet.read_text()
        self.assertIn('](短视频检查.md)',(sheet.parent/'board.md').read_text())
        for item in (self.card['title'],'选题','脚本','质感','标题','话题','GitHub',
                     '文案用词与画面歧义','擦边球','全片模板大字','图表标注','贴纸',
                     '2 秒跳出率','5 秒完播率','整体完播率','均播时长',
                     '](封面与发布.md)','](配音与水印.md)',
                     '](../../../../../docs/配乐来源与试配.md)','](../../../../../../AGENTS.md)'):
            self.assertIn(item,body)
        self.assertIn('文案用词与画面歧义',(sheet.parent/'封面与发布.md').read_text())
        sheet.write_text('原片用户意见')
        self.card['title']='新一版'
        self.plan('again')
        self.assertEqual(sheet.read_text(),'原片用户意见')
        self.assertIn('新一版',(self.runs/'again'/'短视频检查.md').read_text())

    def test_question_or_visual_opening_survives_planning(self):
        # The silent example, a spoken question and an older card all still work.
        for tag,opening in [('silent',self.card['opening_hook']),
                            ('question','首句问“篮筐比球大，怎么投不进？”球飞向篮筐，第三镜量开口。'),
                            ('legacy',None),('blank','')]:
            if opening is None:self.card.pop('opening_hook',None)
            else:self.card['opening_hook']=opening
            self.plan(tag)
            folder=self.runs/tag
            board=(folder/'board.md').read_text()
            self.assertIn('有吸引人的问题就开头抛出',board)
            self.assertIn(opening or '写下首句、首帧文字或动作',board)
            self.assertIn('没有自然的问题',board)
            self.assertIn('前 5 秒看到了哪条线索',board)
            self.assertIn('原速看到最后一帧',board)
            for item in ('文案起笔','0–2 秒','2–5 秒','情节完整','自然收尾','持续关注','评论互动','关注转化','5 秒留存','整体完播率'):
                self.assertIn(item,(folder/'短视频检查.md').read_text())
            self.assertIn('不要求来自视频',(folder/'封面与发布.md').read_text())
            self.action('next','demo',tag)

    def test_optional_presenter_and_hotspot_checks_follow_run(self):
        self.card['audio']='青禾 A 版女声，演示时切到画外音'
        self.plan()
        run=self.runs/'r1'
        self.assertIn('主持人出镜（按需）',(run/'board.md').read_text())
        checklist=(run/'短视频检查.md').read_text()
        voice=(run/'配音与水印.md').read_text()
        release=(run/'封面与发布.md').read_text()
        for sheet in (checklist,voice):
            self.assertIn('](../../../../../docs/短视频文案与分镜.md#青禾出镜时怎样把话交给画面)',sheet)
            self.assertIn('口型',sheet)
        for sheet in (checklist,release):
            self.assertIn('关联热点',sheet)
            self.assertIn('补关联只处理可编辑的待发布作品',sheet)
        self.assertIn('多组具体关键词',release)
        self.assertIn('观众看完热点会追问什么',release)
        self.assertIn('哪一镜能回答',release)
        self.assertIn('不把「在看」人数换算成热点指数',release)
        self.assertIn('](../../../../../docs/douyin-chrome.md)',release)
        reference=self.batch.parent/'20261224-douyin-qinghe-01/artifacts'
        for label,expected in [('已选封面','delivery/竖封面-3比4.jpg'),
                               ('坐姿试镜','runs/qinghe-full-01/qa/pose-2397.jpg')]:
            target=release.split(f'[{label}](',1)[1].split(')',1)[0]
            self.assertEqual((run/target).resolve(),reference/expected)

    def test_publishing_sheet_per_run(self):
        self.plan()
        first=self.runs/'r1'/'封面与发布.md'
        body=first.read_text()
        for section in (self.card['title'],'独立封面','标题','描述','话题','置顶评论','发布前复核'):
            self.assertIn(section,body)
        self.assertNotIn('{{片名}}',body)
        self.assertIn('](封面与发布.md)',(first.parent/'board.md').read_text())
        first.write_text('旧版封面已验')
        self.card['title']='修订片'
        self.plan('r2')
        self.assertEqual(first.read_text(),'旧版封面已验')
        self.assertIn('修订片',(self.runs/'r2'/'封面与发布.md').read_text())

    def test_empty_guide_and_invalid_sheets(self):
        self.action('init','example2','--title','新的故事')
        self.assertIn('补全',self.action('plan','example2','--run','r1',fail=True))
        original=self.draft.read_text()
        for i,item,needle in [
            (0,dict(frames=62),'合计'),(1,dict(id='Start'),'重复'),
            (1,dict(medium='oops'),'媒介'),(0,dict(frames=True),'正整数'),
            (1,dict(timing=[dict(offset=0,action='A'),dict(offset=80,action='B')]),'动作节拍'),
            (1,dict(timing=[dict(offset=0,action='A'),dict(offset=0,action='B')]),'动作节拍'),
            (1,dict(out=dict(focus='A',method='B',before=75,after=5)),'覆盖范围'),
            (0,dict(out=dict(focus='A',method='B',before=8,after=81)),'超过下镜'),
            (2,dict(out={}), '最后一个镜头')]:
            with self.subTest(i=i,item=item):
                self.card=json.loads(original)
                self.card['shots'][i].update(item)
                self.assertIn(needle,self.plan(fail=True))
                self.assertFalse((self.runs/'r1').exists())

    def test_paths_and_invalid_evidence(self):
        self.action('init','../bad',fail=True)
        self.action('plan','demo','--brief','../../templates/film/brief.json','--run','no',fail=True)
        self.action('plan','demo','--run','/no',fail=True)
        self.plan()
        (self.batch/'external').symlink_to(self.root/'beeflow')
        (self.batch/'empty').touch()
        for fn in ('empty','missing','external',str(self.root/'beeflow'),'../demo/handoff.md'):
            self.mark('start.look',file=fn,fail=True)
        self.mark('bogus',fail=True)
        self.action('next','demo','r1','--focus','none',fail=True)

    def test_changed_prompt_not_logged_as_original(self):
        self.plan()
        run=self.runs/'r1'
        (run/'prompts/start.look.txt').write_text('不再是原稿')
        self.assertIn('指令与计划不符',self.mark('start.look',file='handoff.md',fail=True))
        self.assertFalse((self.batch/'artifacts/film-reviews').exists())

    def test_director_wording_and_literal_prompts(self):
        self.card['shots'][0].update(subject='一只燕子。',signature='分叉的尾尖。',freeze='巢沿不漂。')
        self.card['shots'][1].update(look_prompt='第一行。\n原文。',motion_prompt='Do not alter.')
        self.plan()
        d=self.runs/'r1/prompts'
        for f in d.glob('*.txt'):
            self.assertNotIn('。。',f.read_text())
            self.assertNotIn('\n\n',f.read_text())
        self.assertEqual((d/'mark.look.txt').read_text(),'第一行。\n原文。\n')
        self.assertEqual((d/'mark.move.txt').read_text(),'Do not alter.\n')

    def test_focus_records_and_stale(self):
        self.plan()
        proof=self.batch/'proof'
        proof.write_bytes(b'one')
        self.assertIn('先核对上游',self.mark('start.move',fail=True))
        self.mark('start.look','revise')
        self.assertIn('重试',self.action('next','demo','r1','--focus','start.move'))
        self.mark('start.look')
        self.mark('start.move',file='handoff.md')
        q=self.action('next','demo','r1','--focus','start-mark.join')
        self.assertIn('先试 mark.look',q)
        self.assertNotIn('finish',q)
        self.assertIn('证据仍匹配',self.action('next','demo','r1','--focus','start.move'))
        proof.write_bytes(b'two')
        self.assertIn('证据缺失或已改变',self.action('next','demo','r1'))
        self.mark('start.look')
        self.assertIn('start.move  待试',self.action('next','demo','r1'))
        proof.unlink()
        self.assertIn('证据缺失或已改变',self.action('next','demo','r1'))

    def test_only_relevant_jobs_become_stale(self):
        self.plan()
        (self.batch/'proof').write_bytes(b'1')
        for job in json.loads((self.runs/'r1/plan.json').read_text())['jobs']:
            self.mark(job['id'])
        self.card['theme']='同样画面另一种读法'
        self.plan('r2')
        self.assertIn('可沿用 8 项',self.action('next','demo','r2'))
        self.card['shots'][0]['timing']=[dict(offset=0,action='起'),dict(offset=35,action='落')]
        self.plan('r3')
        with (self.runs/'r3/beats.csv').open(encoding='utf-8-sig') as fh:
            self.assertEqual([(r['frame'],r['action']) for r in csv.DictReader(fh)],[('0','起'),('35','落')])
        q=self.action('next','demo','r3')
        self.assertIn('可沿用 6 项',q)
        self.assertIn('start.move  待试',q)
        self.assertIn('mark-finish.join  采用',q)
        self.card['shots'][1]['layout']+=' 淡一些。'
        self.plan('r4')
        self.assertIn('可沿用 3 项',self.action('next','demo','r4'))

    @unittest.skipUnless(shutil.which('ffprobe') and shutil.which('ffmpeg'),'FFmpeg required')
    def test_single_shot_timing_and_reverse_take(self):
        sh=self.card['shots'][0]
        sh.pop('out')
        sh.update(medium='miniature',frames=33,timing=[dict(offset=i,action='观察第%d格'%i)
                                                       for i in range(0,33,2)])
        self.card.update(width=64,height=36,total_frames=33,shots=[sh],audio='静音试拍')
        self.plan()
        def make(name,ramp,sound=False):
            args=['ffmpeg','-v','error','-n','-nostdin','-f','lavfi','-i',
                  'nullsrc=s=64x36:r=24,geq=lum='+ramp+':cb=128:cr=128']
            if sound:args+=['-f','lavfi','-i','anullsrc=r=48000:d=1.375']
            subprocess.run([*args,'-c:v','ffv1','-frames:v','33',str(self.batch/name)],check=True,timeout=20)
        make('rise.mkv','30+5*N')
        make('fall.mkv','190-5*N')
        self.action('qa','demo','r1','rise.mkv','--id','pair','--before','fall.mkv','--viewer')
        folder=self.runs/'r1/qa/pair'
        data=json.loads((folder/'report.json').read_text())
        self.assertEqual(data['joins'],[])
        self.assertEqual(data['warnings'],[])
        self.assertEqual(data['shot']['timing'],sh['timing'])
        pages=data['shot']['pages']
        ids=[f for page in pages for f in page['thumbnail_frames']]
        self.assertGreater(len(pages),1)
        self.assertEqual(ids,sorted(set(ids)))
        self.assertTrue(set(range(0,33,2)).issubset(ids))
        self.assertEqual(len(data['viewer']['images']),6)
        for take in ('before','current'):
            for group in range(3):
                name='grid-%s-%d.png'%(take,group)
                pix=subprocess.check_output(['ffmpeg','-nostdin','-v','error','-i',str(folder/name),
                                             '-pix_fmt','gray','-f','rawvideo','-'],timeout=15)
                self.assertEqual(len(pix),64*36*12)
                for f in range(group*12,min(group*12+12,33)):
                    x=f%4*64+32
                    y=f%12//4*36+18
                    value=30+5*f if take=='current' else 190-5*f
                    self.assertAlmostEqual(pix[y*256+x],(value-16)*255/219,delta=3)
        for take in ('current','before'):
            for k in data[take]['largest_changes']:
                self.assertTrue({k-1,k}.issubset(ids))
        # Read the exported sheets independently, including the partially filled final row.
        for page in pages:
            for key in ('sheet','before'):
                src=folder/page[key]
                pix=subprocess.check_output(['ffmpeg','-nostdin','-v','error','-i',str(src),
                                             '-pix_fmt','gray','-f','rawvideo','-'],timeout=15)
                cols=page['columns']
                w=cols*(300+3)+3
                for i,k in enumerate(page['thumbnail_frames']):
                    x=i%cols*303+153
                    y=i//cols*173+88
                    value=(30+5*k if key=='sheet' else 190-5*k)
                    self.assertAlmostEqual(pix[y*w+x],(value-16)*255/219,delta=3)
        md=(folder/'README.md').read_text()
        self.assertIn('两版均无音轨',md)
        self.assertIn('观察第16格',md)
        self.assertNotIn('接点与取帧',md)
        make('unexpected.mkv','30+5*N',True)
        self.action('qa','demo','r1','unexpected.mkv','--id','sound')
        self.assertIn('实际发现 1 条音轨',(folder.parent/'sound/README.md').read_text())

    @unittest.skipUnless(shutil.which('ffprobe') and shutil.which('ffmpeg'),'FFmpeg required')
    def test_qa(self):
        self.card.update(width=64,height=36)
        self.plan()
        def make(name,duration,audio):
            args=['ffmpeg','-v','error','-nostdin','-n','-f','lavfi','-i',
                  'testsrc2=size=64x36:rate=24:duration='+str(duration)]
            if audio:args+=['-f','lavfi','-i','sine=frequency=600:sample_rate=48000:duration='+str(duration),'-c:a','aac']
            subprocess.run([*args,'-c:v','mpeg4',str(self.batch/name)],check=True,timeout=20)
        make('short.mp4',1,False)
        make('silent.mp4',10,False)
        make('main.mp4',10,True)
        qa=self.runs/'r1/qa'
        def check(video,name,*args,fail=False):
            return self.action('qa','demo','r1',video,'--id',name,*args,fail=fail)
        self.assertIn('帧数与故事卡',check('short.mp4','short',fail=True))
        self.assertFalse((qa/'short').exists())
        check('silent.mp4','silent')
        self.assertIn('单镜',check('silent.mp4','multi','--viewer',fail=True))
        self.assertFalse((qa/'multi').exists())
        self.assertIn('声音轨道数为 0',(qa/'silent/README.md').read_text())
        check('main.mp4','new','--before','main.mp4')
        check('main.mp4','new',fail=True)
        report=json.loads((qa/'new/report.json').read_text())
        self.assertTrue(report['audio_pcm_equal'])
        self.assertEqual(len(report['joins']),2)
        self.assertEqual(len((qa/'new/frames.csv').read_text().splitlines()),241)
        for j in report['joins']:
            self.assertTrue((qa/'new'/j['sheet']).is_file())
            self.assertIn(j['cut']-1,j['thumbnail_frames'])
            self.assertIn(j['current']['peak_frame'],j['thumbnail_frames'])


if __name__=='__main__':
    unittest.main()
