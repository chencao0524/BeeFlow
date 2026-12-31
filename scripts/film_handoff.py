"""Accept a v1 handoff into the native film library. One locked decision per package."""
import csv
from datetime import datetime
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
from urllib.parse import quote

import film_library as lib
import film_package as pkg
from film_library import check, digest, local, related

RECEIPTS = lib.LIB / 'receipts'
BATCHES = lib.SPACE / 'batches'


def path_for(source, key):
    return local(RECEIPTS, pkg.component(source) + '/' + pkg.token(key) + '.json')


def rel(p):
    return p.relative_to(lib.ROOT).as_posix()


def totals(records):
    return dict(cases=len(records), cards=sum(len(r['cards']) for r in records),
                uses=sum(len(r.get('uses', {})) for r in records))


def summary(ticket):
    entries = ticket['entries']
    return dict(source_project=ticket['source_project'], package_id=ticket['package_id'],
                manifest_sha256=ticket['manifest_sha256'], files=ticket['file_count'],
                cases=len(entries), cards=sum(len(e['cards']) for e in entries),
                uses=sum(len(e['uses']) for e in entries))


def candidate(root, ticket, known):
    existing = {d['id']: d for d in known}
    prior = [c for d in known for c in d['cards']]
    additions, roots, items = [], {}, []
    origin = {k: ticket[k] for k in ('source_project', 'package_id')}
    for entry in ticket['entries']:
        batch = root / 'batches' / entry['batch']
        cid = entry['case_id']
        draft = pkg.load(local(batch, entry['lesson']))
        old = existing.get(cid)
        if old:
            draft.setdefault('date', old['date'])
        record = lib.prepare(draft, batch, known)
        # Do not silently bind a decision to a changed file between checks.
        check(record['id'] == cid and record['sha256'] == entry['primary_sha256'], '来源已变化 ' + cid)
        item = dict(entry, state='重复跳过' if old else '待收', related={},
                    classes={c['id']: [c['stage'], c['styles']] for c in record['cards']})
        if old:
            check(record == {k:v for k,v in old.items() if k != 'origin'},
                  '案例同号异文，保留原件 ' + cid)
        else:
            for card in record['cards']:
                item['related'][card['id']] = related(card, prior)
                prior.append(card)
            record['origin'] = origin
            additions.append(record)
            roots[batch.name] = batch
        items.append(item)
    records, _ = lib.catalog(verify=True, additions=additions, batch_dirs=roots)
    return additions, roots, items, records


def verify_receipt(path, records):
    """No dependency on outbox or source project. Validate immutable evidence."""
    data = pkg.load(path)
    verify_data(data, path, records)
    return data


