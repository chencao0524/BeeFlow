"""Offline smoke and negative tests for the shared resource view."""
from pathlib import Path
from hashlib import sha256
import importlib.util
import json
import tempfile
import unittest


def load_file(name):
    f = Path(__file__).resolve().parents[1] / 'scripts' / (name + '.py')
    spec = importlib.util.spec_from_file_location(name, f)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestAssets(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.a = load_file('film_assets')
        self.lib = load_file('film_library')
        self.lib.SPACE = Path(self.tmp.name).resolve()
        self.lib.LIB = self.lib.SPACE / 'docs' / 'film-library'
        self.dir = self.lib.LIB / 'resources'
        self.dir.mkdir(parents=True)
        (self.lib.SPACE / 'one.jpg').write_bytes(b'example')
        self.row = dict(id='fly-through', group='动效', title='街角透视', state='自制示意',
                        use='检查前景', desc='运镜', license='演示', ready=True, tags=['透视'],
                        also=['Skill 与工具'], poster='one.jpg')
        self.ref = dict(self.row, id='pkg', ready=False, title='透视模版', state='待领', group='视频模板')
        self.seed([self.row, self.ref])

    def seed(self, items):
        (self.dir/'set.json').write_text(json.dumps(items), encoding='utf8')

    def engines(self):
        self.seed([dict(self.row,group='Skill 与工具',id=i,title=i,tags=['信息图'])
                   for i in self.a.ENGINES] + [
                       dict(self.row,group='视频模板',id='hf-wall',tags=['信息图'],tools=['tool-hyperframes']),
                       dict(self.row,group='视频模板',id='mg-685275',tags=['信息图'])])

    def test_routes_follow_visual_brief_and_leave_history_out(self):
        self.engines()
        brief=dict(checks=[dict(skin='竖屏信息图')], forbidden=['三维'], sources=['Remotion'])
        original=json.dumps(brief)
        hint=self.a.recommend(self.lib,[],brief)
        self.assertIn('二维首选',hint)
        self.assertIn('#hf-wall)',hint)
        self.assertNotIn('#tool-blender-cycles)',hint)
        self.assertNotIn('#local-remotion-player)',hint)
        self.assertNotIn('#mg-685275)',hint)
        self.assertEqual(original,json.dumps(brief))
        self.assertNotIn('制作选型建议',self.a.recommend(self.lib,[],dict(subject='信息图制作工具')))

    def test_mixed_shots_and_manual_choice(self):
        self.engines()
        hint=self.a.recommend(self.lib,[],dict(shots=[dict(motion='纸艺翻页'),dict(layout='复杂数据联动'),dict(style='图文口播')]))
        self.assertLess(hint.index('#tool-hyperframes)'),hint.index('#local-remotion-player)'))
        self.assertIn('#tool-blender-cycles)',hint)
        for choice in ('local-remotion-player','hf-wall','mg-685275'):
            hint=self.a.recommend(self.lib,[],dict(checks=[dict(library_ids=[choice],skin='信息图')]))
            self.assertEqual(hint.count('#'+choice+')'),1)
            self.assertNotIn('制作选型建议',hint)
            self.assertNotIn('#tool-hyperframes)',hint)
        hint=self.a.recommend(self.lib,[],dict(library_ids=['local-remotion-player'],shots=[dict(style='二维')]))
        self.assertEqual(hint.count('#local-remotion-player)'),1)
        self.assertNotIn('#tool-hyperframes)',hint)

    def test_non_ready_engine_is_never_auto_selected(self):
        self.seed([dict(self.ref,id='tool-hyperframes',group='Skill 与工具',tags=['信息图'])])
        self.assertNotIn('tool-hyperframes',self.a.recommend(self.lib,[],dict(style='信息图')))

    def test_ignore_file_names_and_per_shot_exclusions(self):
        self.seed([self.row,dict(self.row,id='post-ffmpeg',tags=['PTS'])])
        brief=dict(script='docs/film/scripts.json',checks=[dict(forbidden=['透视'],sources=['透视'])])
        hint=self.a.recommend(self.lib,[],brief)
        self.assertNotIn('post-ffmpeg',hint)
        self.assertNotIn('fly-through',hint)
        self.assertIn('post-ffmpeg',self.a.recommend(self.lib,[],dict(quality='复核 PTS')))

    def test_cross_tags_and_explicit_references(self):
        rows = self.a.catalog(self.lib, [], True)
        self.assertEqual(self.a.matches(self.lib, rows, ['透视'], 'Skill 与工具', True), [self.row])
        self.assertEqual(len(self.a.matches(self.lib, rows, ['透视'])), 2)
        self.assertEqual(self.a.matches(self.lib, rows, ['透视'], '视频模板', True), [])
        self.assertNotIn('pkg', self.a.recommend(self.lib, [], {'style':'透视'}))
        hint = self.a.recommend(self.lib, [], dict(shots=[dict(library_ids=['pkg','pkg'])], style='透视'))
        self.assertEqual(hint.count('#pkg)'), 1)
        self.assertIn('仅参考', hint)
        self.assertIn('fly-through', hint)
        with self.assertRaisesRegex(ValueError, '素材编号未找到'):
            self.a.recommend(self.lib, [], dict(checks=[dict(library_ids=['x'])]))

    def test_ppt_template_local_attachment(self):
        import hashlib
        p=self.lib.SPACE/'deck.pptx'
        p.write_bytes(b'example')
        t=dict(self.row,group='PPT 模板',links={'原件':p.name})
        self.seed([t])
        with self.assertRaisesRegex(ValueError,'需要模板分类与校验值'):
            self.a.catalog(self.lib,[],True)
        t['link_digests']={'原件':hashlib.sha256(p.read_bytes()).hexdigest()}
        self.seed([t])
        rows=self.a.catalog(self.lib,[],True)
        self.assertEqual(self.a.matches(self.lib,rows,['透视'],'PPT 模板',True),[t])
        p.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'附件版本已变更'):
            self.a.catalog(self.lib,[],True)
        self.seed([dict(t,links={'原件':'deck.pptm'})])
        with self.assertRaisesRegex(ValueError,'不支持'):
            self.a.catalog(self.lib,[])

    def test_excluded_template_cannot_restore_stale_package(self):
        excluded=dict(self.ref, blocked=True, state='已排除')
        self.seed([excluded])
        hint=self.a.recommend(self.lib, [], dict(library_ids=['pkg']))
        self.assertIn('不可选用', hint)
        self.assertNotIn('#pkg)', hint)
        for patch in (dict(ready=True),dict(links={'原包':'pkg.motion'}),dict(work='saved')):
            self.seed([dict(excluded, **patch)])
            with self.assertRaisesRegex(ValueError, '已排除'):
                self.a.catalog(self.lib, [])

    def test_disable_implicit_voice_and_build_relative_path(self):
        self.seed([dict(self.row, group='配音', tags=['透视','青禾'])])
        self.assertNotIn('fly-through', self.a.recommend(self.lib, [], {'style':'透视'}))
        dest = self.lib.SPACE/'batches/film/probes/one'
        self.a.attach(self.lib, [], self.lib.SPACE, dest, dict(subject='青禾'))
        saved = (self.lib.SPACE/'资源选用.md').read_text(encoding='utf8')
        self.assertIn('../../../../docs/film-library/showcase.html#fly-through', saved)

    def test_case_filter_and_backlinks(self):
        c = dict(id='trial', edition='v1', status='制作复核', title='片段', intro='动效', basis='试用',
                 batch='b', poster='p.png', sample='p.mp4', library_ids=['fly-through'],
                 cards=[dict(id='tip', stage='动作', styles=['动效'], tags=['布景'], title='线',
                             seen='透视', use='看', test='验', limit='示范', image='s.jpg')])
        self.assertEqual(list(self.a.from_cases([dict(c, status='待验证')])), [])
        _, _, case, tip = self.a.catalog(self.lib, [c])
        self.assertFalse(case['ready'])
        self.assertTrue(tip['ready'])
        self.assertEqual(tip['tools'], ['case-trial','fly-through'])
        self.assertEqual(tip['video'], 'batches/b/p.mp4')

    def test_reject_broken_or_private_resource(self):
        for change in (dict(links={'页':'../x.md'}), dict(source='https://example.com/?private=l'),
                       dict(source='https://abc@example.com/x'), dict(source='javascript:bad()'),
                       dict(poster='two.jpg'), dict(poster='two.py'), dict(ready='yes'),
                       dict(digests={'poster':'f'*64}), dict(tools=['lost']), dict(tools=['fly-through'])):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.seed([dict(self.row, **change)])
                self.a.catalog(self.lib, [], True)
        self.seed([self.row, self.row])
        with self.assertRaisesRegex(ValueError, '重复'):
            self.a.catalog(self.lib, [])

    def test_package_content_and_html_escaping(self):
        p = self.lib.SPACE / 'pack.motion'
        p.write_bytes(b'abc')
        self.seed([dict(self.ref, title='</script>', links={'官网原包':'pack.motion'},
                         hash=sha256(b'abc').hexdigest(), bytes=3)])
        file = self.lib.LIB/'showcase.html.in'
        file.write_text(self.a.MARKER+'__SHOWCASE__', encoding='utf8')
        result = self.a.page(self.lib, [])
        self.assertNotIn('</script>', result)
        self.assertEqual(json.loads(result[len(self.a.MARKER):])['items'][0]['title'], '</script>')
        p.write_bytes(b'xyz')
        with self.assertRaisesRegex(ValueError, '摘要不符'):
            self.a.page(self.lib, [])
