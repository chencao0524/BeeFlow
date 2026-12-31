"""BeeFlow's local, evidence-backed film library. No model, account or network needed."""
from contextlib import contextmanager
from datetime import date
import fcntl
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
SPACE = ROOT / 'workspace'
LIB = SPACE / 'docs/film-library'
STAGES = ('叙事', '造型', '动作', '转场', '声音', '交付')
STATUS = ('用户认可', '选用发布', '制作复核', '待验证')
ID = r'[a-z0-9][a-z0-9-]{0,70}'
THUMB = {'.png', '.jpeg', '.jpg', '.webp'}
VIDEO = {'.mp4', '.mov', '.m4v', '.webm', '.mkv'}


def check(ok, message):
    if not ok:
        raise ValueError(message)


def local(root, name):
    check(isinstance(name, str) and name and not re.search(r'[:\\?#\x00-\x1f]', name),
          '只支持工作区内的文件，检查路径 ' + str(name))
    p = Path(name)
    check(not p.is_absolute() and '..' not in p.parts, '路径越界 ' + name)
    p = root / p
    check(p.resolve() == p, '路径含符号链接 ' + name)
    return p


def read(p):
    return json.loads(p.read_text(encoding='utf-8'))


def digest(p):
    h = sha256()
    with p.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def fields(obj, keys, label):
    check(isinstance(obj, dict), label + ' 需要 JSON 对象')
    for k in keys.split():
        v = obj.get(k)
        check(isinstance(v, str) and v.strip() and '{{' not in v, label + ' 请补全 ' + k)


def primary(case):
    check(('movie' in case) != ('sample' in case), '成片 movie 和试验 sample 请选其一')
    kind = 'movie' if 'movie' in case else 'sample'
    fields(case, kind, case['id'])
    name = case[kind]
    check(Path(name).suffix.lower() in (VIDEO if kind == 'movie' else VIDEO | THUMB),
          case['id'] + ' 主证据请用本地成片、试拍或实帧')
    return name


