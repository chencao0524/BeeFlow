"""Exercise the shared CLI only, in a disposable hub and unconfigured projects."""
import base64
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess as sp
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=')


def read(p):
    return json.loads(p.read_text(encoding='utf-8'))


def write(p, obj):
    p.write_text(json.dumps(obj, ensure_ascii=False), encoding='utf-8')


def snapshot(root):
    return {p.relative_to(root): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob('*') if p.is_file()}


class Handoff(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        top = Path(temp.name).resolve()
        self.project = top / '外部 工程'
        self.project.mkdir()
        self.hub = top / 'BeeFlow'
        self.space = self.hub / 'workspace'
        self.lib = self.space / 'docs/film-library'
        (self.lib / 'cases').mkdir(parents=True)
        (self.space / 'batches').mkdir()
        (self.space / 'README.md').write_text('# 原有索引\n', encoding='utf-8')
        (self.hub / 'scripts').mkdir()
        for p in ['beeflow', 'scripts/film.py', 'scripts/film_library.py', 'scripts/film_handoff.py',
                  'scripts/film_package.py', 'workspace/docs/film-library/viewer.html.in']:
            shutil.copy2(ROOT / p, self.hub / p)
        shutil.copytree(ROOT / 'workspace/templates/film', self.space / 'templates/film')
        self.cli = [str(self.hub / 'beeflow'), 'film']
        base = self.space / 'batches/known'
        base.mkdir()
        (base / 'image.png').write_bytes(PNG)
        (base / 'review.md').write_text('存量样本', encoding='utf-8')
        refs = {'对照': 'review.md'}
        write(self.lib / 'cases/known.json', dict(
            id='known', batch='known', title='存量', edition='1', date='2026-01-01',
            status='制作复核', intro='字形', basis='试排', sample='image.png', poster='image.png',
            sha256=hashlib.sha256(PNG).hexdigest(), refs=refs, cards=[dict(
                id='old-type', title='字形', stage='交付', tags=['排版'], styles=['字幕'],
                image='image.png', seen='很小', use='放大字号', test='缩小看', limit='仅横屏', refs=refs)]))
        self.call('reuse', '--build')
        self.before = snapshot(self.hub)

    def call(self, *args, fail=False, text=''):
        r = sp.run(self.cli + list(args) + ['--json'], cwd=self.project,
                   input=text, capture_output=True, text=True)
        self.assertNotIn('Traceback', r.stderr, r.stderr)
        self.assertEqual(r.returncode != 0, fail, r.stdout + r.stderr)
        return json.loads(r.stdout) if r.stdout else r.stderr

    def hand(self, *args, **kwargs):
        return self.call('handoff', *args, **kwargs)

    def create(self, key='trial-01', state='制作复核', revisit=False):
        data = self.hand('new', key)
        self.folder = Path(data['package'])
        self.note = Path(data['lesson'])
        self.review = Path(data['review'])
        self.image = self.note.parent / 'one.png'
        self.image.write_bytes(PNG)
        self.review.write_text('01 版第 1 帧与 02 版第 1 帧比较。', encoding='utf-8')
        Path(data['handoff']).write_text('# 仅本地复核', encoding='utf-8')
        self.obj = read(self.note)
        self.obj.update(title='测试', edition='A 版', status=state, basis='本地逐帧', intro='轮廓',
                        sample='artifacts/runs/run-01/qa/one.png')
        self.card = self.obj['cards'][0]
        self.card.update(title='检查停滞', tags=['录屏', '卡顿'], cues=['网页点击'],
                         stage='动作', styles=['录屏'], seen='第 1 秒停滞', use='逐帧回读时间戳',
                         test='按帧计数', limit='仅测试', image=self.obj['sample'])
        if revisit:
            self.obj.update(cards=[], uses={'trial-01-m01': dict(outcome='调整', note='新版本',
                                                               proof='docs/复核.md')})
        write(self.note, self.obj)

    def seal(self):
        self.ticket = Path(self.hand('pack', self.folder)['ticket'])
        return self.ticket

    def submit(self):
        return self.hand('receive', self.seal(), '--apply')

    def test_exchange_and_independent_readback(self):
        self.assertFalse(list(self.project.iterdir()))
        self.create()
        trial = self.hand('pack', self.folder, '--dry-run')
        self.assertNotIn('receipt', trial)
        self.assertFalse((self.folder / 'SHA256SUMS').exists())
        self.seal()
        self.assertEqual(self.ticket, self.seal())
        self.assertEqual(self.hand('list', self.project)['tickets'], [str(self.ticket)])
        self.assertEqual(self.hand('check', self.ticket)['manifest_sha256'], trial['manifest_sha256'])
        self.hand('status', self.project.name, 'trial-01', fail=True)
        self.assertEqual(self.hand('receive', self.ticket)['added'], dict(cases=1, cards=1, uses=0))
        self.assertEqual(self.before, snapshot(self.hub))
        source = snapshot(self.project)
        report = self.hand('receive', self.ticket, '--apply')
        self.assertEqual(report['state'], '已入库')
        after = snapshot(self.hub)
        self.assertTrue(self.hand('receive', self.ticket, '--apply')['replay'])
        self.assertEqual(after, snapshot(self.hub))
        self.assertEqual(source, snapshot(self.project))
        self.folder.parent.rename(self.project / 'offline')
        self.assertEqual(self.hand('status', self.project.name, 'trial-01'), report)
        self.assertEqual(len(self.call('reuse', '--project', self.project.name, '录屏', '卡顿')), 1)
        self.assertEqual(self.call('reuse', '无关'), [])
        brief = dict(shots=[dict(id='open', medium='live', motion='网页点击')])
        self.assertIn('trial-01-m01', [row['id'] for row in
                      self.call('reuse', '--brief', '-', text=json.dumps(brief))])
        self.assertEqual(self.call('reuse', '--check')['cards'], 2)

    def test_feedback_only_and_unknown_source(self):
        self.create('feedback', revisit=True)
        self.hand('pack', self.folder, '--dry-run', fail=True)
        folder = self.folder
        self.create()
        self.submit()
        self.folder = folder
        self.assertEqual(self.submit()['added'], dict(cases=1, cards=0, uses=1))
        row, = self.call('reuse', '--case', 'feedback')
        self.assertEqual(row['history'][0]['outcome'], '调整')

    def test_drafts_stay_out_of_recommendations(self):
        self.create(state='待验证')
        self.assertEqual(self.submit()['state'], '待验证')
        self.assertEqual(self.call('reuse', '录屏'), [])
        self.assertEqual(len(self.call('reuse', '录屏', '--trials')), 1)
        self.create('feedback', revisit=True)
        self.hand('receive', self.seal(), '--apply', fail=True)

    def test_deduplicate_even_under_new_id(self):
        self.create()
        self.submit()
        after = snapshot(self.hub)
        self.create('trial-02')
        self.card['title'] = '新标题'
        self.card['use'] += '！'
        write(self.note, self.obj)
        self.hand('pack', self.folder, '--dry-run', fail=True)
        self.hand('receive', self.seal(), '--apply', fail=True)
        self.assertEqual(snapshot(self.hub), after)

    def test_prevent_rebinding_sealed_key(self):
        self.create()
        self.submit()
        after = snapshot(self.hub)
        self.folder.parent.rename(self.project / 'preserved')
        self.create()
        self.review.write_text('新内容', encoding='utf-8')
        result = self.hand('receive', self.seal(), '--apply', fail=True)
        self.assertIn('摘要', result['reason'])
        self.assertEqual(snapshot(self.hub), after)

    def test_inventory_and_ticket_change(self):
        self.create()
        self.seal()
        orig = read(self.ticket)
        for fields in ({'source_project': 'test'}, {'package_dir': '..'}, {'entries': []},
                       {'file_count': True}, {'format': 'oops'}):
            write(self.ticket, dict(orig, **fields))
            self.hand('receive', self.ticket, '--apply', fail=True)
        write(self.ticket, orig)
        extra = self.folder / 'extra.txt'
        extra.write_text('another', encoding='utf-8')
        self.hand('receive', self.ticket, '--apply', fail=True)
        extra.unlink()
        self.image.unlink()
        self.hand('check', self.ticket, fail=True)
        self.image.write_bytes(PNG + b'different')
        self.hand('receive', self.ticket, '--apply', fail=True)
        self.assertEqual(snapshot(self.hub), self.before)

    def test_forbidden_material_and_links(self):
        self.create()
        review = self.review.read_bytes()
        for text in ['{{未填}}', 'Cookie: xxxx', '?signature=abc', 'ACCESS_TOKEN = demo', 'Authorization%3A%20value']:
            self.review.write_text(text, encoding='utf-8')
            self.hand('pack', self.folder, fail=True)
        self.review.write_bytes(review)
        for name in ['.env', 'extra.py', 'unsigned.json', 'x.png', 'loose.txt']:
            extra = self.review.parent / name
            extra.write_text('x', encoding='utf-8')
            self.hand('pack', self.folder, fail=True)
            extra.unlink()
        extra = self.review.parent / 'alias.png'
        extra.symlink_to(self.image)
        self.hand('pack', self.folder, fail=True)
        extra.unlink()
        os.link(self.image, extra)
        self.hand('pack', self.folder, fail=True)
        self.assertFalse((self.folder / 'SHA256SUMS').exists())

    def test_schema_bad_refs_and_classification(self):
        self.hand('new', '../escape', fail=True)
        self.create()
        self.hand('new', 'trial-01', fail=True)
        for obj in [dict(self.obj, sample='../x.png'), dict(self.obj, origin={}), dict(self.obj, cards=[]),
                    dict(self.obj, status='通过'), dict(self.obj, cards=[self.card, self.card]),
                    dict(self.obj, cards=[dict(self.card, stage='其他')])]:
            write(self.note, obj)
            self.hand('pack', self.folder, fail=True)
        self.note.write_text('{"id":1,"id":2}', encoding='utf-8')
        self.hand('pack', self.folder, fail=True)
        del self.card['stage']
        write(self.note, self.obj)
        self.hand('pack', self.folder, '--dry-run', fail=True)
        self.assertFalse((self.folder / 'SHA256SUMS').exists())

    def test_audit_and_append_only_handoff(self):
        self.create()
        status = self.submit()
        root = self.space / 'batches/trial-01'
        with (root / 'handoff.md').open('a') as f:
            f.write('\nLater production note')
        self.call('reuse', '--check')
        for p in [root / 'docs/复核.md', root / 'handoff.md', self.lib / 'cases/trial-01.json',
                  self.hub / status['receipt']]:
            content = p.read_bytes()
            if p.name.endswith('.json'):
                write(p, dict(read(p), extra='changed'))
            else:
                p.write_text('changed', encoding='utf-8')
            self.call('reuse', '--check', fail=True)
            self.hand('status', self.project.name, 'trial-01', fail=True)
            p.write_bytes(content)

    def test_concurrent_receive(self):
        self.create()
        cmd = self.cli + ['handoff', 'receive', str(self.seal()), '--apply', '--json']
        runs = [sp.Popen(cmd, stdout=sp.PIPE, stderr=sp.PIPE, cwd=self.project) for _ in range(2)]
        reports = []
        for p in runs:
            out, err = p.communicate(timeout=30)
            self.assertEqual(p.returncode, 0, err)
            reports.append(json.loads(out))
        self.assertEqual(sum(bool(r.get('replay')) for r in reports), 1)
        self.assertEqual(self.call('reuse', '--check')['cases'], 2)

    def test_rollback_if_last_install_fails(self):
        self.create()
        code = """
import os, sys
sys.path.insert(0, sys.argv[1])
import film_handoff as hand
original = os.link
def interrupted(src, dst):
    if src.name == 'receipt.tmp':
        raise OSError('interrupted')
    return original(src, dst)
os.link = interrupted
try:
    hand.receive(sys.argv[2], True)
except OSError as e:
    assert str(e) == 'interrupted', e
else:
    raise AssertionError('must fail')
"""
        sp.run(['/usr/bin/python3', '-I', '-B', '-c', code, str(self.hub / 'scripts'), str(self.seal())],
               cwd=self.project, check=True)
        self.assertEqual(snapshot(self.hub), self.before)
        self.assertEqual(self.call('reuse', '--check')['cases'], 1)
        self.assertEqual(self.submit()['catalog']['cases'], 2)
