import importlib.util
import json
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def load_checker():
    path = ROOT / 'workspace/docs/film-library/visual-reference-study/scripts/check.py'
    spec = importlib.util.spec_from_file_location('visual_reference_checker_test', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class VisualReferenceContract(unittest.TestCase):
    def base(self):
        return {
            'reference_contract': 2,
            'platform': '抖音', 'time': '2026-12-31', 'scope': '同类信息图',
            'requested_references': [],
            'searches': [{
                'id': 'search-01', 'platform': '抖音', 'query': '信息图 传播',
                'url': 'https://example.test/search', 'captured_at': '2026-12-31T01:00:00+00:00',
                'status': 'observed', 'results': [{'url': 'https://example.test/video/1'}],
            }],
            'materials': [{
                'id': 'material-01', 'kind': 'self_generated', 'path_or_url': 'artifacts/runs/key.png',
                'license_status': '自制', 'usage': '本片信息图底图', 'status': 'candidate',
            }],
            'types': ['信息图'],
            'rows': [{
                'video_id': 'video-01', 'type': '信息图', 'query': '信息图 传播',
                'url': 'https://example.test/video/1', 'author': '示例作者',
                'published': '2026-12-30', 'metrics': {'likes': '100'}, 'rating': '未显示',
                'choice': '动作清楚', 'coverage': '完整', 'observed': '画面观察',
                'hypothesis': '先展示结果', 'shot': '0-3s', 'test': '已逐帧检查',
                'pts': [0, 3], 'search_ids': ['search-01'], 'material_ids': ['material-01'],
            }],
            'tested': True,
        }

    def test_v2_requires_search_and_material_evidence(self):
        checker = load_checker()
        with tempfile.TemporaryDirectory() as temp:
            batch = Path(temp) / 'batch'
            path = batch / 'docs' / 'visual.json'
            path.parent.mkdir(parents=True)
            proof = batch / 'artifacts' / 'proof.txt'
            proof.parent.mkdir(parents=True)
            proof.write_text('evidence', encoding='utf-8')
            data = self.base()
            data['rows'][0]['proof'] = 'artifacts/proof.txt'
            path.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
            self.assertEqual(checker.check(path, tested=True), [])
            data['searches'] = []
            path.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
            self.assertTrue(any('searches' in error for error in checker.check(path, tested=True)))


if __name__ == '__main__':
    unittest.main()
