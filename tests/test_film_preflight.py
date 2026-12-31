"""Offline integration, isolated fixtures. No model or account."""
import unittest,datetime as dt,json,sys,tempfile,shutil,subprocess,wave
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import film_preflight as gate
from douyin_slots import slots,CN

class Proposal(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root=Path(t.name).resolve()
        d=self.root/'scripts';d.mkdir()
        for f in ['film.py','film_preflight.py','film_guide.py','douyin_slots.py']:
            shutil.copy(ROOT/'scripts'/f,d/f)
        shutil.copy(ROOT/'beeflow',self.root/'beeflow')
        self.base=self.root/'workspace/batches/demo';self.base.mkdir(parents=True)
        self.c=gate.template(1)
        self.c.update(audience='排练厅观众',require_trend=True,portfolio='演示怎样传拍',forbidden=['型号T5'])
        self.card=self.c['checks'][0]
        self.card.update(audience='观众',need='听不清怎么办',issue='舞者怎么抬手',subject=['听障舞者'],contrast=['抬手','鼓点'],
            frame='听障舞者怎么一起抬手',action='三双手升起',prefix='听障舞者',clue='光点提示',at2='谁在打拍',clue_s=3,
            payoff='跟着灯光',explain='手势和光',finish='并排抬手',discussion='试着跟拍',topics=['节拍'],signals=['cue'],
            connection='舞者排练',reach='direct',sources=['https://example.org/a'],boundary='仅演示',skin='紫色',quality='测灯光',risks='避免全称')
        self.movie=dict(k=1,title='听障舞者如何抬手',headline=['听障舞者','怎么抬手'],groups=['听障舞者怎么踩准鼓点？','可以跟着灯光一起抬手。'])
        self.signal=dict(kind='ranking',term='听障跳舞',value='10万',scope='创作热榜',url='https://example.org/rank',platform='平台',
                         proof='snap.json',row=[0],at=dt.datetime.now(CN).isoformat())
        self.write('snap.json',[['听障跳舞','10万'],['另一行','11万']])
        self.save()
        self.review={'for_sha256':self.result()['for_sha256'],'by':'制作复核','batch_note':'首屏和开口实查',
                    'rows':[dict(k=1,result='pass',stranger='舞者',value='能跟拍',cause='手势传拍',bias='限排练',closing='抬手')]}
        self.review['rows'][0]['public']=dict(assumes_expertise=False,why='在家也能跟着试一遍',
            example='听障舞者怎么踩准鼓点',explain='可以跟着灯光',terms={},retell='看到灯光便知道什么时候抬手。')
        self.write(self.c['review'],self.review)

    def write(self,loc,value):
        path=self.base/loc;path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(json.dumps(value,ensure_ascii=False))
    def save(self):
        self.write(gate.ACTIVE,self.c);self.write(self.c['script'],[self.movie]);self.write(self.c['evidence'],{'cue':self.signal})
    def result(self,stage=False):
        return gate.check(self.base,pilot=stage)
    def test_visual_study_notice_keeps_existing_signature(self):
        original=self.result()
        self.assertIn('分别搜片',original['visual_reference'])
        rows=[dict(type='剪纸',observed='窗打开',shot='01')]
        self.write('docs/视觉研究.json',dict(types=['剪纸','灯影'],rows=rows))
        partial=self.result()
        self.assertIn('镜号：灯影',partial['visual_reference'])
        rows.append(dict(type='灯影',observed='落在桌面',shot='02'))
        self.write('docs/视觉研究.json',dict(types=['剪纸','灯影'],rows=rows))
        done=self.result()
        self.assertIn('已列 2 类，2 条',done['visual_reference'])
        self.assertIn('$visual-reference-study',gate.summary(done))
        for result in (partial,done):
            self.assertTrue(result['pass'])
            self.assertEqual(original['for_sha256'],result['for_sha256'])
    def test_visual_study_notice_for_incomplete_records(self):
        for study in (None, [], {'types':['灯影'],'rows':{}}, {'types':[None]}):
            self.write('docs/视觉研究.json',study)
            self.assertIn('分别搜片',self.result()['visual_reference'])
    def ids(self,stage=False):
        self.save()
        x=self.result(stage)
        self.assertFalse(x['pass'])
        return {q['id']for q in x['batch']+x['clips'][0]['issues']}
    def cli(self,*args):
        return subprocess.run([str(self.root/'beeflow'),'film',*args],capture_output=True,encoding='utf8')
    def test_independent_opening(self):
        self.assertTrue(self.result()['pass'])
        self.movie['groups'][0]='来猜猜第四拍？'
        codes=self.ids()
        self.assertTrue({'cold.subject','cold.contrast','prefix.首句','stale.review'}<=codes)
    def test_template_text_without_subtitle_or_hotspot(self):
        self.c['require_trend']=False
        self.card.update(mode='visual',signals=[],screen_text=['第一球 · 看台视角','这是个擦边好球吗？'])
        self.save()
        self.review['for_sha256']=self.result()['for_sha256']
        self.write(self.c['review'],self.review)
        self.assertEqual(self.ids(),{'wording.avoid'})
        row=self.result()['clips'][0]
        self.assertEqual(row['wording']['hits'],[dict(field='检查卡.screen_text[2]',word='擦边',category='项目避用',action='改写')])
        with self.assertRaisesRegex(ValueError,'擦边'):
            gate.gate(self.base)
        self.assertIn('wording.avoid',self.ids(True))
        self.card['screen_text'][1]='球碰到台面还是侧面？'
        self.assertEqual(self.ids(),{'stale.review'})
        self.review['for_sha256']=self.result()['for_sha256']
        self.write(self.c['review'],self.review)
        self.assertTrue(self.result()['pass'])
    def test_wording_all_visible_channels(self):
        fields=dict(title='擦边球',headline=['这球擦','边了？'],groups=['先看球','这是擦|边吗？'],
                    subtitles=['擦 邊'],screen_text=['擦·边'],overlays=[{'text':'擦边'}],desc='擦边球',
                    comment='擦边',tip='擦边',tags=['#擦边球'],wxshort='擦边',wxpost='擦边',
                    titleWx='擦边',descWx='擦边',tagsWx=['擦边'],hot={'name':'擦边球'})
        for obj,terms in [(fields,{}),({},dict(frame='擦边',topics=['擦边'],discussion='擦边'))]:
            for key in obj or terms:
                with self.subTest(key=key):
                    issues=[]
                    record=gate.wording_check({key:obj.get(key)},dict(risks='擦边用在比赛中',**{key:terms[key]} if terms else {}),
                                              lambda n,msg:issues.append(n))
                    self.assertEqual(issues,['wording.avoid'])
                    self.assertIn(key,record['hits'][0]['field'])
    def test_wording_internal_notes_and_safe_phrasing(self):
        self.movie.update(dir='04-乒乓球擦边',search=['擦边球'],film='擦边/运动.mp4',
                          tip='第一球碰到了台面还是侧面？',desc='第一场比赛，第一球落在边线上。')
        self.card.update(audience='常听到擦边球说法的观众',risks='不出现擦边',screen_text=['第一球 · 看台视角','只碰到了侧面'])
        self.save()
        self.assertEqual(self.result()['clips'][0]['wording']['hits'],[])
        self.card['screen_text']='不能用字符串替代逐条清单'
        self.assertIn('wording.format',self.ids())
    def test_wording_context_is_per_clip(self):
        self.movie.update(desc='什么是露点温度？',comment='评论区扣1领资料',wxpost='保证涨粉')
        self.card['risks']='露点待复核。'
        self.assertIn('wording.review',self.ids())
        self.assertEqual({t['category']for t in self.result()['clips'][0]['wording']['hits']},{'歧义','诱导','夸大'})
        self.movie.update(comment='你是哪一天看到露珠的？',wxpost='清晨的露珠是怎么来的？')
        self.card['risks']='露点是气象术语，配图标明空气冷却到开始凝结时的温度。'
        self.save()
        self.review['for_sha256']=self.result()['for_sha256']
        self.write(self.c['review'],self.review)
        self.assertTrue(self.result()['pass'])
        self.assertIn('露点',gate.summary(self.result()))
    def test_wording_cli_returns_position(self):
        self.card['screen_text']=['这是个擦边好球吗？']
        self.save()
        run=self.cli('preflight','demo','--json')
        self.assertEqual(run.returncode,2,run.stderr)
        data=json.loads(run.stdout)['clips'][0]
        self.assertEqual(data['wording']['hits'][0]['field'],'检查卡.screen_text[1]')
    def test_voice_and_cover_leave_presenter_off(self):
        self.assertIs(self.card['digital_human'],False)
        self.card['skin']='青禾女声，封面用青禾造型'
        self.save()
        self.review['for_sha256']=self.result()['for_sha256']
        self.write(self.c['review'],self.review)
        self.assertFalse(self.result()['clips'][0]['digital_human'])
        gate.gate(self.base)
        with self.assertRaisesRegex(ValueError,'未启用数字人'):
            gate.gate(self.base,digital_human_for=[1])
    def test_presenter_legacy_and_invalid_switch(self):
        self.card.pop('digital_human')
        self.card.pop('digital_human_request')
        self.save()
        self.assertFalse(self.result()['clips'][0]['digital_human'])
        for wrong in ['false',1,None,'自动']:
            self.card['digital_human']=wrong
            self.assertIn('digital_human',self.ids())
            self.assertFalse(self.result()['clips'][0]['digital_human'])
    def test_explicit_presenter_and_scope(self):
        self.card['digital_human']=True
        self.assertIn('digital_human.request',self.ids())
        self.assertFalse(self.result()['clips'][0]['digital_human'])
        self.card['digital_human_request']='用户要求本条启用数字人解释中间的实验'
        self.save()
        self.review['for_sha256']=self.result()['for_sha256']
        self.write(self.c['review'],self.review)
        self.assertTrue(self.result()['clips'][0]['digital_human'])
        gate.gate(self.base,digital_human_for=[1])
        for other in [2,True,0,'1']:
            with self.assertRaisesRegex(ValueError,'未启用数字人'):
                gate.gate(self.base,digital_human_for=[1,other])
        self.card['digital_human']=False
        self.assertIn('stale.review',self.ids())
        self.assertFalse(self.result()['clips'][0]['digital_human'])
    def test_title_and_cover(self):
        self.movie.update(title='抬手的是听障舞者',headline=['看到节拍'])
        self.assertTrue({'prefix','cover'}<=self.ids())
    def test_frame(self):
        self.card['frame']='能猜对第四拍吗？'
        self.assertIn('prefix.首屏',self.ids())
    def test_keypad_code_in_four_independent_entries(self):
        self.movie.update(title='手机九键同样按426',headline=['九键按４２６','好还是高？'])
        self.movie['groups'][0]='手机九键按四、二、六，你能拼出什么？'
        self.card['frame']='同按九键 426，怎么选？'
        self.assertTrue({'code.'+k for k in ('标题','封面','首屏','首句')}<=self.ids())
    def test_keypad_counts_are_not_codes(self):
        self.movie.update(title='手机九键打100个字要多久？',headline=['手机九键','按100次'])
        self.card.update(subject=['手机九键'],contrast=['100','按'])
        self.card['frame']='键盘按100次会怎样？'
        self.movie['groups'][0]='手机九键按一百次。'
        self.assertFalse(any(n.startswith('code.') for n in self.ids()))
    def test_challenge_order_and_pause(self):
        self.signal['term']='听障跳舞挑战'
        self.write('snap.json',[[self.signal['term'],'10万']])
        self.assertIn('challenge',self.ids())
        self.card['challenge']=dict(invite='跟着灯光',reveal='怎么踩准鼓点',try_s=0)
        self.assertTrue({'challenge.order','challenge.pause'}<=self.ids())
        self.card['challenge']=dict(invite='怎么踩准鼓点',reveal='跟着灯光',try_s=2)
        self.save()
        self.review['for_sha256']=self.result()['for_sha256']
        self.write(self.c['review'],self.review)
        self.assertTrue(self.result()['pass'])
    def test_real_no_label(self):
        self.signal['kind']='news'
        self.assertTrue({'not-trend','heat'}<=self.ids())
        self.signal['kind']='topic'
        self.assertIn('scope',self.ids())
    def test_wrong_row(self):
        self.signal['value']='11万'
        self.assertIn('snapshot',self.ids())
    def test_limits(self):
        self.movie['groups'][-1]='型号T5，下期揭晓'
        self.card['clue_s']=5.1
        self.assertTrue({'ad','clue','answer','withheld'}<=self.ids())
    def test_public_trend_even_if_ranked(self):
        record=self.review['rows'][0]
        record.pop('public')
        self.write(self.c['review'],self.review)
        self.assertIn('review.public',self.ids())
    def test_bad_quote_and_expert(self):
        rec=self.review['rows'][0]['public']
        rec.update(explain='超声波',assumes_expertise=True)
        self.write(self.c['review'],self.review)
        self.assertTrue({'review.quotes','review.specialist'}<=self.ids())
    def test_required_gloss_and_retell(self):
        self.movie['groups']+=['排练时还可以用节拍器。','它把拍子变成光。','闭着眼练习就不适用了。','举起手来。']
        self.save()
        self.review['for_sha256']=self.result()['for_sha256']
        rec=self.review['rows'][0]['public']
        self.write(self.c['review'],self.review)
        self.assertIn('review.term',self.ids())
        rec.update(terms={'节拍器':'举起手来'},retell='节拍器会发光')
        self.write(self.c['review'],self.review)
        self.assertTrue({'review.late','review.retell'}<=self.ids())
        rec.update(terms={'节拍器':'它把拍子变成光'},retell='看见一闪一闪的光，就知道什么时候抬手。')
        self.write(self.c['review'],self.review)
        self.assertTrue(self.result()['pass'])
    def test_typical_lithography(self):
        row=dict(public=dict(assumes_expertise=False,why='手机里的细线怎么画出来',example='手机里那么细的线',
            explain='把图案缩小投到感光材料上',terms={'光刻机':'把图案缩小投到感光材料上'},
            retell='先用光把小图案投上去，再经过别的工序做出线。'))
        got=[]
        gate.public_read(dict(groups=['手机里那么细的线，怎么做？','光刻机用光把图案缩小投到感光材料上。']),{},row,lambda n,v:got.append(n))
        self.assertFalse(got)
        row['public']['terms'].clear()
        gate.public_read(dict(groups=['光刻机的数值孔径如何？','手机里那么细的线。','把图案缩小投到感光材料上。']),{},row,lambda n,v:got.append(n))
        self.assertIn('term',got)
    def test_snapshot_changed(self):
        self.write('snap.json',[['听障跳舞','10万'],['另一次','9万']])
        self.assertIn('stale.review',self.ids())
    def test_bad_path(self):
        self.signal['proof']='../oops'
        self.assertIn('snapshot',self.ids())
        (self.base/'redirect').symlink_to(self.base/'snap.json')
        self.signal['proof']='redirect'
        self.assertIn('snapshot',self.ids())
    def test_old_read(self):
        self.c.update(valid_hours=12)
        self.signal['at']=(dt.datetime.now(CN)-dt.timedelta(days=1)).isoformat()
        self.assertIn('snapshot',self.ids())
    def test_mismatch_count(self):
        self.c['expected']=2
        self.assertIn('coverage',self.ids())
    def test_invalid_production_stop(self):
        self.card['frame']='猜猜'
        self.save()
        a=self.cli('guide','demo','fake.json','--run','not-started')
        self.assertNotEqual(0,a.returncode)
        self.assertIn('首屏',a.stderr)
        self.assertFalse((self.base/'artifacts').exists())
    def test_cli_and_archive(self):
        a=self.cli('preflight','demo','--save','proof')
        self.assertEqual(0,a.returncode,a.stderr)
        p=self.base/'artifacts/preflight/proof/review.json'
        b=p.read_bytes()
        self.assertNotEqual(0,self.cli('preflight','demo','--save','proof').returncode)
        self.assertEqual(p.read_bytes(),b)
        self.assertNotEqual(0,self.cli('preflight','demo','--init','3').returncode)
        self.assertNotEqual(0,self.cli('preflight','demo','--pilot').returncode)
    def test_actual_materials(self):
        def info(path):return dict(file=path.name,sha256=gate.sha(path))
        p=self.base/'a.wav'
        with wave.open(str(p),'wb')as f:
            f.setparams((1,2,8000,0,'NONE','NONE'));f.writeframes(b'\x00\x00'*40000)
        shots=[]
        for n in [1,2]:
            dest=self.base/f's{n}.png'
            subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i',f'color=c={"red" if n==1 else "blue"}:s=50x50','-frames:v','1',str(dest)],check=True)
            shots.append(info(dest))
        self.review['rows'][0].update(first=shots[0],fifth=shots[1],audio=info(p),first_clue_s=3.7,heard='听到舞者',seen='看见抬手')
        self.write(self.c['pilot'],self.review)
        self.assertTrue(self.result(True)['pass'])
        p.write_bytes(b'changed')
        self.assertIn('pilot.audio',self.ids(True))
    def test_unrelated_film(self):
        self.assertNotIn('方案资料',self.cli('preflight','demo','--blind').stderr)
        a=self.cli('preflight','demo','--blind')
        self.assertNotIn(self.movie['title'],a.stdout)

class PublishWindow(unittest.TestCase):
    def test_slots(self):
        t=dt.datetime(2026,12,31,23,58,tzinfo=CN)
        day=dt.date(2027,1,1)
        a=slots(t,5)
        self.assertEqual({x.date()for x in a},{day})
        self.assertEqual([x.hour for x in a],[8,9,10,11,12])
        self.assertEqual(slots(t,2), a[:2])
        self.assertEqual(slots(t,1)[0].strftime('%H:%M'), '14:00')
        self.assertEqual(slots(t,2,['08:00']),a[1:3])
        b=slots(t,5,['14:00','20:00'])
        self.assertEqual(len(set(b)),5)
        self.assertEqual(b,sorted(b))
        self.assertTrue(all(8<=x.hour and (x.hour<20 or x.hour==20 and not x.minute)and x.strftime('%H:%M') not in {'14:00','20:00'}for x in b))
        self.assertEqual(slots(t.astimezone(dt.timezone.utc),5),a)
        for n in (0,722):
            with self.assertRaises(ValueError):slots(t,n)
        with self.assertRaises(ValueError):slots(t.replace(tzinfo=None),1)

    def test_compact_when_full(self):
        t=dt.datetime(2026,12,29,16,57,tzinfo=CN)
        self.assertEqual([d.hour for d in slots(t,13)],list(range(8,21)))
        backlog=slots(t,27,['08:00','09:00'],earliest='09:20')
        self.assertEqual(backlog[0].strftime('%H:%M'),'09:20')
        self.assertEqual(backlog[-1].strftime('%H:%M'),'18:00')
        self.assertTrue(all(b-a == dt.timedelta(minutes=20) for a,b in zip(backlog,backlog[1:])))
        self.assertEqual(len(set(slots(t,721))),721)
        with self.assertRaises(ValueError):slots(t,721,['14:00'])
        with self.assertRaises(ValueError):slots(t,2,earliest='20:00')
        with self.assertRaises(ValueError):slots(t,2,earliest='07:59')
        self.assertEqual(slots(t,1,['14:00'])[0].strftime('%H:%M'),'13:00')
        self.assertEqual(slots(t,2,['08:15','08:15'])[0].strftime('%H:%M'),'09:15')
if __name__=='__main__':unittest.main()
