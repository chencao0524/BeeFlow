import importlib.util
import json
import tempfile
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


def load_sources():
    path = ROOT / 'scripts/topic_sources.py'
    spec = importlib.util.spec_from_file_location('topic_sources_test', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TopicSources(unittest.TestCase):
    def test_default_and_chinese_aliases(self):
        sources = load_sources()
        self.assertEqual(sources.normalize_source('douyin'), 'douyin')
        self.assertEqual(sources.normalize_source('视频号'), 'wechat')
        self.assertEqual(sources.normalize_source('微博热点'), 'weibo')
        self.assertEqual(sources.normalize_source('X热点'), 'x')
        self.assertEqual(sources.normalize_source('全网'), 'all')
        self.assertEqual(sources.source_keys('all'), ['douyin', 'wechat', 'weibo', 'bilibili', 'x'])

    def test_rejects_unknown_source(self):
        sources = load_sources()
        with self.assertRaises(ValueError):
            sources.normalize_source('知乎')

    def test_all_is_an_explicit_five_source_scope(self):
        sources = load_sources()
        self.assertEqual(len(sources.source_keys('all')), 5)
        self.assertEqual(sources.source_label('all'), '全网')

    def test_hot_html_parser_extracts_rank_term_and_heat(self):
        path = ROOT / 'scripts/topic_fetch.py'
        spec = importlib.util.spec_from_file_location('topic_fetch_test', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        page = '''
        <h1>抖音热点</h1><div>12月31日 09:01</div>
        <table><tr><td>1</td><td>总台央视跨年晚会来了</td><td>1150w</td></tr>
        <tr><td>2</td><td>2026年最后一天</td><td>1138w</td></tr></table>
        <div>3. AI诗人演唱会你听过吗 | 771w</div>
        '''
        rows = module.parse_hot_html(page, source_key='douyin', source_url='https://example.test', captured_at='2026-12-31T01:00:00+00:00')
        self.assertEqual([row['rank'] for row in rows], [1, 2, 3])
        self.assertEqual(rows[0]['term'], '总台央视跨年晚会来了')
        self.assertEqual(rows[0]['value'], '1150w')
        self.assertEqual(rows[0]['platform'], '抖音')
        self.assertEqual(rows[0]['at'], '2026-12-31T01:00:00+00:00')

    def test_stale_current_board_is_rejected(self):
        path = ROOT / 'scripts/topic_fetch.py'
        spec = importlib.util.spec_from_file_location('topic_fetch_stale_test', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertTrue(module._stale_current_page('12月01日 09:01', max_age_hours=36))

    def test_default_fetch_builds_web_run_request_without_network(self):
        path = ROOT / 'scripts/topic_fetch.py'
        spec = importlib.util.spec_from_file_location('topic_fetch_web_request_test', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory) / 'raw-hot-board.json'
            result = module.build_snapshot(
                source='douyin', days=1, config={}, raw_dir=Path(directory) / 'raw',
                timeout=1, transport='web.run', out=out,
            )
            self.assertEqual(result['status'], 'needs_web_run')
            request = json.loads(Path(result['web_run_request']).read_text(encoding='utf-8'))
            self.assertEqual(request['transport'], 'web.run')
            self.assertEqual(request['queries'][0]['source_key'], 'douyin')
            self.assertIn('抖音', request['queries'][0]['query'])

    def test_import_web_response_normalizes_rank_heat_and_hash(self):
        path = ROOT / 'scripts/topic_fetch.py'
        spec = importlib.util.spec_from_file_location('topic_fetch_web_import_test', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        request = {
            'schema': module.WEB_RUN_SCHEMA,
            'transport': 'web.run',
            'source': 'douyin',
            'range_days': 1,
        }
        response = {
            'sources': [{
                'source_key': 'douyin',
                'url': 'https://example.test/douyin',
                'text': '抖音热榜 12月31日 09:01\n1 总台央视跨年晚会来了 1146.1万\n2 2026年最后一天 1140万',
            }]
        }
        with tempfile.TemporaryDirectory() as directory:
            snapshot = module.import_web_response(request=request, response=response, raw_dir=Path(directory) / 'raw')
            self.assertEqual(snapshot['status'], 'ok')
            self.assertEqual(snapshot['transport'], 'web.run')
            self.assertEqual(snapshot['candidate_count'], 2)
            self.assertEqual(snapshot['candidates'][0]['rank'], 1)
            self.assertTrue(snapshot['source_snapshots']['douyin']['raw_sha256'])

    def test_web_text_parser_handles_search_summary_markers(self):
        path = ROOT / 'scripts/topic_fetch.py'
        spec = importlib.util.spec_from_file_location('topic_fetch_web_text_test', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        rows = module._parse_web_text(
            '1 总台央视跨年晚会来了 3 🔥 1146.1万\n'
            '2 2026年最后一天 1140万\n'
            '| 3 | 听永乐大钟108响迎新年 | 938w |',
            source_key='douyin', source_url='https://example.test', captured_at='now',
        )
        self.assertEqual([row['rank'] for row in rows], [1, 2, 3])
        self.assertEqual(rows[0]['term'], '总台央视跨年晚会来了')

    def test_import_web_does_not_claim_historical_range_without_all_dates(self):
        path = ROOT / 'scripts/topic_fetch.py'
        spec = importlib.util.spec_from_file_location('topic_fetch_web_range_test', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        request = module.build_web_run_request(
            source='douyin', days=3, out=Path('/tmp/raw.json'), raw_dir=Path('/tmp/raw'),
        )
        response = {'sources': [{
            'source_key': 'douyin',
            'url': 'https://example.test/douyin',
            'date': request['queries'][0]['date'],
            'text': f"{request['queries'][0]['date']}\n1 只覆盖一天的榜单 100万",
        }]}
        with tempfile.TemporaryDirectory() as directory:
            snapshot = module.import_web_response(request=request, response=response, raw_dir=Path(directory) / 'raw')
            self.assertEqual(snapshot['status'], 'partial')
            self.assertEqual(snapshot['source_snapshots']['douyin']['status'], 'partial')
            self.assertEqual(len(snapshot['source_snapshots']['douyin']['required_dates']), 3)

    def test_request_intent_routes_reference_and_hotboard(self):
        path = ROOT / 'scripts/topic_intent.py'
        spec = importlib.util.spec_from_file_location('topic_intent_test', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        hot = module.compile_intent('最近3天抖音热点，做5条视频')
        self.assertEqual(hot['kind'], 'hotboard')
        self.assertEqual(hot['source'], 'douyin')
        self.assertEqual(hot['range_days'], 3)
        self.assertEqual(hot['requested_count'], 5)
        self.assertEqual(hot['count_policy'], 'explicit')
        reference = module.compile_intent('参考这个视频做一条 https://example.test/video/123')
        self.assertEqual(reference['kind'], 'reference')
        self.assertEqual(reference['reference_urls'], ['https://example.test/video/123'])
        lecture = module.compile_intent('给你这段文案和一个参考视频，做成课件视频 https://example.test/lecture')
        self.assertEqual(lecture['kind'], 'lecture')
        self.assertEqual(lecture['reference_mode'], 'study_and_create')
        self.assertEqual(lecture['requested_count'], 1)

    def test_high_level_router_builds_ordered_capabilities(self):
        path = ROOT / 'scripts/request_router.py'
        spec = importlib.util.spec_from_file_location('request_router_test', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        plan = module.build_plan('最近3天抖音热点，选5个主题并制作视频，最后做技术审查')
        names = [row['name'] for row in plan['capabilities']]
        self.assertEqual(names[:3], ['topic_fetch', 'topic_select', 'visual_reference_study'])
        self.assertIn('video_produce', names)
        self.assertIn('technical_qa', names)
        self.assertTrue(plan['execution_policy']['deterministic_cli_first'])


if __name__ == '__main__':
    unittest.main()
