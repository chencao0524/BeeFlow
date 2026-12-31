"""Fixed read-only queries. Only aggregate counts leave this process."""
import datetime as dt
import fcntl
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import tempfile
import time

HOME = Path.home()
CLI = HOME / '.local/bin/douyin-open-cli'
STATE = HOME / 'Library/Application Support/BeeFlow/douyin'
REL = 'workspace/batches/20261222-douyin-access-01/artifacts/snapshots'
KINDS = {'favorites': ('user', 'favorites'), 'videos': ('video', 'list')}
METRICS = ('CollectCount', 'CommentCountI64', 'DiggCountI64', 'ShareCountI64')


class Failure(Exception):
    pass


def atomic(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as file:
        tmp = Path(file.name)
        file.write(data)
        file.flush()
        os.fsync(file.fileno())
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def dump(path, value):
    atomic(path, (json.dumps(value, ensure_ascii=False, indent=2)+'\n').encode())


def invoke(*args):
    try:
        return subprocess.run([str(CLI), *args], stdin=subprocess.DEVNULL,
                              capture_output=True, timeout=45, cwd=HOME)
    except subprocess.TimeoutExpired:
        raise Failure('timeout')
    except OSError:
        raise Failure('cli_unavailable')


def query(kind, count, end):
    p = invoke(*KINDS[kind], '--count', str(count), '--max-time', str(end))
    try:
        result = json.loads(p.stdout)
    except ValueError:
        raise Failure('invalid_response')
    if not isinstance(result, dict):
        raise Failure('invalid_response')
    data = result.get('data')
    if not isinstance(data, dict):
        data = {}
    if p.returncode or result.get('ok') is not True or type(data.get('err_no')) is not int or data['err_no']:
        error = result.get('error')
        code = error.get('code') if isinstance(error, dict) else None
        if code in ('AUTH_REQUIRED','AUTH_REFRESH_FAILED','REQUEST_TIMEOUT','NETWORK_ERROR','RATE_LIMITED'):
            raise Failure(code)
        raise Failure('api_error')
    body = data.get('data')
    key = 'Items' if kind == 'favorites' else 'AwemeList'
    if (not isinstance(body, dict) or not isinstance(body.get(key), list)
            or not isinstance(body.get('ItemIds'), list) or type(body.get('HasMore')) is not bool
            or not all(isinstance(x, dict) for x in body[key])):
        raise Failure('unexpected_schema')
    return body


def number(x):
    if type(x) in (int, str) and re.fullmatch('[0-9]{1,20}', str(x)) and int(x)>0:
        return str(int(x))


def obj(x):
    return x if isinstance(x, dict) else {}


def details(body):
    for row in body.get('Items', body.get('AwemeList', [])):
        yield obj(row.get('ItemInfo', row))


def identifiers(body):
    return {n for v in body['ItemIds'] if (n := number(v))}


def info(body):
    rows = list(details(body))
    ids = identifiers(body)
    bases = [obj(r.get('BaseInfo')) for r in rows]
    out = dict(id_count=len(body['ItemIds']), unique_ids=len(ids), details=len(rows),
               has_more=body['HasMore'], filter_count=len(obj(body.get('FilterReason'))))
    matched = set()
    for key in ('Id', 'GroupId'):
        values = {n for b in bases if (n := number(b.get(key)))}
        matched.update(ids & values)
        out[key] = dict(valid_unique=len(values), matches=len(ids & values),
                        zero=sum(str(b.get(key))=='0' for b in bases),
                        absent=sum(key not in b for b in bases))
    out.update(matched_ids=len(matched), unmatched_ids=len(ids-matched))
    out['nonempty'] = {k:sum(bool(b.get(k)) for b in bases) for k in ('ItemTitle','Caption','Desc')}
    out['metric_fields'] = {k:sum(type(obj(r.get('StatisticsInfo')).get(k)) is int for r in rows)
                            for k in METRICS}
    return out


def signatures(body):
    # Compare in memory only. Text overlap is not proof of identity.
    urls, texts = set(), set()
    for row in details(body):
        url = obj(row.get('ShareInfo')).get('Url')
        if isinstance(url, str) and url:
            urls.add(url)
        base = obj(row.get('BaseInfo'))
        text = tuple(str(base.get(k) or '') for k in ('ItemTitle','Caption','Desc'))
        if any(text):
            texts.add(text)
    return urls, texts


def collect(diagnostic):
    version = invoke('--version')
    match = re.search(rb'\b[0-9]+\.[0-9]+\.[0-9]+\b', version.stdout+version.stderr)
    if version.returncode or not match:
        raise Failure('version_unknown')
    end = time.time_ns()//1000
    pages = {'favorites':query('favorites',5,end), 'videos':query('videos',5,end//1000)}
    report = {'version':match[0].decode(), 'limit':5, **{k:info(b) for k,b in pages.items()}}
    if diagnostic:
        base = signatures(pages['favorites'])
        report['comparison'] = []
        for count in (1,2):
            other = query('favorites',count,end)
            urls, texts = signatures(other)
            report['comparison'].append(dict(requested=count, **info(other),
                identical_share_urls=len(base[0] & urls), identical_texts=len(base[1] & texts)))
    return report, pages


def remember(db, pages, stamp):
    # Local, keyed identifiers only. No raw identifiers or content on disk.
    db.execute('CREATE TABLE IF NOT EXISTS config (id INTEGER PRIMARY KEY, salt BLOB)')
    db.execute('INSERT OR IGNORE INTO config VALUES (1,?)',(os.urandom(32),))
    key = db.execute('SELECT salt FROM config WHERE id=1').fetchone()[0]
    db.execute('CREATE TABLE IF NOT EXISTS seen (kind TEXT, tag TEXT, first TEXT, last TEXT, PRIMARY KEY(kind,tag))')
    for kind, page in pages.items():
        for val in identifiers(page):
            tag = hmac.new(key,(kind+val).encode(),hashlib.sha256).hexdigest()
            db.execute('INSERT INTO seen VALUES (?,?,?,?) ON CONFLICT(kind,tag) DO UPDATE SET last=excluded.last',
                       (kind,tag,stamp,stamp))
    return dict(db.execute('SELECT kind,count(*) FROM seen GROUP BY kind'))


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def sync(root, mode):
    out = root / REL
    if out.resolve() != out or STATE.resolve()!=STATE:
        raise Failure('unsafe_path')
    STATE.mkdir(parents=True,exist_ok=True,mode=0o700)
    out.mkdir(parents=True,exist_ok=True,mode=0o700)
    with (STATE/'lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Failure('busy')
        retry = STATE/'retry.json'
        previous = json.loads(retry.read_text()) if retry.exists() else {}
        if mode=='scheduled' and previous.get('next',0)>time.time():
            return
        status = dict(started=now(), mode=mode, state='running')
        dump(out/'status.json',status)
        try:
            report,pages = collect(mode=='diagnose')
            stamp = now()
            db = sqlite3.connect(STATE/'history.sqlite')
            try:
                with db:
                    report['seen_total'] = remember(db,pages,stamp)
            finally:
                db.close()
            report.update(at=stamp,mode=mode)
            dump(out/(stamp.replace(':','-')+'.json'),report)
            dump(out/'latest.json',report)
            dump(retry,{})
            status.update(state='ok',finished=stamp)
        except (Failure,OSError,sqlite3.Error) as exc:
            code = str(exc) if isinstance(exc,Failure) else 'storage_error'
            failures = previous.get('failures',0)+1
            delay = 21600 if code=='AUTH_REQUIRED' else min(14400,1800*2**min(failures-1,3))
            after = time.time()+delay
            dump(retry,dict(next=after,failures=failures))
            status.update(state='failed',reason=code,finished=now(),
                          retry_after=dt.datetime.fromtimestamp(after,dt.timezone.utc).isoformat())
            dump(out/'status.json',status)
            raise Failure(code)
        dump(out/'status.json',status)
        print('同步完成',stamp,'收藏 ID/详情',report['favorites']['unique_ids'],report['favorites']['details'])


if __name__=='__main__':
    os.umask(0o077)
    if len(sys.argv)!=3 or sys.argv[2] not in ('scheduled','diagnose','once'):
        sys.exit(2)
    try:
        sync(Path(sys.argv[1]).resolve(),sys.argv[2])
    except Failure as exc:
        sys.exit('同步未完成 '+str(exc))
