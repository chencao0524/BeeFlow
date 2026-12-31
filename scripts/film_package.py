"""Local v1 producer and verifier. Adapted from Test's beeflow-film-handoff.
The caller chooses the project or ticket. Never run code from a package.
"""
import csv
from datetime import date
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat
import tempfile
from urllib.parse import unquote

import film_library as lib
from film_library import check as need, digest, fields

VERSION = 'beeflow-film-handoff/v1'
OUT = 'BeeFlow-outbox'
TEXT = {'.md', '.json', '.txt', '.csv', '.srt', '.html', '.vtt', '.jsonl'}
SECRET = re.compile(
    r'''(?:access[_-]?token|refresh[_-]?token|api[_-]?key|client[_-]?secret|cookie|authorization|'''
    r'''password|passwd|x-(?:amz|goog)-(?:signature|credential)|security[_-]?token|session[_-]?id)'''
    r'''["']?\s*[:=]\s*\S|-----BEGIN [^\n]*PRIVATE KEY|bearer\s+[a-z0-9_.-]{8,}'''
    r'''|[?&](?:sig(?:nature)?|token|auth|x-signature|accesskeyid|key-pair-id|ossaccesskeyid)='''
    r'''|(?:https?|ftp)://[^/\s]+:[^/\s]+@|\bsk-(?:proj-)?[a-z0-9_-]{18,}''', re.I)


def token(value):
    need(isinstance(value, str) and re.fullmatch(lib.ID, value), '检查编号，使用小写字母、数字和短横线')
    return value


def clean(p):
    p = Path(p).absolute()
    need(p.resolve() == p, '路径含符号链接或上级目录，请使用真实路径')
    return p


def relative(name):
    need(isinstance(name, str) and name and not re.search(r'[:\\?#\x00-\x1f\x7f]', name), '文件路径无效')
    p = Path(name)
    need(not p.is_absolute() and p.parts and all(not s.startswith('.') for s in p.parts)
         and p.as_posix() == name, '拒绝隐藏文件或越界路径')
    return p


def component(name):
    need(len(relative(name).parts) == 1 and name.strip() == name, '目录名须为单个名称')
    return name


def pairs(items):
    obj = {}
    for k, v in items:
        need(k not in obj, 'JSON 中有重复键')
        obj[k] = v
    return obj


def regular(p):
    mode = clean(p).lstat()
    need(stat.S_ISREG(mode.st_mode) and mode.st_size and mode.st_nlink == 1,
         '需要非空、独立的普通文件 ' + p.name)


def safe_text(text, name):
    need('\0' not in text and not SECRET.search(unquote(text)), '疑似敏感信息或二进制内容，请先脱敏 ' + name)


def load(p):
    regular(p)
    obj = json.loads(p.read_text(encoding='utf-8'), object_pairs_hook=pairs)
    need(isinstance(obj, dict), '需要 JSON 对象 ' + p.name)
    safe_text(json.dumps(obj, ensure_ascii=False, allow_nan=False), p.name)
    return obj


def publish_once(path, content):
    clean(path)
    if path.exists():
        regular(path)
        need(path.read_bytes() == content, '已有版本不同，保留旧件并另用新编号 ' + path.name)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as folder:
        temp = Path(folder) / 'draft'
        temp.write_bytes(content)
        os.link(temp, path)


def start(key):
    base = clean(Path('output') / token(key))
    note = lib.read(lib.SPACE / 'templates/film/lesson.json')
    note['id'] = key
    note['cards'][0]['id'] = key[:67] + '-m01'
    note['refs'] = {'制作复核': 'docs/复核.md'}
    note['cards'][0]['refs'] = {'对照与结果': 'docs/复核.md'}
    base.mkdir(parents=True, exist_ok=False)
    batch = base / 'batches' / key
    qa = batch / 'artifacts/runs/run-01/qa'
    qa.mkdir(parents=True)
    (batch / 'docs').mkdir()
    (qa / 'lesson.json').write_bytes(lib.case_bytes(note))
    (batch / 'handoff.md').write_text(
        '# ' + key + '\n\n{{来源、版本、目标、保留与放弃的做法、转交范围及待补项}}\n', encoding='utf-8')
    (batch / 'docs/复核.md').write_text(
        '# 复核记录\n\n{{版本时点、配置、前后差异、复现与边界。区分实测、用户反馈和发布数据}}\n', encoding='utf-8')
    return dict(state='草稿', package=str(base), lesson=str(qa / 'lesson.json'),
                review=str(batch / 'docs/复核.md'), handoff=str(batch / 'handoff.md'))