def catalog(verify=False, additions=(), batch_dirs=None):
    """Check an entire proposed set against the real catalog before writing.

    External roots are explicit, checked batch directories, never values from
    a lesson. They may only stand in for *new* batches.
    """
    folder = local(LIB, 'cases')
    media = read(local(SPACE, 'templates/film/media.json'))
    records, ids, files = [], {}, set()
    sources = [(p, read(local(folder, p.name))) for p in sorted(folder.glob('*.json'))]
    batch_dirs = batch_dirs or {}
    for batch_id in batch_dirs:
        check(not local(SPACE / 'batches', batch_id).exists(), '已有批次，保留原件 ' + batch_id)
    for addition in additions:
        dest = local(folder, addition['id'] + '.json')
        check(not dest.exists(), '案例已存在，保留旧版 ' + addition['id'])
        sources.append((dest, addition))
    for src, case in sources:
        fields(case, 'id batch title edition date status basis intro poster sha256', src.name)
        key = case['id']
        check(re.fullmatch(ID, key) and key == src.stem, src.name + ' 档名和案例编号须一致')
        check(case['status'] in STATUS, key + ' 来源状态无效')
        check(date.fromisoformat(case['date']).isoformat() == case['date'], key + ' 日期无效')
        check(re.fullmatch(r'[\w-]+', case['batch']), key + ' 批次名无效')
        check(re.fullmatch(r'[a-f0-9]{64}', case['sha256']), key + ' 需要主证据 SHA-256')
        batch = batch_dirs.get(case['batch']) or local(SPACE / 'batches', case['batch'])

        def evidence(name, image=False):
            p = local(batch, name)
            if image:
                check(p.suffix.lower() in THUMB, key + ' 预览图格式无效 ' + name)
            if verify:
                check(p.is_file() and p.stat().st_size > 0, key + ' 证据缺失 ' + name)
            files.add(p)
            return p

        def links(o):
            refs = o.get('refs')
            check(isinstance(refs, dict) and refs, o['id'] + ' 缺少证据')
            for title, path in refs.items():
                check(title.strip(), o['id'] + ' 证据缺少标题')
                evidence(path)

        proof = evidence(primary(case))
        if verify:
            check(digest(proof) == case['sha256'], key + ' 主证据已改变，检查版本')
        evidence(case['poster'], True)
        links(case)
        assets = case.get('assets', {})
        check(isinstance(assets, dict), key + ' 共享素材应为标题和路径的映射')
        for title, name in assets.items():
            asset = local(SPACE / 'assets', name)
            check(title.strip() and asset.suffix.lower() in THUMB | {'.html', '.zip', '.pdf'},
                  key + ' 检查共享素材名称或格式')
            if verify:
                check(asset.is_file() and asset.stat().st_size, key + ' 共享素材缺失 ' + name)
            files.add(asset)
        uses = case.get('uses', {})
        check(isinstance(uses, dict), key + ' 检查 uses')
        for uid, note in uses.items():
            fields(note, 'outcome note proof', key + '/' + uid)
            check(note['outcome'] in ('沿用', '调整', '不适用'), uid + ' 复用结果无效')
            evidence(note['proof'])
        check(isinstance(case.get('cards'), list) and (case['cards'] or uses), key + ' 缺少经验或复用记录')
        for card in case['cards']:
            fields(card, 'id title stage image seen use test limit', key)
            uid = card['id']
            check(re.fullmatch(ID, uid) and uid not in ids, '经验编号无效或重复 ' + uid)
            ids[uid] = case
            check(card['stage'] in STAGES, uid + ' 环节无效')
            for k in ['tags', 'styles', 'media', 'cues']:
                if k in ('media', 'cues') and k not in card:
                    continue
                z = card.get(k)
                check(isinstance(z, list) and z and all(isinstance(t, str) and t.strip()
                      and '{{' not in t for t in z) and len(set(z)) == len(z), uid + ' 检查 ' + k)
            check(all(k in media for k in card.get('media', [])), uid + ' 媒介不在 media.json')
            check('通用' not in card['styles'] or card['styles'] == ['通用'], uid + ' 通用请单列')
            evidence(card['image'], True)
            links(card)
        records.append(case)
    check(records, '尚无案例')
    for case in records:
        for uid in case.get('uses', {}):
            check(uid in ids and ids[uid] is not case and ids[uid]['status'] != '待验证',
                  case['id'] + ' 请引用已有且已核验的其他案例经验 ' + uid)
    records.sort(key=lambda o: ('movie' in o, o['date'], o['id']), reverse=True)
    return records, len(files)


def history(records, uid):
    """Where the method worked, needed adaptation or failed, without duplicating the card."""
    entries = [dict(case=f['id'], film=f['title'], batch=f['batch'], date=f['date'], **{
                   k: f['uses'][uid][k] for k in ('outcome', 'note', 'proof')})
               for f in records if f['status'] != '待验证' and uid in f.get('uses', {})]
    return sorted(entries, key=lambda item: item['date'], reverse=True)


def project(case):
    return case.get('origin', {}).get('source_project', 'BeeFlow')


def search(records, terms, style=None, stage=None, case_id=None, trials=False, source=None):
    # All explicit keywords must match. Strongest matches are card titles and tags.
    results = []
    def selected(case):
        return ((not case_id or case_id in (case['id'], case['title']))
                and (not source or project(case) == source))
    eligible = [c for c in records if c['status'] != '待验证' or trials]
    feedback = {uid for c in eligible if not c['cards'] and selected(c) and (case_id or source)
                for uid in c.get('uses', {})}
    for case in eligible:
        if not selected(case) and not feedback:
            continue
        for c in case['cards']:
            if not selected(case) and c['id'] not in feedback:
                continue
            if (style and style not in c['styles']) or (stage and stage != c['stage']):
                continue
            primary = [c['id'], c['title'], *c['tags'], *c['styles'], *c.get('media', []), *c.get('cues', [])]
            first = ' '.join(primary).casefold()
            full = ' '.join([first, case['id'], case['title'], case['edition'], c['stage'],
                             c['seen'], c['use'], c['test'], c['limit']]).casefold()
            if not all(word in full for word in terms):
                continue
            score = sum(5 if word in first else 1 for word in terms)
            results.append((score, case, c))
    return sorted(results, key=lambda row: -row[0])


