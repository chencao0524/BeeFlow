"""Exercise the public project CLI in an isolated workspace. No media generation or network."""
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / 'workspace/docs/film-library'


def dump(p, obj):
    p.write_text(json.dumps(obj, ensure_ascii=False), encoding='utf-8')


def read(p):
    return json.loads(p.read_text(encoding='utf-8'))


class Library(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.space = self.root / 'workspace'
        self.lib = self.space / 'docs/film-library'
        self.cases = self.lib / 'cases'
        self.cases.mkdir(parents=True)
        self.page = self.lib / 'index.html'
        self.cli = [str(self.root / 'beeflow'), 'film']
        (self.root / 'scripts').mkdir()
        for name in ('beeflow', 'scripts/film.py', 'scripts/film_library.py'):
            shutil.copy2(ROOT / name, self.root / name)
        shutil.copytree(ROOT / 'workspace/templates/film', self.space / 'templates/film')
        for name in ('handoff.md', 'manifest.csv', '短视频检查.md'):
            shutil.copy2(ROOT / 'workspace/templates' / name, self.space / 'templates' / name)
        shutil.copy2(LIB / 'viewer.html.in', self.lib)
        self.batch = self.space / 'batches/demo'
        self.action('init', 'demo', '--example')
        self.story = self.batch / 'docs/film/brief.json'
        self.runs = self.batch / 'artifacts/runs'
        self.proof = self.batch / 'sample.png'
        # File verification checks local existence and hashes, not codecs.
        self.proof.write_bytes(b'stand-in for a local comparison')
        self.note = self.batch / 'lesson.json'
        self.make_note('original')
        data = read(self.note)
        data.update(date='2026-12-24', batch='demo', sha256=sha256(self.proof.read_bytes()).hexdigest(),
                    poster=self.proof.name)
        data['cards'][0].update(stage='交付', styles=['品牌角标'])
        dump(self.cases / 'original.json', data)

    def make_note(self, name, file=None):
        refs = {'试验记录': 'handoff.md'}
        # These are independent decisions with common tags.
        title, practice = {
            'second': ('浅底对比', '在白瓷上试墨色角标'),
            'new-look': ('辨别釉色', '同一光源下比试两片瓷胎'),
            'first-run': ('边距', '把标志放在安全区内'),
            'next-run': ('遮挡', '检查标志有没有盖住眼睛')
        }.get(name, ('字标', '看字面'))
        card = dict(id=name+'-method', title=title, tags=['水印', '角标', '左上角'], image='sample.png',
                    seen='旧字标偏高', use=practice, test='试深浅背景', limit='仅此字体', refs=refs)
        data = dict(id=name, title='本地试验', status='制作复核', edition='两次试排',
                    basis='手工对照', sample='sample.png', intro='查看改版', refs=refs, cards=[card])
        dump(file or self.note, data)
        return data

    def action(self, *args, fail=False):
        r = subprocess.run([*self.cli, *args], cwd=self.root, text=True, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, timeout=20)
        self.assertNotIn('Traceback', r.stdout)
        self.assertEqual(bool(r.returncode), fail, r.stdout)
        return r.stdout

    def learn(self, *args, fail=False):
        return self.action('learn', 'demo', 'lesson.json', *args, fail=fail)

    def query(self, *args):
        return json.loads(self.action('reuse', '--json', *args))

    def examples(self):
        # Real metadata, read only. Do not copy or open a film, audio or any user account.
        for src in (LIB / 'cases').glob('*.json'):
            shutil.copy2(src, self.cases)

    def test_plan_is_advisory_and_preserves_existing_review_keys(self):
        self.examples()
        helper = self.root / 'scripts/film_library.py'
        helper.rename(helper.with_suffix('.off'))
        self.action('plan', 'demo', '--run', 'baseline')
        helper.with_suffix('.off').rename(helper)
        self.action('plan', 'demo', '--run', 'suggested')
        a, b = self.runs / 'baseline', self.runs / 'suggested'
        for path in [a / 'plan.json', a / 'next-at-creation.txt', *a.glob('prompts/*.txt')]:
            self.assertEqual(path.read_bytes(), (b / path.relative_to(a)).read_bytes())
        report = (b / 'reuse.md').read_text(encoding='utf-8')
        links = re.findall(r'\]\(([^#]+)#([a-z0-9-]+)\)', report)
        self.assertTrue(links)
        self.assertTrue(all((b / link).resolve() == self.page for link, _ in links))
        self.assertIn('silk-glint', {k for _, k in links})
        self.assertIn('纸白', report)
        before = self.action('next', 'demo', 'suggested')
        old = read(self.cases / 'autumn-02.json')
        old['cards'][0]['test'] = '新建议'
        dump(self.cases / 'autumn-02.json', old)
        self.assertEqual(before, self.action('next', 'demo', 'suggested'))
        self.assertEqual(report, (b / 'reuse.md').read_text(encoding='utf-8'))

    def test_routing_by_stage_and_negative_requests(self):
        self.examples()
        brief = read(self.story)
        def ids():
            dump(self.story, brief)
            return {x['id'] for x in self.query('--brief', str(self.story.relative_to(self.space)))}
        brief.update(audio='纯器乐，无配音、旁白', delivery='不加水印')
        found = ids()
        self.assertTrue({'real-contact', 'paper-white', 'silk-glint', 'score-lock'} <= found)
        self.assertFalse({'hold-through-turn', 'loom-steps', 'two-prints', 'one-voice',
                          'bilingual-alignment'} & found)
        brief.update(audio='女声解说', delivery='蜂羽映境双语水印，双版本')
        self.assertTrue({'two-prints', 'bilingual-alignment', 'one-voice'} <= ids())
        self.assertNotIn('score-lock', ids())
        self.assertIn('bilingual-alignment',
                      {x['card']['id'] for x in self.query('水印', '--stage', '交付')})
        self.assertFalse(self.query('--style', '本库不存在的材质000'))
        self.assertIn('hold-through-turn', {x['card']['id'] for x in self.query('皮影', '牵线')})

    def test_default_briefs_find_release_checks_without_requiring_two_movies(self):
        self.examples()
        self.action('init', 'manual')
        for batch in ('manual', 'demo'):
            brief = self.space / 'batches' / batch / 'docs/film/brief.json'
            data = read(brief)
            self.assertIn('独立封面', data['delivery'])
            self.assertIn('抖音文案', data['delivery'])
            delivery = {r['id'] for r in self.query('--brief', str(brief.relative_to(self.space)))
                        if r['shot'] == '交付'}
            self.assertIn('per-episode-release', delivery)
            self.assertNotIn('two-prints', delivery)

    def test_delivery_advice_only_offers_two_prints_on_request(self):
        self.examples()
        brief = read(self.story)
        def delivery(text):
            dump(self.story, dict(brief, delivery=text))
            return {r['id']: r for r in self.query('--brief', str(self.story.relative_to(self.space)))
                    if r['shot'] == '交付'}
        for text in ['水印和题签', '蜂羽映境双语水印，保留文化题签',
                     '噢 那不需要单独出无题签和无水印版了 默认保留水印和题签']:
            rows = delivery(text)
            self.assertIn('bilingual-alignment', rows)
            self.assertNotIn('two-prints', rows)
            self.assertNotIn('保留无字版', rows['craft-label']['method'])
            self.assertNotIn('两版同帧', rows['craft-label']['test'])
        for text in ['带水印 的 和不带水印的各一份吧。', '有标和无标两版', '无水印和有水印各一份',
                     '一份带水印的、一份不带水印的']:
            self.assertIn('two-prints', delivery(text), text)
        for text in ['有题签和无题签各一份', '字幕分中日双版本', '水印、题签，别分版',
                     '有水印和无水印不要各出一版，只需有水印的主片']:
            self.assertNotIn('two-prints', delivery(text), text)
        for text in ['不带水印', '不要有标和无标两版', '无题签和无水印版']:
            self.assertFalse({'two-prints', 'bilingual-alignment', 'craft-label'} & delivery(text).keys())
        self.assertIn('保留无字版', self.query('craft-label')[0]['card']['use'])
        self.assertEqual(self.query('two-prints')[0]['card']['id'], 'two-prints')

    def test_shot_cues_reach_the_right_stage_in_a_crowded_medium(self):
        self.examples()
        shots = [
            dict(id='grip', medium='live', motion='右手持扇，沉肘收扇',
                 out={'focus': '朱红点睛', 'method': '切到狮眼近景'}),
            dict(id='eyes', medium='silk', motion='扇上绣鱼的鱼眼转向江面',
                 out={'focus': '绣鱼跃出', 'method': '追着鱼跃的方向切'}),
            dict(id='still', medium='live', motion='不要收扇、握扇和鱼眼'),
        ]
        dump(self.story, dict(shots=shots))
        rows = self.query('--brief', str(self.story.relative_to(self.space)))
        def picked(shot):
            return [row['id'] for row in rows if row['shot'] == shot]
        grip = {'follow-the-grip-through-the-cut', 'one-drop-two-lenses'}
        eyes = {'pupil-finds-the-next-shot', 'track-eye-before-compositing'}
        self.assertTrue(grip <= set(picked('grip')), picked('grip'))
        self.assertTrue(eyes <= set(picked('eyes')), picked('eyes'))
        self.assertFalse((grip | eyes).intersection(picked('still')))
        for shot in shots:
            self.assertLessEqual(len(picked(shot['id'])), 3)

    def test_miniature_stage_and_actor_are_separate(self):
        self.examples()
        shots = [
            dict(id='door', medium='miniature', motion='用有色预演检查背后木棉的颜色，沿门扇轨迹看金线。'),
            dict(id='plain', medium='miniature', motion='不需要灰模，不要动作预演。'),
            dict(id='actor', medium='life', motion='表演者收腕，做一次动作预演加首图。'),
        ]
        dump(self.story, dict(shots=shots))
        rows = self.query('--brief', str(self.story.relative_to(self.space)))
        def picked(shot):
            return {r['id'] for r in rows if r['shot'] == shot}
        self.assertTrue({'occluded-color', 'camera-edge-strips'} <= picked('door'))
        self.assertNotIn('fan-middle-pose', picked('door') | picked('plain'))
        self.assertFalse({'first-motion-plate', 'occluded-color'} & picked('plain'))
        self.assertIn('first-motion-plate', picked('actor'))

    def test_learn_classifies_and_preserves_existing_records(self):
        self.make_note('second')
        preview = self.learn('--dry-run')
        self.assertIn('交付 品牌角标', preview)
        self.assertIn('可比 original-method', preview)
        new = self.cases / 'second.json'
        self.assertFalse(new.exists() or self.page.exists())
        self.learn()
        self.assertEqual(read(new)['cards'][0]['styles'], ['品牌角标'])
        self.assertEqual(read(new)['sha256'], sha256(self.proof.read_bytes()).hexdigest())
        self.assertEqual(self.query('--check')['cards'], 2)
        saved = new.read_bytes(), self.page.read_bytes()
        self.assertIn('案例已存在', self.learn(fail=True))
        self.assertEqual(saved, (new.read_bytes(), self.page.read_bytes()))

    def test_learn_rejects_rekeyed_content_and_intra_note_copies(self):
        self.action('reuse', '--build')
        saved = self.page.read_bytes()
        for changes in [{'title': '字 标！', 'use': '不同处理'}, {'title': '换名', 'use': '看 字面。'}]:
            with self.subTest(changes=changes):
                data = self.make_note('clone')
                data['cards'][0].update(changes)
                dump(self.note, data)
                self.assertIn('重复', self.learn('--dry-run', fail=True))
                self.assertIn('重复', self.learn(fail=True))
        data = self.make_note('second')
        method = '依次将角标叠到原始画面的白瓷、亮面釉色和暖光阴影交界处再观察文字能否辨认'
        data['cards'][0]['use'] = method
        data['cards'].append(dict(data['cards'][0], id='other', title='另名', use=method+'清楚'))
        dump(self.note, data)
        self.assertIn('重复', self.learn(fail=True))
        self.assertEqual(list(self.cases.iterdir()), [self.cases / 'original.json'])
        self.assertEqual(saved, self.page.read_bytes())

    def test_learn_retry_after_page_write_fails(self):
        self.action('reuse', '--build')
        saved = self.page.read_bytes()
        self.make_note('second')
        code = """
import os, sys
from argparse import Namespace
sys.path.insert(0, sys.argv[1])
from film_library import learn
from pathlib import Path
# Patch the call used by build(). Python 3.9 caches os.replace on its
# pathlib accessor, so changing os.replace here would never interrupt it.
original = Path.replace
def interrupted(src, dst):
    if dst.name == 'index.html':
        raise OSError('interrupted')
    return original(src, dst)
Path.replace = interrupted
try:
    learn(Namespace(batch='demo', note='lesson.json', dry_run=False))
except OSError as exc:
    assert str(exc) == 'interrupted', exc
else:
    raise AssertionError('refresh should have failed')
"""
        subprocess.run([sys.executable, '-I', '-B', '-c', code, str(self.root / 'scripts')],
                       cwd=self.root, check=True, timeout=20)
        self.assertFalse((self.cases / 'second.json').exists())
        self.assertEqual(saved, self.page.read_bytes())
        self.learn()
        self.assertEqual(self.query('--check')['cards'], 2)

    def test_new_style_pending_private_until_verified(self):
        data = self.make_note('new-look')
        data.pop('status')
        data['cards'][0]['tags'] = ['烧制', '釉色']
        dump(self.note, data)
        self.assertIn('无法可靠归类', self.learn(fail=True))
        data['cards'][0].update(stage='造型', styles=['陶瓷'], title='测试 </script> 原字')
        dump(self.note, data)
        self.learn()
        self.assertFalse(self.query('--style', '陶瓷'))
        self.assertNotIn('new-look-method', self.page.read_text())
        self.assertEqual(len(self.query('--trials', '--style', '陶瓷')), 1)
        p = self.cases / 'new-look.json'
        case = read(p)
        case['status'] = '制作复核'
        dump(p, case)
        self.assertIn('待更新', self.action('reuse', '--check', fail=True))
        self.action('reuse', '--build')
        self.assertNotIn('测试 </script>', self.page.read_text())
        self.assertEqual(len(self.query('--style', '陶瓷')), 1)

    def test_reuse_can_add_a_counterexample_without_another_card(self):
        data = self.make_note('another-film')
        data.pop('cards')
        data['uses'] = {'original-method': dict(outcome='不适用', note='更换字体', proof='sample.png')}
        dump(self.note, data)
        self.learn()
        self.assertEqual(self.query('--check')['uses'], 1)
        results = self.query('original-method')
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]['history'][0]['outcome'], '不适用')
        self.assertEqual(results[0]['history'][0]['case'], 'another-film')

    def test_unsafe_or_incomplete_input_never_reaches_the_library(self):
        self.action('reuse', '--build')
        prev = self.page.read_bytes()
        (self.batch / 'alias.png').symlink_to(self.proof)
        for change in [{'sample': '../demo/sample.png'}, {'sample': 'https://invalid/x.png'},
                       {'sample': 'alias.png'}, {'movie': 'film.mp4'}, {'sample': 'absent.png'},
                       {'sha256': '0'*64}, {'assets': {'共享': '../test.zip'}},
                       {'uses': {'unknown': dict(outcome='调整', note='测试', proof='sample.png')}}]:
            with self.subTest(change=change):
                data = self.make_note('bad')
                data.update(change)
                dump(self.note, data)
                self.learn(fail=True)
        data = self.make_note('bad')
        data['cards'][0]['id'] = 'original-method'
        dump(self.note, data)
        self.assertIn('重复', self.learn(fail=True))
        self.assertFalse((self.cases / 'bad.json').exists())
        self.assertEqual(prev, self.page.read_bytes())
        self.proof.write_bytes(b'changed')
        self.assertIn('主证据已改变', self.action('reuse', '--check', fail=True))

    def test_shared_index_survives_two_writers(self):
        jobs = []
        for key in ['first-run', 'next-run']:
            p = self.batch / (key + '.json')
            self.make_note(key, p)
            jobs.append(subprocess.Popen([*self.cli, 'learn', 'demo', p.name], cwd=self.root,
                                         text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT))
        for proc in jobs:
            output = proc.communicate(timeout=25)[0]
            self.assertEqual(proc.returncode, 0, output)
        self.assertEqual(self.query('--check')['cards'], 3)


if __name__ == '__main__':
    unittest.main()