def inspect_file(p):
    regular(p)
    suffix = p.suffix.lower()
    if suffix in TEXT:
        text = p.read_text(encoding='utf-8')
        safe_text(text, p.name)
        if suffix == '.json':
            obj = json.loads(text, object_pairs_hook=pairs)
            safe_text(json.dumps(obj, ensure_ascii=False, allow_nan=False), p.name)
        if p.name in ('lesson.json', '复核.md', 'handoff.md'):
            need('{{' not in text and text.strip(), '模板尚未填完 ' + p.name)
        return
    need(suffix in lib.THUMB | lib.VIDEO, '请只交接必要实帧、短片或文本记录 ' + p.name)
    with p.open('rb') as stream:
        head = stream.read(32)
    if suffix in ('.jpg', '.jpeg'):
        ok = head.startswith(b'\xff\xd8\xff')
    elif suffix == '.png':
        ok = head.startswith(b'\x89PNG\r\n\x1a\n')
    elif suffix == '.webp':
        ok = head.startswith(b'RIFF') and head[8:12] == b'WEBP'
    elif suffix in ('.mkv', '.webm'):
        ok = head.startswith(b'\x1aE\xdf\xa3')
    else:
        ok = head[4:8] in (b'ftyp', b'moov', b'mdat', b'wide', b'free')
    need(ok, '文件头与媒体类型不符 ' + p.name)


def examine(path, inventory, referenced):
    batch = path.parents[4]
    note = load(path)
    fields(note, 'id title edition basis intro', path.name)
    cid = token(note['id'])
    need('origin' not in note, '接收方负责记录来源，请移除 origin')
    need(note.get('batch', batch.name) == batch.name and re.fullmatch(r'[\w-]+', batch.name), '批次名不匹配')
    need(batch / 'handoff.md' in inventory, '缺少批次 handoff.md')
    if 'date' in note:
        need(date.fromisoformat(note['date']).isoformat() == note['date'], '日期格式无效')
    state = note.get('status', '待验证')
    need(state in lib.STATUS, '检查案例状态 ' + cid)

    def file(name, allowed=None):
        p = batch / relative(name)
        need(p in inventory, '缺少明列的证据 ' + name)
        need(not allowed or p.suffix.lower() in allowed, '文件类型不符 ' + name)
        referenced.add(p)
        return p

    def refs(obj):
        val = obj.get('refs')
        need(isinstance(val, dict) and val, '请附 refs 证据 ' + obj['id'])
        for title, ref in val.items():
            need(title.strip(), '证据需要标题')
            file(ref)

    proof = file(lib.primary(note))
    need(note.get('sha256', inventory[proof]) == inventory[proof], '主证据摘要不匹配 ' + cid)
    refs(note)
    assets = note.get('assets', {})
    need(isinstance(assets, dict), 'assets 需要对象')
    for title, name in assets.items():
        need(title.strip(), '共享素材缺标题')
        relative(name)
    cards, uses = note.get('cards', []), note.get('uses', {})
    need(isinstance(cards, list) and isinstance(uses, dict) and (cards or uses), '需要 cards 或 uses')
    if 'poster' in note:
        file(note['poster'], lib.THUMB)
    elif not cards:
        need(proof.suffix.lower() in lib.THUMB, '仅有视频和复用反馈时须附 poster')
    ids = []
    for card in cards:
        fields(card, 'id title image seen use test limit', cid)
        ids.append(token(card['id']))
        if 'stage' in card:
            need(card['stage'] in lib.STAGES, '制作环节无效')
        for key in ('tags', 'styles', 'media', 'cues'):
            if key != 'tags' and key not in card:
                continue
            v = card.get(key)
            need(isinstance(v, list) and v and all(isinstance(s, str) and s.strip() for s in v)
                 and len(set(v)) == len(v), '检查非空、去重列表 ' + key)
        need('通用' not in card.get('styles', []) or card['styles'] == ['通用'], '通用应单列')
        file(card['image'], lib.THUMB)
        refs(card)
    for old, feedback in uses.items():
        token(old)
        fields(feedback, 'outcome note proof', old)
        need(old not in ids and feedback['outcome'] in ('沿用', '调整', '不适用'), '检查复用反馈 ' + old)
        file(feedback['proof'])
    return dict(batch=batch.name, lesson=path.relative_to(batch).as_posix(), case_id=cid,
                status=state, primary_sha256=inventory[proof], cards=ids, uses=sorted(uses))


