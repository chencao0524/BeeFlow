"""Shared Chrome snapshot reader. Store only selected card fields and local pseudonyms."""
import argparse
import datetime as dt
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import uuid

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'workspace/batches/20261222-douyin-access-01/artifacts/chrome'
KEY=Path.home()/'Library/Application Support/BeeFlow/douyin/request-key'


def clean(s):
    if not isinstance(s,str):
        return ''
    s=' '.join(''.join(c if c.isprintable() else ' ' for c in s).split())
    return re.sub(r'(?i)(?:https?://|www\.)\S+|\d{16,}', '[已省略]',s)[:500]


def normalize(data,key):
    if len(key)!=32 or data.get('state')!='ok' or not data.get('rows'):
        raise ValueError('未确认收藏列表，保留上次快照')
    rows={}
    for item in data['rows']:
        raw=item.get('id')
        if not isinstance(raw,str) or not re.fullmatch('[1-9][0-9]{15,19}',raw):
            raise ValueError('作品标识无效')
        tag=hmac.new(key,raw.encode(),hashlib.sha256).hexdigest()[:24]
        likes=clean(item.get('likes'))
        rows[tag]=dict(tag=tag,author=clean(item.get('author')),caption=clean(item.get('caption')),
                       likes_display=likes if re.fullmatch(r'[0-9]{1,10}(?:\.[0-9]+)?[万亿]?',likes) else None)
    return dict(source='chrome',at=dt.datetime.now(dt.timezone.utc).isoformat(),
                complete=data.get('complete') is True and len(rows)==len(data['rows']),
                total=len(rows),rows=list(rows.values()))


def save(data):
    if OUT.resolve()!=OUT or KEY.is_symlink():
        raise ValueError('路径异常')
    OUT.mkdir(parents=True,exist_ok=True,mode=0o700)
    key=KEY if KEY.exists() else OUT/'.local-key'
    if key.is_symlink():
        raise ValueError('路径异常')
    if not key.exists():
        with key.open('xb') as f:
            f.write(os.urandom(32))
    report=normalize(data,key.read_bytes())
    path=OUT/(dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S%f')+'-'+uuid.uuid4().hex[:8]+'.json')
    with path.open('x') as f:
        json.dump(report,f,ensure_ascii=False,indent=2)
    print(path.relative_to(ROOT))
    return report


def fetch():
    proc=subprocess.run(['/opt/homebrew/bin/node',str(ROOT/'scripts/douyin-chrome.mjs')],
                        timeout=12,capture_output=True,text=True)
    if proc.returncode or not proc.stdout:
        raise ValueError('Chrome 连接失败')
    data=json.loads(proc.stdout)
    if data.get('state')=='unavailable':
        raise ValueError('终端未连上 Chrome 9222，请用 Chrome DevTools MCP 读取并导入')
    if data.get('state')=='open_favorites':
        raise ValueError('请在专用 Chrome 打开唯一的「我的 → 收藏 → 视频」页面')
    return data


def show(r,detail):
    print('Chrome 收藏快照 UTC',r['at'],'已读取',r['total'],'已见末尾' if r['complete'] else '仅当前加载范围',
          '有文案',sum(bool(x['caption']) for x in r['rows']))
    if detail:
        for x in r['rows']:
            print(x['tag'][:8],x['author'],x['caption'][:70],'点赞',x['likes_display'] or '未知')


def main():
    os.umask(0o077)
    parser=argparse.ArgumentParser(description='Chrome 只读收藏。旧命令使用 ./beeflow douyin cli <命令>')
    parser.add_argument('action',choices=['fetch','import','status','latest','favorites','insights','history','diff'])
    args=parser.parse_args()
    if args.action in ('fetch','import'):
        show(save(fetch() if args.action=='fetch' else json.load(sys.stdin)),True)
        return
    if OUT.resolve()!=OUT:
        raise ValueError('路径异常')
    files=sorted((p for p in OUT.glob('*.json') if not p.is_symlink()),reverse=True)
    if not files:
        raise ValueError('暂无 Chrome 快照，请先读取收藏页')
    r=json.loads(files[0].read_text())
    if args.action=='diff':
        if len(files)<2:
            raise ValueError('需要两份 Chrome 快照')
        old=json.loads(files[1].read_text())
        a,b=({x['tag'] for x in report['rows']} for report in (r,old))
        print('两次已加载列表比较，本次独有',len(a-b),'上次独有',len(b-a))
    elif args.action=='history':
        for p in files:
            show(json.loads(p.read_text()),False)
    else:
        show(r,args.action in ('favorites','latest'))


if __name__=='__main__':
    try:
        main()
    except (ValueError,TypeError,AttributeError,OSError,subprocess.TimeoutExpired) as exc:
        sys.exit(str(exc) if type(exc) is ValueError else 'Chrome 读取失败，请检查连接或输入格式')
