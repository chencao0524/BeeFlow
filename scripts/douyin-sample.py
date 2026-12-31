"""Bounded favorites comparison and explicit, per-item local selection."""
import json
import os
from pathlib import Path
import re
import runpy
import sys
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
worker = runpy.run_path(str(ROOT/'services/douyin.py'))
OUT = ROOT/worker['REL']
Failure = worker['Failure']
number = worker['number']
obj = worker['obj']


def matched(page, allowed):
    for row in worker['details'](page):
        base = obj(row.get('BaseInfo'))
        candidates = {number(base.get(k)) for k in ('Id','GroupId')} & allowed
        if len(candidates)==1:
            yield candidates.pop(), row


def compare(query, end):
    first = query('favorites',5,end)
    target = worker['identifiers'](first)
    selected = dict(matched(first,target))
    original = set(selected)
    report = dict(at=worker['now'](),first=worker['info'](first),pages=[])
    cursor = end
    seen = set()
    recovered = set()
    stop = 'limit'
    for _ in range(min(len(target),5)):
        if original==target:
            stop='all_matched'
            break
        page = query('favorites',1,cursor)
        ids = worker['identifiers'](page)
        seen.update(ids & target)
        found = dict(matched(page,ids & target))
        recovered.update(found)
        for key,row in found.items():
            selected.setdefault(key,row)
        report['pages'].append(dict(ids=len(ids), matched=len(found), outside=len(ids-target),
                                    has_more=page['HasMore'], filters=len(obj(page.get('FilterReason')))))
        if not page['HasMore']:
            stop='end'
            break
        nxt=page.get('Cursor')
        if type(nxt) is not int or not 10**15<=nxt<cursor:
            stop='cursor_not_advancing_or_wrong_unit'
            break
        cursor=nxt
    report.update(stop=stop, single_page_ids=len(seen), recovered=len(recovered-original),
                  matched=len(selected), unmatched=len(target-set(selected)))
    return report, list(selected.items())


def clean(text):
    if not isinstance(text,str):
        return ''
    line=''.join(c if c.isprintable() else ' ' for c in text)
    return re.sub(r'(?i)(?:https?://|www\.)\S+', '[链接已移除]',line).strip()


def sample(row):
    base=obj(row.get('BaseInfo'))
    stats=obj(row.get('StatisticsInfo'))
    cover=obj(obj(row.get('VideoInfo')).get('Cover'))
    def count(value):
        return value if type(value) is int and value>=0 else None
    return dict(text={k:clean(base.get(k)) for k in ('ItemTitle','Caption','Desc')},
                created=count(base.get('CreateTime')),
                metrics={k:count(stats.get(k)) for k in worker['METRICS']},
                cover={k:count(cover.get(k)) for k in ('Width','Height')})


def probe(video_id):
    p=worker['invoke']('video','text','--video-id',video_id)
    try:
        result=obj(json.loads(p.stdout))
    except ValueError:
        return 'invalid_response'
    payload=obj(result.get('data'))
    if p.returncode or result.get('ok') is not True or payload.get('err_no')!=0:
        code=obj(result.get('error')).get('code')
        if code in ('AUTH_REQUIRED','AUTH_REFRESH_FAILED','REQUEST_TIMEOUT','NETWORK_ERROR','RATE_LIMITED'):
            return code.lower()
        if 'item_id not available' in str(payload.get('err_msg','')).lower():
            return 'item_unavailable'
        if type(payload.get('err_no')) is int and payload['err_no']!=0:
            return 'api_error'
        return 'cli_error' if p.returncode else 'unexpected_envelope'
    value=obj(payload.get('data')).get('high_quality_text')
    return 'nonempty' if isinstance(value,str) and value.strip() else 'empty_or_unknown'


def main():
    os.umask(0o077)
    if OUT.resolve()!=OUT:
        sys.exit('输出目录包含符号链接')
    report, rows=compare(worker['query'],time.time_ns()//1000)
    run=uuid.uuid4().hex[:12]
    dest=OUT.parent/'selection'
    if dest.resolve()!=dest:
        sys.exit('输出目录包含符号链接')
    dest.mkdir(parents=True,exist_ok=True)
    worker['dump'](dest/('audit-'+run+'.json'),report)
    print('唯一 ID',report['first']['unique_ids'],'补回详情',report['recovered'],
          '匹配总数',report['matched'],'未匹配',report['unmatched'],'结束原因',report['stop'])
    if not rows or not sys.stdin.isatty():
        return
    for i,(_,row) in enumerate(rows,1):
        print(i, next((v[:60] for v in sample(row)['text'].values() if v),'无标题'))
    answer=input('选择允许存入 BeeFlow 工作区供三个 Agent 分析的样本。输入一个序号，仅保存其标题、文案、发布时间、互动数和封面尺寸。回车跳过：').strip()
    if answer not in [str(i) for i in range(1,len(rows)+1)]:
        return
    key,row=rows[int(answer)-1]
    record=sample(row)
    record.update(sample='S-'+run, sampled_at=report['at'], use='internal_analysis_only')
    output=dest/('sample-'+run+'.json')
    worker['dump'](output,record)
    print(output)
    if number(obj(row.get('BaseInfo')).get('Id'))==key and input('是否用官方接口检查这条作品能否返回文稿？仅保存可用性，不保存文稿。输入 y 确认，默认跳过：').strip().lower()=='y':
        record['text_probe']=probe(key)
        worker['dump'](output,record)
        print('文稿检查',record['text_probe'])


if __name__=='__main__':
    try:
        main()
    except Failure as exc:
        sys.exit('官方查询未完成 '+str(exc))