def positive(text):
    # Ignore simple negative instructions in Chinese, e.g. “纯器乐，无配音”.
    return re.sub(r'(?:不要|避免|不用|不需要|不做|无需|不加|没有|禁止|无)[^，。；！,;\n]*', '', text).casefold()


def delivery_request(text):
    # Preserve a positive instruction after an unpunctuated cancellation and
    # distinguish a pair ("有水印和无水印") from a request to omit a mark.
    text = re.sub(r'(?=默认保留|默认交付|只保留|仅保留|只交付|仅交付|只需)', '，', text)
    link = r'(水印|标|题签)\s*的?\s*[和与及、/，,]?\s*(?:[一1][份个版套])?\s*'
    def pair(m):
        return {'水印': '水印双版本', '标': '水印双版本', '题签': '题签分版'}[m[1]]

    for a, b in [('(?<!不)(?:有|带)', '(?:不带|无)'), ('(?:无|不带)', '(?:有|带)')]:
        text = re.sub(a + link + b + r'\1', pair, text)
    text = re.sub(r'有无(水印|标|题签)', pair, text)
    text = re.sub(r'双版本(?=的?\s*(?:都)?(?:不要|不用|不需要|无需|不做))', '', text)
    return positive(text.replace('不带', '不加'))


def delivery_advice(card, request):
    """Choose the transferable part of older multi-export examples.
    Full methods, history and supporting evidence remain intact in the library.
    """
    uid = card['id']
    if uid == 'two-prints':
        watermark = any(w.casefold() in request for w in card.get('cues', card['tags']) if w != '双版本')
        split = '双版本' in request or re.search(r'(?:水印|角标)\s*(?:出|做|要)?(?:分版|各一份|两版|两份|双版)', request)
        if not (watermark and split):
            return None
    elif uid == 'bilingual-alignment':
        return dict(card, cues=[*card.get('cues', card['tags']), '水印', '角标'])
    elif uid == 'craft-label':
        return dict(card, cues=[*card.get('cues', card['tags']), '题签', '文化标识'],
                    use=card['use'].replace('，保留无字版。', '。'),
                    test=re.sub(r'。两版同帧[^。]+。$', '。', card['test']))
    return card


def suggest(records, brief):
    """Only route transferable advice. Never change shot text, timings, acceptance or model settings."""
    check(isinstance(brief, dict) and isinstance(brief.get('shots'), list) and brief['shots'], '请提供有镜头的故事卡')
    cards = [(case, c) for case in records if case['status'] != '待验证' for c in case['cards']]
    rows = []
    def add(group, case, card, why):
        rows.append(dict(shot=group, reason=why, case=case['id'], film=case['title'],
                         status=case['status'], id=card['id'], title=card['title'],
                         method=card['use'], test=card['test'], limit=card['limit']))

    for case, c in sorted(cards, key=lambda p: STAGES.index(p[1]['stage'])):
        if c['styles'] == ['通用']:
            add('全片', case, c, '跨风格')
    for shot in brief['shots']:
        fields(shot, 'id medium', '镜头')
        check(isinstance(shot.get('timing', []), list) and
              all(isinstance(t, dict) for t in shot.get('timing', [])) and
              isinstance(shot.get('out') or {}, dict), '请核对 timing 和 out ' + shot['id'])
        words = positive('。'.join(str(shot.get(k, '')) for k in
                         ('name', 'beat', 'layout', 'motion', 'camera')) + '。' +
                         '。'.join(str(x.get('action', '')) for x in shot.get('timing', [])))
        out = shot.get('out') or {}
        transition = positive(str(out.get('focus', '')) + ' ' + str(out.get('method', '')))
        matches = []
        for case, c in cards:
            if c['styles'] == ['通用'] or c['stage'] in ('声音', '交付'):
                continue
            medium = shot['medium'] in c.get('media', [])
            join = c['stage'] == '转场'
            if join and not out:
                continue
            text = transition if join else words
            hits = [w for w in c.get('cues', []) if w.casefold() in text]
            if not medium and not hits:
                continue
            # A specific gesture or cut can transfer across media. A medium
            # alone is a fallback, even when it has many recent examples.
            score = (bool(hits), medium, min(len(set(hits)), 5), case['status'] == '用户认可')
            reason = (['媒介 ' + shot['medium']] if medium else []) + hits[:2]
            matches.append((score, case, c, '、'.join(reason)))
        # One reference per stage, with a compact maximum for each shot.
        stages = set()
        for _, case, c, why in sorted(matches, key=lambda m: m[0], reverse=True):
            if c['stage'] not in stages and len(stages) < 3:
                add(shot['id'], case, c, why)
                stages.add(c['stage'])
    for stage, key in [('声音', 'audio'), ('交付', 'delivery')]:
        text = str(brief.get(key, ''))
        request = delivery_request(text) if key == 'delivery' else positive(text)
        for case, c in cards:
            if c['stage'] != stage or c['styles'] == ['通用']:
                continue
            if key == 'delivery':
                c = delivery_advice(c, request)
                if c is None:
                    continue
            hits = [t for t in c.get('cues', c['tags']) if t.casefold() in request]
            if hits:
                add(stage, case, c, '、'.join(hits[:2]))
    for row in rows:
        row['history'] = history(records, row['id'])[:2]
    return rows


