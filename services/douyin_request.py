"""Allowlisted read-only operations. No project code imported by the installed worker."""
import fcntl
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import runpy
import stat
import subprocess
import sys
import time

base=runpy.run_path(str(Path(__file__).with_name('douyin.py')))
Failure=base['Failure']
REL=Path(base['REL']).parent/'requests'
STATE=base['STATE']
MAX_PAGES=40
links=runpy.run_path(str(Path(__file__).with_name('douyin_links.py')))


def clean(value):
    if not isinstance(value,str):
        return ''
    text=' '.join(''.join(x if x.isprintable() else ' ' for x in value).split())
    text=re.sub(r'(?i)(?:https?://|www\.)\S+','[链接]',text)
    return re.sub(r'\d{16,}','[编号]',text)[:2000]


def collect(count, secret, fetch=None, enrich=None):
    fetch=fetch or base['query']
    cursor=time.time_ns()//1000
    rows={}
    pages=[]
    stop='page_limit'
    for _ in range(MAX_PAGES):
        size=min(30,count-len(rows)) if count else 30
        body=fetch('favorites',size,cursor)
        ids=[base['number'](v) for v in body['ItemIds']]
        if None in ids or len(ids)>size:
            raise Failure('unexpected_ids')
        current=set(ids)
        before=len(rows)
        for key in ids:
            tag=hmac.new(secret,key.encode(),hashlib.sha256).hexdigest()[:24]
            rows.setdefault(key,dict(tag=tag,matched=False))
        conflicts=0
        for detail in base['details'](body):
            info=base['obj'](detail.get('BaseInfo'))
            candidates={base['number'](info.get(k)) for k in ('Id','GroupId')} & current
            if len(candidates)!=1:
                conflicts+=1
                continue
            key=candidates.pop()
            stats=base['obj'](detail.get('StatisticsInfo'))
            metrics={k:stats[k] if type(stats.get(k)) is int and stats[k]>=0 else None
                     for k in base['METRICS']}
            rows[key].update(matched=True,title=clean(info.get('ItemTitle')),
                             description=clean(info.get('Desc')),caption=clean(info.get('Caption')),
                             metrics=metrics)
        pages.append(dict(requested=size,ids=len(ids),added=len(rows)-before,items=len(body['Items']),
                          conflicts=conflicts,has_more=body['HasMore'],
                          filter_count=len(base['obj'](body.get('FilterReason')))))
        if not body['HasMore']:
            stop='end'
            break
        if count and len(rows)>=count:
            stop='count'
            break
        nxt=body.get('Cursor')
        if type(nxt)!=int or not 10**15<=nxt<cursor:
            stop='invalid_cursor'
            break
        cursor=nxt
        time.sleep(0.5)
    if enrich is not None:
        try:
            enrich(rows)
        except (OSError,ValueError,RuntimeError):
            for row in rows.values():
                if not row['matched']:
                    row.setdefault('public',{'state':'supplement_unavailable'})
    return dict(at=base['now'](),count=count,stop=stop,complete=stop=='end',pages=pages,
                total=len(rows),matched=sum(r['matched'] for r in rows.values()),rows=list(rows.values()))


def render(key):
    try:
        proc=subprocess.run(['/opt/homebrew/bin/node',str(Path(__file__).with_name('douyin_render.mjs'))],
                            input=key,text=True,capture_output=True,timeout=14,env={'PATH':'/usr/bin:/bin'})
        data=json.loads(proc.stdout)
        if isinstance(data,dict) and data.get('state') in ('verification','redirect','no_metadata'):
            return {'state':data['state'],'source':'browser'}
        if isinstance(data,dict) and data.get('state')=='title' and clean(data.get('title')):
            result=dict(state='title',title=clean(data['title'])[:180],source='browser')
            if re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}',str(data.get('date'))):
                result['published']=data['date']
            values=data.get('metrics')
            if isinstance(values,list) and len(values)==4:
                result['display_metrics']={k:v for k,v in zip(('likes','comments','favorites','shares'),values)
                                           if isinstance(v,str) and re.fullmatch(r'[0-9]{1,10}(?:\.[0-9]+)?[万亿]?',v)}
            return result
    except (ValueError,OSError,subprocess.TimeoutExpired):
        pass
    return {'state':'browser_unavailable'}