def scope(root, inventory, notes):
    """Import only batches with lessons and accounted-for supporting files."""
    referenced = set(notes)
    entries = [examine(p, inventory, referenced) for p in notes]
    for ids in ([e['case_id'] for e in entries], [uid for e in entries for uid in e['cards']]):
        need(len(set(ids)) == len(ids), '包内案例或手法编号重复')
    for batch in {p.parents[4] for p in notes}:
        referenced.add(batch / 'handoff.md')
        sheet = batch / 'manifest.csv'
        if sheet in inventory:
            referenced.add(sheet)
            with sheet.open(encoding='utf-8-sig', newline='') as f:
                rows = csv.DictReader(f, strict=True)
                names = rows.fieldnames or []
                need({'video_id', 'run_id'} <= set(names) and len(names) == len(set(names)),
                     '检查 manifest.csv 表头')
                for row in rows:
                    need(None not in row and None not in row.values() and row['video_id'] and row['run_id'],
                         '检查 manifest.csv 行和列数')
                    for k in ('script_path', 'config_path', 'output_path', 'qa_report_path', 'delivery_path'):
                        if row.get(k):
                            dest = batch / relative(row[k])
                            need(dest in inventory, '清单引用的材料未附 ' + row[k])
                            referenced.add(dest)
        # Support a local poster, subtitles and other local media used by a review page.
        for page in [p for p in referenced if p.suffix.lower() == '.html' and batch in p.parents]:
            for target in re.findall(r'''(?:poster|src|href)\s*=\s*["']([^"']+)["']''',
                                     page.read_text(encoding='utf-8'), re.I):
                if target.startswith('#'):
                    continue
                path = page.parent / relative(unquote(target))
                need(path in inventory, '看片页缺少本地引用 ' + page.name)
                referenced.add(path)
    loose = [p.name for p in inventory if p not in referenced and p.parent != root]
    need(not loose, '有未列明的材料，请移出或在 refs 中注明 ' + '、'.join(sorted(loose)[:4]))
    return entries


def describe(folder, key, create=False, draft=False):
    root = clean(folder)
    need(root.is_dir() and root.parent.name == 'output' and root.name != OUT, '请选择 output 下一级独立交接目录')
    component(root.name)
    project = component(root.parent.parent.name)
    sums = root / 'SHA256SUMS'
    inventory = {}
    for p in sorted(root.rglob('*')):
        need(not p.is_symlink(), '不能交接符号链接')
        rel = relative(p.relative_to(root).as_posix())
        safe_text(str(rel), '文件名')
        if p.is_dir() or p == sums:
            continue
        need(rel.parts[0] == 'batches' or (len(rel.parts) == 1 and p.suffix.lower() in TEXT),
             '只附批次材料及包级说明')
        inspect_file(p)
        inventory[p] = digest(p)
    notes = sorted(root.glob('batches/*/artifacts/runs/*/qa/lesson.json'))
    need(notes and set(notes) == {p for p in inventory if p.name == 'lesson.json'}, '请核对批次和 qa/lesson.json 目录')
    entries = scope(root, inventory, notes)
    if sums.exists():
        regular(sums)
        expected = {}
        for line in sums.read_text(encoding='utf-8').splitlines():
            value, sep, rel = line.partition('  ')
            need(sep and re.fullmatch('[0-9a-f]{64}', value), 'SHA256SUMS 格式无效')
            name = root / relative(rel)
            need(name not in expected, '清单有重复路径')
            expected[name] = value
        diff = [p.name for p in inventory.keys() | expected.keys() if inventory.get(p) != expected.get(p)]
        need(not diff, '清单与实物不符 ' + '、'.join(sorted(diff)[:3]))
        fingerprint = digest(sums)
    else:
        need(create or draft, '找不到 SHA256SUMS')
        body = ''.join(f'{h}  {p.relative_to(root).as_posix()}\n' for p, h in inventory.items())
        fingerprint = sha256(body.encode('utf-8')).hexdigest()
        if create:
            publish_once(sums, body.encode('utf-8'))
    ticket = dict(format=VERSION, package_id=key, source_project=project,
                  package_dir=root.name, manifest_sha256=fingerprint, file_count=len(inventory),
                  entries=entries)
    return ticket, {p.relative_to(root).as_posix(): h for p, h in inventory.items()}


def pack(folder, key):
    root = clean(folder)
    need(root.parent == Path.cwd() / 'output', '请在来源项目根目录运行 pack')
    ticket = clean(root.parent / OUT / (token(key or root.name) + '.json'))
    if ticket.exists():
        need(load(ticket).get('package_dir') == root.name, '包编号已被其他目录占用')
    obj, _ = describe(root, ticket.stem, create=True)
    publish_once(ticket, lib.case_bytes(obj))
    return ticket, obj


def verify(path):
    ticket = clean(path)
    need(ticket.parent.name == OUT and ticket.parent.parent.name == 'output' and ticket.suffix == '.json',
         '请指定 output/BeeFlow-outbox 下的交接单')
    obj = load(ticket)
    name = component(obj.get('package_dir'))
    need(obj.get('format') == VERSION, '交接单版本不符')
    root = ticket.parent.parent / name
    expected, files = describe(root, token(ticket.stem))
    need(obj == expected and type(obj['file_count']) is int, '交接单与实物不一致，请核对来源、版本、编号和摘要')
    return root, expected, files


def outbox(project):
    root = clean(project)
    need(root.is_dir(), '指定的项目目录不存在')
    folder = clean(root / 'output' / OUT)
    return [str(p) for p in sorted(folder.glob('*.json')) if not p.is_symlink() and p.is_file()]