def receipt_hash(data):
    body = {k: v for k, v in data.items() if k != 'receipt_sha256'}
    return sha256(json.dumps(body, ensure_ascii=False, sort_keys=True,
                             separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def verify_data(data, path, records):
    check(data.get('receipt_sha256') == receipt_hash(data), '回执摘要不一致 ' + path.name)
    check(data['format'] == 'beeflow-film-receipt/v1' and
          path_for(data['source_project'], data['package_id']) == path, '回执与来源、编号不符')
    current = {d['id']:d for d in records}
    check(data['items'] and data['cases'] == len(data['items']), '回执项目数不符')
    for r in data['items']:
        cid = pkg.token(r['case_id'])
        case = current.get(cid)
        check(case and case['batch'] == r['batch'] and case['sha256'] == r['primary_sha256']
              and case['status'] == r['status'] and [c['id'] for c in case['cards']] == r['cards']
              and sorted(case.get('uses', {})) == r['uses']
              and digest(local(lib.LIB / 'cases', cid + '.json')) == r['case_sha256'],
              '已收案例与回执不符 ' + cid)
    check(data['batch_files'] == sum(p.startswith('batches/') for p in data['evidence']),
          '回执与接收材料数不一致')
    for name, value in data['evidence'].items():
        p = local(lib.SPACE, name)
        check(p.is_file(), '已收证据已缺失 ' + name)
        if name in data['handoff_lengths']:
            # Preserve the original intake but permit agents to append later progress.
            check(p.name == 'handoff.md', '仅允许在批次交接后续写')
            with p.open('rb') as f:
                actual = sha256(f.read(data['handoff_lengths'][name])).hexdigest()
        else:
            actual = digest(p)
        check(actual == value, '已收证据与回执不符 ' + name)


def verify_all(records):
    expected = {}
    for r in records:
        if 'origin' in r:
            path = path_for(r['origin']['source_project'], r['origin']['package_id'])
            expected.setdefault(path, set()).add(r['id'])
    found = set(local(lib.LIB, 'receipts').glob('*/*.json'))
    check(expected.keys() <= found, '缺少来源回执，请核对 receipts')
    for path in sorted(found):
        data = verify_receipt(path, records)
        check(expected.get(path, set()) == {i['case_id'] for i in data['items'] if i['state'] != '重复跳过'},
              '回执列出的新案例与经验库不符 ' + path.name)
    return len(found)


def verify_live():
    known, _ = lib.catalog(verify=True)
    lib.build(known)
    verify_all(known)
    return known


def readme_update(before, batches, date, link):
    """Preserve the existing table, including rows maintained by other agents."""
    text = before.decode('utf-8')
    if not batches:
        return before
    lines = text.splitlines(keepends=True)
    sep = next((i for i, line in enumerate(lines) if line.startswith('| --- | --- | --- | --- | --- |')), None)
    if sep is None:
        lines.extend(['\n## 跨项目接收\n\n', '| 批次 ID | 主题 | 记录 | 日期 | 回执 |\n',
                      '| --- | --- | --- | --- | --- |\n'])
        sep = len(lines)-1
    for batch_id, part in sorted(batches.items()):
        target = 'batches/' + batch_id + '/handoff.md'
        check('](' + target + ')' not in text, '索引已有同名批次 ' + batch_id)
        cases = ' · '.join('[{}](docs/film-library/cases/{}.json)'.format(k, k) for k in part)
        lines.insert(sep+1, f'| [{batch_id}]({target}) | 视频制作经验 | {cases} | {date} | [接收回执]({link}) |\n')
    return ''.join(lines).encode('utf-8')


def package_files(root, files, fresh, staging):
    """Copy only manifested batch files. Check their destination bytes."""
    result = {}
    for name, expected in files.items():
        parts = Path(name).parts
        if parts[0] != 'batches':
            continue
        source = local(root, name)
        if parts[1] in fresh:
            target = staging / name
            target.parent.mkdir(parents=True, exist_ok=True)
            pkg.regular(source)
            with source.open('rb') as src, target.open('xb') as dst:
                shutil.copyfileobj(src, dst)
            pkg.inspect_file(target)
        else:
            target = local(lib.SPACE, name)
        check(target.is_file(), '缺少同名批次材料 ' + name)
        actual = digest(target)
        if name.endswith('/handoff.md') and parts[1] not in fresh and actual != expected:
            # The first intake appends a receipt link to the producer's handoff.
            original = source.read_bytes()
            check(sha256(original).hexdigest() == expected and target.read_bytes().startswith(original),
                  '重复案例交接内容有变化 ' + name)
        else:
            check(actual == expected, '同名文件变化或复制失败 ' + name)
        result[name] = actual
    return result


def publish(stage, fresh, records, receipt, path, before, after):
    """Exclusive creates, rollback on error, receipt last. Never replace an old batch or case."""
    readme = lib.SPACE / 'README.md'
    index = lib.LIB / 'index.html'
    original_index = index.read_bytes()
    new_index = lib.page(records).encode('utf-8')
    gallery = lib.LIB / 'showcase.html'
    old_gallery = gallery.read_bytes() if lib.resources() and gallery.is_file() else None
    new_gallery = None
    files = []
    folders = []

    def install(src, dest):
        # src and dest share a filesystem. Never overwrite an existing file.
        os.link(src, dest)
        files.append((src, dest))

    def replace(p, old, new):
        if old == new:
            return
        check(p.read_bytes() == old, '写入期间已有其他改动，保留原文件 ' + p.name)
        temp = stage / ('replace-' + p.name)
        temp.write_bytes(new)
        temp.replace(p)

    try:
        for batch in fresh:
            dest = local(BATCHES, batch)
            source = stage / 'batches' / batch
            dest.mkdir()
            folders.append(dest)
            for p in sorted(source.rglob('*')):
                target = dest / p.relative_to(source)
                if p.is_dir():
                    target.mkdir()
                    folders.append(target)
                else:
                    install(p, target)
        for part in fresh.values():
            for cid in part:
                install(stage / (cid + '.json'), local(lib.LIB / 'cases', cid + '.json'))
        final, count = lib.catalog(verify=True)
        check(final == records, '正式记录与预检不符')
        if fresh:
            lib.build(final, write=True)
            if old_gallery is not None:
                new_gallery = gallery.read_bytes()
        lib.build(final)
        replace(readme, before, after)
        receipt['catalog'] = dict(totals(final), files=count)
        receipt['checks'] = dict(inventory=True, learn=True, copied=True, build=True, reuse_check=True)
        receipt['received_at'] = datetime.now().astimezone().isoformat(timespec='seconds')
        receipt['handoff_lengths'] = {name: local(lib.SPACE, name).stat().st_size
                                      for name in receipt['evidence'] if name.endswith('/handoff.md')}
        receipt['receipt_sha256'] = receipt_hash(receipt)
        # No mutable state after the receipt is committed.
        verify_data(receipt, path, final)
        receipt_src = stage / 'receipt.tmp'
        receipt_src.write_bytes(lib.case_bytes(receipt))
        path.parent.mkdir(parents=True, exist_ok=True)
        install(receipt_src, path)
    except BaseException:
        for src, dest in reversed(files):
            if dest.exists() and dest.samefile(src):
                dest.unlink()
        for folder in reversed(folders):
            try:
                folder.rmdir()
            except OSError:
                pass  # Preserve any material another writer left in a new directory.
        if index.read_bytes() == new_index:
            replace(index, new_index, original_index)
        if new_gallery is not None and gallery.read_bytes() == new_gallery:
            replace(gallery, new_gallery, old_gallery)
        if readme.read_bytes() == after:
            replace(readme, after, before)
        raise


def commit(root, files, receipt, path, additions, records):
    by_id = {case['id']:case for case in records}
    fresh = {}
    for record in additions:
        fresh.setdefault(record['batch'], []).append(record['id'])
    date = datetime.now().astimezone().date().isoformat()
    readme = local(lib.SPACE, 'README.md')
    before = readme.read_bytes()
    link = quote(path.relative_to(lib.SPACE).as_posix())
    after = readme_update(before, fresh, date, link)
    with tempfile.TemporaryDirectory(dir=lib.SPACE, prefix='.handoff-') as tmp:
        stage = Path(tmp)
        evidence = package_files(root, files, fresh, stage)
        for batch, case_ids in fresh.items():
            name = f'batches/{batch}/handoff.md'
            summary = ' · '.join(f'[{cid}](../../docs/film-library/cases/{cid}.json)（{by_id[cid]["status"]}）'
                                 for cid in case_ids)
            with (stage / name).open('a', encoding='utf-8') as fp:
                fp.write(f'\n\n## BeeFlow 接收 · {date}\n\n{summary}\n\n'
                         f'[本机接收回执](../../{link}) · 上文保留交接时的记录。'
                         '制作经验供复用，素材和发布权限按新项目另行核对。\n')
            evidence[name] = digest(stage / name)
        for item in receipt['items']:
            cid = item['case_id']
            record = by_id[cid]
            if item['state'] == '重复跳过':
                saved = local(lib.LIB / 'cases', cid + '.json')
            else:
                saved = stage / (cid + '.json')
                saved.write_bytes(lib.case_bytes(record))
                item['state'] = '待验证' if item['status'] == '待验证' else '已入库'
            item['case_sha256'] = digest(saved)
            for name in record.get('assets', {}).values():
                evidence['assets/' + name] = digest(local(lib.SPACE / 'assets', name))
        receipt['evidence'] = evidence
        receipt['state'] = ('重复跳过' if not additions else
                            '已入库' if all(c['status'] != '待验证' for c in additions) else
                            '待验证' if all(c['status'] == '待验证' for c in additions) else '部分待验证')
        publish(stage, fresh, records, receipt, path, before, after)


def status(source, key, records):
    path = path_for(source, key)
    check(path.is_file(), '未找到正式回执，不能据此认定已入库')
    return verify_receipt(path, records)


def receive(ticket_path, apply):
    root, ticket, files = pkg.verify(ticket_path)
    return process(root, ticket, files, apply)


def process(root, ticket, files, apply):
    path = path_for(ticket['source_project'], ticket['package_id'])
    with lib.locked(apply):
        known = verify_live()
        if path.exists():
            prior = verify_receipt(path, known)
            check(prior['manifest_sha256'] == ticket['manifest_sha256'],
                  '同一来源和包编号的摘要已变化，保留原件。请用新包编号')
            return dict(prior, replay=True, operation='重复跳过')
        additions, roots, items, records = candidate(root, ticket, known)
        fresh = set(roots)
        for name, value in files.items():
            if name.startswith('batches/') and Path(name).parts[1] not in fresh:
                package_files(root, {name:value}, fresh, None)
        report = dict(summary(ticket), format='beeflow-film-receipt/v1',
                      protocol=ticket['format'], state='预检通过，待收', items=items,
                      before=totals(known), added=totals(additions),
                      batch_files=sum(name.startswith('batches/') for name in files),
                      excluded=[name for name in files if not name.startswith('batches/')])
        if apply:
            report['receipt'] = rel(path)
            commit(root, files, report, path, additions, records)
        return report


def args(group):
    cmd = group.add_parser('handoff', help='跨项目提交与接收，入口见 BeeFlow/README.md')
    sub = cmd.add_subparsers(dest='action', required=True)

    def action(name, helptext):
        p = sub.add_parser(name, help=helptext, description=helptext)
        p.add_argument('--json', action='store_true', help='输出核对结果和编号')
        p.set_defaults(run_library=cli)
        return p

    action('new', '从当前来源项目目录创建交接草稿').add_argument('id')
    pack = action('pack', '核验专用交接目录，生成 v1 交接单，状态仍为待收')
    pack.add_argument('package')
    pack.add_argument('--id', help='默认用目录名作为包编号')
    pack.add_argument('--dry-run', action='store_true', help='封包前对正式库查重和归类，不生成清单或交接单')
    action('list', '只列出指定来源项目的发件箱').add_argument('project', nargs='+')
    action('check', '核对 v1 交接单和材料，不写入').add_argument('ticket')
    take = action('receive', '对照正式库查重、归类和预检。核对证据与授权后用 --apply 归档')
    take.add_argument('ticket')
    mode = take.add_mutually_exclusive_group()
    mode.add_argument('--dry-run', action='store_true', help='只读，默认')
    mode.add_argument('--apply', action='store_true', help='写入正式库、回读并留回执')
    result = action('status', '从正式库查回执和已收证据，无需原项目')
    result.add_argument('source')
    result.add_argument('id')


def run(a):
    if a.action == 'new':
        return pkg.start(a.id)
    if a.action == 'list':
        return dict(tickets=[t for p in a.project for t in pkg.outbox(p)])
    if a.action in ('pack', 'check'):
        if a.action == 'pack':
            if a.dry_run:
                root = pkg.clean(a.package)
                data, files = pkg.describe(root, pkg.token(a.id or root.name), draft=True)
                report = process(root, data, files, False)
                if not report.get('replay'):
                    report['state'] = '草稿预检通过，未封包'
                return report
            path, data = pkg.pack(a.package, a.id)
        else:
            path = pkg.clean(a.ticket)
            _, data, _ = pkg.verify(path)
        return dict(summary(data), ticket=str(path), state='待收' if a.action == 'pack' else '文件已核验，入库以回执为准')
    if a.action == 'status':
        with lib.locked():
            return status(a.source, a.id, verify_live())
    return receive(a.ticket, a.apply)


def cli(a):
    try:
        data = run(a)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError, csv.Error) as exc:
        msg = str(exc)
        if isinstance(exc, PermissionError) and a.action == 'receive':
            msg = '无接收读写权限，请保留来源交接单，由可读写两边的助手接收。' + msg
        error = dict(state='未完成', reason=msg)
        if a.json:
            print(json.dumps(error, ensure_ascii=False))
        else:
            print('交接未完成。' + msg, file=sys.stderr)
        raise SystemExit(1)
    if a.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    elif a.action == 'list':
        for p in data['tickets']:
            print(p)
    elif a.action == 'new':
        print('已创建草稿，填写交接、复核和案例并放入真实证据')
        print(data['handoff'], data['review'], data['lesson'], sep='\n')
    else:
        print(data.get('operation', data['state']), data['source_project'], data['package_id'],
              data['files'], '个文件', data['cases'], '个案例', data['cards'], '条方法', data['uses'], '条复用')
        for item in data.get('items', []):
            print(' ', item['case_id'], item['state'], item['status'])
            for uid, (stage, styles) in item['classes'].items():
                hits = '、'.join(x['id'] for x in item['related'].get(uid, []))
                print('   ', uid, stage, ' / '.join(styles), '可比 ' + hits if hits else '')
            if item['uses']:
                print('    复用', '、'.join(item['uses']))
        print('SHA256SUMS', data['manifest_sha256'])
        if 'ticket' in data:
            print(data['ticket'])
        if 'receipt' in data:
            print(lib.ROOT / data['receipt'])