def export(rows, dest):
    relative = Path(os.path.relpath(LIB / 'index.html', dest)).as_posix()
    lines = ['# 本次试拍可参考的经验', '',
             '按媒介、动作和委托中的要求匹配。取舍由本片决定。缺少专项经验时先做小试验，或查资料再本地验证。',
             '在交接中记下采用或舍弃的编号。制作中出现新证据就用 film learn 归档，出片后核对交付文件再复盘。', '']
    by_shot = {}
    by_id = {}
    for r in rows:
        by_id[r['id']] = r
        by_shot.setdefault(r['shot'], []).append('[%s](%s#%s)（%s）' % (r['title'], relative, r['id'], r['reason']))
    for key, links in by_shot.items():
        lines.append('- **' + key + '**　' + ' · '.join(links))
    for r in by_id.values():
        lines += ['', '## [%s](%s#%s)' % (r['title'], relative, r['id']), '',
                  '《%s》 · %s' % (r['film'], r['status']), '',
                  r['method'], '', '**先试**　'+r['test'], '', '**适用边界**　'+r['limit'], '']
        for h in r['history']:
            lines += ['**《%s》%s**　%s' % (h['film'], h['outcome'], h['note']), '']
    lines.append('')
    return '\n'.join(lines)


@contextmanager
def locked(write=False):
    """Use the same lock for native and external readers and writers."""
    with local(LIB, 'viewer.html.in').open('rb') as handle:
        fcntl.flock(handle, fcntl.LOCK_EX if write else fcntl.LOCK_SH)
        yield


def resources():
    """Older, stand-alone case archives can still be opened without the asset catalogue."""
    if not (LIB / 'resources').is_dir():
        return None
    check((ROOT / 'scripts/film_assets.py').is_file(), '缺少素材橱窗工具')
    import film_assets
    return film_assets


def asset_suggestions(folder, dest, brief, known=None):
    shelf = resources()
    if shelf:
        if known is None:
            with locked():
                known, _ = catalog()
        shelf.attach(sys.modules[__name__], known, folder, dest, brief)


def attach(folder, dest, brief):
    # dest is the eventual run path. folder is a temporary staging directory.
    with locked():
        records, _ = catalog()
    rows = suggest(records, brief)
    with (folder / 'reuse.md').open('x', encoding='utf-8') as f:
        f.write(export(rows, dest))
    asset_suggestions(folder, dest, brief, records)
    return len(set(r['id'] for r in rows))


def page(records):
    data = json.dumps({'cases': [r for r in records if r['status'] != '待验证'], 'stages': STAGES},
                      ensure_ascii=False, separators=(',', ':'))
    tmpl = local(LIB, 'viewer.html.in').read_text(encoding='utf-8')
    check(tmpl.count('__LIBRARY__') == 1, '页面模板缺少唯一的数据位置')
    return tmpl.replace('__LIBRARY__', data.replace('<', r'\u003c'))