def supplement(rows):
    # Cache only pseudonyms and public titles. Never reconstruct IDs from stored tags.
    cache=STATE/'title-cache'
    if cache.resolve()!=cache:
        return
    cache.mkdir(mode=0o700,exist_ok=True)
    budget=5
    deadline=time.monotonic()+40
    for key,row in rows.items():
        if row['matched'] or not re.fullmatch('[1-9][0-9]{15,19}',key):
            continue
        path=cache/(row['tag']+'.json')
        if path.is_symlink():
            continue
        if path.is_file():
            try:
                old=json.loads(path.read_text())
                if (isinstance(old,dict) and 0<=time.time()-old['checked']<old['ttl'] and
                        (old['result'].get('state')!='no_metadata' or old['result'].get('source')=='browser')):
                    row['public']=dict(old['result'],cached=True,at=old['at'])
                    continue
            except (KeyError,ValueError,TypeError,OSError):
                pass
        if budget<=0 or time.monotonic()>=deadline:
            row['public']={'state':'deferred'}
            continue
        budget-=1
        try:
            result=links['metadata'](key,'video',clean)
        except (ValueError,OSError,RuntimeError):
            result={'state':'unavailable'}
        if result['state']=='no_metadata' and time.monotonic()<deadline:
            result=render(key)
        state=result['state']
        if state in ('verification','http_429','http_403','network_error'):
            budget=0
        ttl=604800 if state=='title' else 21600
        stamp=base['now']()
        row['public']=dict(result,cached=False,at=stamp)
        if state=='browser_unavailable':
            budget=0
            continue
        base['dump'](path,dict(checked=time.time(),at=stamp,ttl=ttl,result=result))


def read_request(directory):
    fd=os.open(directory/'pending.json',os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,'rb') as f:
        meta=os.fstat(fd)
        if (not stat.S_ISREG(meta.st_mode) or meta.st_uid!=os.getuid() or meta.st_nlink!=1
                or meta.st_mode & 0o077 or abs(time.time()-meta.st_mtime)>90):
            raise Failure('invalid_request')
        raw=f.read(1025)
    if len(raw)>1024:
        raise Failure('invalid_request')
    data=json.loads(raw)
    if (not isinstance(data,dict) or not isinstance(data.get('request'),str)
            or not re.fullmatch('[a-f0-9]{32}',data['request'])):
        raise Failure('invalid_request')
    if set(data)=={'request','count'}:
        if type(data['count']) is not int or not 0<=data['count']<=1000:
            raise Failure('invalid_request')
    else:
        try:
            valid=links['validate'](data)
        except ValueError:
            valid=False
        if not valid:
            raise Failure('invalid_request')
    return data


def process(directory):
    if directory.resolve()!=directory or STATE.resolve()!=STATE:
        raise Failure('unsafe_path')
    request=read_request(directory)
    name=request['request']
    result=directory/(name+'.json')
    with (STATE/'lock').open('a') as lock:
        deadline=time.monotonic()+35
        while True:
            try:
                fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic()>deadline:
                    base['dump'](result,dict(request=name,state='failed',reason='busy'))
                    return
                time.sleep(0.5)
        if result.exists():
            return
        try:
            key=STATE/'request-key'
            if not key.exists():
                base['atomic'](key,os.urandom(32))
            secret=key.read_bytes()
            if len(secret)!=32:
                raise Failure('local_key_error')
            if 'operation' in request:
                report=links['execute'](request,secret,base,clean)
                report['request']=name
            else:
                report=collect(request['count'],secret,enrich=supplement)
                report.update(request=name,state='ok' if report['stop'] in ('end','count') else 'partial')
        except Failure as exc:
            report=dict(request=name,state='failed',reason=str(exc),at=base['now']())
        if 'operation' in request:
            report['operation']=request['operation']
        base['dump'](result,report)


if __name__=='__main__':
    os.umask(0o077)
    try:
        process(Path(sys.argv[1])/REL)
    except (Failure,ValueError,OSError):
        sys.exit(1)