def case_bytes(case):
    return (json.dumps(case, ensure_ascii=False, indent=2, allow_nan=False) + '\n').encode('utf-8')


def build(records, write=False, addition=None):
    contents = page(records)
    out = local(LIB, 'index.html')
    shelf = resources()
    if shelf:
        gallery = local(LIB, shelf.ENTRY)
        material = shelf.page(sys.modules[__name__], records)
        if gallery.exists():
            check(shelf.MARKER in gallery.read_text(encoding='utf-8'), '素材橱窗不是生成文件，保留原件')
    if write:
        if out.exists():
            check('<!-- BeeFlow generated film index -->' in out.read_text(encoding='utf-8'),
                  'index.html 不是生成文件，保留原件')
        with tempfile.TemporaryDirectory(dir=LIB, prefix='.library-') as tmp:
            f = Path(tmp) / out.name
            f.write_text(contents, encoding='utf-8')
            if shelf:
                preview = Path(tmp) / gallery.name
                preview.write_text(material, encoding='utf-8')
                previous = Path(tmp) / 'previous.html'
                if gallery.exists():
                    os.link(gallery, previous)
                published = preview.stat()
            if addition is not None:
                target = local(LIB / 'cases', addition['id'] + '.json')
                item = Path(tmp) / target.name
                item.write_bytes(case_bytes(addition))
                # Publish the complete JSON exclusively, even if another editor created the name.
                os.link(item, target)
            try:
                if shelf:
                    preview.replace(gallery)
                f.replace(out)
            except OSError:
                # Leave other writers' files alone, including replacements of
                # the just-created path. A failed refresh must be retryable.
                if addition is not None and target.exists() and os.path.samestat(item.stat(), target.lstat()):
                    target.unlink()
                if shelf and gallery.exists() and os.path.samestat(published, gallery.lstat()):
                    if previous.exists():
                        previous.replace(gallery)
                    else:
                        gallery.unlink()
                raise
    check(out.is_file() and out.read_text(encoding='utf-8') == contents,
          '本地看片页待更新，请执行 ./beeflow film reuse --build')
    if shelf:
        check(gallery.is_file() and gallery.read_text(encoding='utf-8') == material,
              '本地素材橱窗待更新，请执行 ./beeflow film reuse --build')


def norm(s):
    return re.sub(r'[\W_]+', '', unicodedata.normalize('NFKC', s).casefold())


def shingles(s):
    s = norm(s)
    return {s[n:n+2] for n in range(len(s)-1)}


def related(card, prior):
    """Block copied decisions. Show related problems for the agent to compare.
    A tag or a style in common is not a finding that two methods are equivalent.
    """
    result = []
    tags = set(card['tags'])
    words = shingles(card['use'])
    for old in prior:
        uid = old['id']
        check(uid != card['id'], '手法编号已占用 ' + uid + '，如为复用请改用 uses')
        original = shingles(old['use'])
        similarity = 2 * len(words & original) / max(1, len(words) + len(original))
        check(norm(old['title']) != norm(card['title']) and norm(old['use']) != norm(card['use'])
              and not (min(len(words), len(original)) >= 20 and similarity >= .88),
              card['id'] + ' 与 ' + uid + ' 做法重复或极近，请核对并改用 uses，独立方法须写清不同条件')
        overlap = tags.intersection(old['tags'])
        if overlap or similarity >= .2:
            result.append((len(overlap) + similarity, dict(id=uid, title=old['title'], tags=sorted(overlap))))
    return [v for _, v in sorted(result, key=lambda t: -t[0])[:3]]


def classify(card, records):
    """Use exact, curated labels. An ambiguous match must not silently become a new rule."""
    fields(card, 'id image', '新经验')
    if 'stage' in card and 'styles' in card:
        return
    tags = card.get('tags')
    check(isinstance(tags, list) and all(isinstance(t, str) for t in tags), card['id'] + ' 检查 tags')
    words = {t.casefold() for t in tags}
    matches = []
    for case in records:
        if case['status'] == '待验证':
            continue
        for known in case['cards']:
            if known['styles'] == ['通用'] or card.get('stage', known['stage']) != known['stage']:
                continue
            same = len(words.intersection(t.casefold() for t in known['tags']))
            medium = bool(set(card.get('media', [])) & set(known.get('media', [])))
            if same >= 2 or (medium and same):
                matches.append((same + int(medium), known))
    best = max((score for score, _ in matches), default=0)
    leaders = [c for score, c in matches if score == best]
    for k in ('stage', 'styles'):
        if k in card:
            continue
        check(leaders and all(c[k] == leaders[0][k] for c in leaders),
              card['id'] + ' 无法可靠归类，由执行 Agent 按证据填写 ' + k + '，新风格可直接命名')
        card[k] = leaders[0][k]


def prepare(draft, batch, known):
    """The same normalization and classification for learn and handoff."""
    fields(draft, 'id', '新案例')
    check(re.fullmatch(ID, draft['id']), '案例编号无效')
    check(draft.setdefault('batch', batch.name) == batch.name, '批次不一致')
    draft.setdefault('date', date.today().isoformat())
    draft.setdefault('status', '待验证')
    check(isinstance(draft.setdefault('cards', []), list) and (draft['cards'] or draft.get('uses')),
          '缺少经验或复用记录')
    proof = local(batch, primary(draft))
    check(proof.is_file() and proof.stat().st_size, '主证据缺失 ' + proof.name)
    if 'sha256' not in draft:
        draft['sha256'] = digest(proof)
    for card in draft['cards']:
        classify(card, known)
    if draft['cards']:
        draft.setdefault('poster', draft['cards'][0]['image'])
    elif proof.suffix.lower() in THUMB:
        draft.setdefault('poster', draft['sample'])
    return draft


def learn(a):
    check(re.fullmatch(r'[\w-]+', a.batch), '批次名无效')
    batch = local(SPACE / 'batches', a.batch)
    check(a.note.endswith('.json'), '请提供批次内的经验 JSON')
    known, _ = catalog()
    verify_origins(known)
    draft = prepare(read(local(batch, a.note)), batch, known)
    check('origin' not in draft, '外部来源由 film handoff 记录')
    records, _ = catalog(verify=True, additions=[draft])
    # Compare each new method against stored ones and earlier cards in the
    # same lesson. Historical records are never reclassified on a new intake.
    prior = [c for case in known for c in case['cards']]
    similar = {}
    for card in draft['cards']:
        similar[card['id']] = related(card, prior)
        prior.append(card)
    if not a.dry_run:
        build(records, write=True, addition=draft)
    print('仅预检，未写入' if a.dry_run else '已归档并更新经验库', draft['id'], draft['status'])
    for card in draft['cards']:
        hits = '、'.join(x['id'] for x in similar[card['id']])
        print(card['id'], card['stage'], ' / '.join(card['styles']), '可比 ' + hits if hits else '')
    for uid, record in draft.get('uses', {}).items():
        print(uid, record['outcome'])
    if draft['status'] == '待验证':
        print('待验证只供 reuse --trials 查询，暂不推荐。')


def args(group):
    note = group.add_parser('learn', help='从批次记录归档实帧、试拍或成片经验')
    note.add_argument('batch', help='workspace/batches 下的批次 ID')
    note.add_argument('note', help='批次内的经验 JSON 相对路径')
    note.add_argument('--dry-run', action='store_true', help='只看分类结果与证据检查，不写入')
    note.set_defaults(run_library=cli)
    p = group.add_parser('reuse', help='按风格或问题查经验，按故事卡推荐试拍项',
                        description='离线经验库。输入词语或 --brief。--build 只重建离线页面，--check 只核验。')
    p.add_argument('words', nargs='*', help='例如 皮影 牵线，多个词取交集')
    p.add_argument('--stage', choices=STAGES)
    p.add_argument('--style', help='例如 水墨 或 刺绣')
    p.add_argument('--case', dest='case_id', help='案例编号或片名')
    p.add_argument('--project', help='来源项目名。原生案例使用 BeeFlow')
    p.add_argument('--json', action='store_true', help='输出结构化记录')
    p.add_argument('--trials', action='store_true', help='检索时也显示待验证项目')
    mode = p.add_mutually_exclusive_group()
    mode.add_argument('--brief', help='按故事卡匹配，路径从 workspace/ 开始。传 - 从标准输入读取其他项目的 JSON')
    mode.add_argument('--check', action='store_true', help='核对证据路径、成片或试验 SHA-256 和离线页面')
    mode.add_argument('--build', action='store_true', help='核对并重建案例页和素材橱窗')
    mode.add_argument('--assets', action='store_true', help='查动效、模板、素材、工具和制作经验')
    p.add_argument('--category', help='橱窗分类，如 音乐、配音、视频模板')
    p.add_argument('--usable', action='store_true', help='只列已核实的项目用法或可供试拍的素材')
    p.set_defaults(run_library=cli)


def cli(a):
    with locked(a.cmd == 'learn' or a.build):
        return learn(a) if a.cmd == 'learn' else reuse(a)


def verify_origins(records):
    if (LIB / 'receipts').exists() or any('origin' in case for case in records):
        check((ROOT / 'scripts/film_handoff.py').is_file(), '缺少跨项目回执校验工具')
        import film_handoff
        film_handoff.verify_all(records)


def reuse(a):
    if a.assets or a.category or a.usable:
        check(not any([a.brief, a.check, a.build, a.style, a.stage, a.case_id, a.trials, a.project]),
              '橱窗查询与案例查询或建页请分开使用')
        shelf = resources()
        check(shelf is not None, '未配置橱窗')
        records, _ = catalog()
        return shelf.cli(sys.modules[__name__], records, a)
    if a.brief or a.check or a.build:
        check(not any([a.words, a.style, a.stage, a.case_id, a.trials, a.project]), '查询条件与故事卡、建页或校验请分开使用')
    records, count = catalog(a.build or a.check)
    if a.build or a.check:
        verify_origins(records)
        build(records, a.build)
        result = dict(cases=len(records), cards=sum(len(c['cards']) for c in records),
                      uses=sum(len(c.get('uses', {})) for c in records),
                      files=count, index=str((LIB/'index.html').relative_to(ROOT)))
        print(json.dumps(result, ensure_ascii=False) if a.json else
              '已核对 {cases} 个案例、{cards} 条经验、{uses} 条复用记录、{files} 个文件及主证据校验值。{index}'.format(**result))
        return
    if a.brief:
        if a.brief == '-':
            brief = json.load(sys.stdin)
        else:
            name = a.brief.removeprefix('workspace/')
            check(name.endswith('.json') and name.startswith(('templates/film/', 'batches/')), '请指定工作区内的故事卡 JSON')
            brief = read(local(SPACE, name))
        rows = suggest(records, brief)
        if a.json:
            print(json.dumps(rows, ensure_ascii=False, indent=2))
        else:
            for row in rows:
                print('{shot}  {title}  · {reason}  · {id}'.format(**row))
                print('  '+row['test'])
        return
    terms = ' '.join(a.words).casefold().split()
    found = search(records, terms, a.style, a.stage, a.case_id, a.trials, a.project)
    if a.json:
        print(json.dumps([dict(case=case['id'], film=case['title'], status=case['status'], basis=case['basis'],
                               batch=case['batch'], project=project(case), card=c, history=history(records, c['id']))
                          for _, case, c in found], ensure_ascii=False, indent=2))
        return
    if not found:
        print('没有匹配的经验。按缺口自行试拍，或查原始资料再本地验证。用 film learn 归档新证据。')
        return
    for _, case, c in found:
        print('%s  %s  · %s · 《%s》%s  [%s]' %
              (c['stage'], c['title'], ' / '.join(c['styles']), case['title'], case['status'], c['id']))
        if terms or a.stage or a.style or a.case_id or a.project:
            for label, key in [('观察', 'seen'), ('做法', 'use'), ('先试', 'test'), ('边界', 'limit')]:
                print('  '+label+'  '+c[key])
            for h in history(records, c['id']):
                print('  复用  《{film}》{outcome}　{note}'.format(**h))
            print('  证据  '+str((LIB/'index.html').relative_to(ROOT))+'#'+c['id'])
    print('共 %d 条。按编号可查详情。'%len(found))

