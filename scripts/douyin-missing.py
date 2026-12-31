"""Diagnose missing favorites metadata. Only call user favorites, never video text."""
import json
import os
from pathlib import Path
import re
import runpy
import sys
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
w = runpy.run_path(str(ROOT/'services/douyin.py'))
DEST = (ROOT/w['REL']).parent/'selection'
Failure = w['Failure']


def inspect(result, exit_code):
    outer = w['obj'](result)
    data = w['obj'](outer.get('data'))
    err = data.get('err_no')
    row = {'at':w['now'](), 'exit':exit_code, 'err_no':err if type(err) is int else None}
    ref = data.get('log_id')
    if not isinstance(ref,str) or not re.fullmatch('[A-Za-z0-9_-]{10,96}',ref):
        ref = None
    if exit_code or outer.get('ok') is not True or row['err_no']!=0:
        code=w['obj'](outer.get('error')).get('code')
        row['state']=code if code in ('AUTH_REQUIRED','RATE_LIMITED','AUTH_REFRESH_FAILED','REQUEST_TIMEOUT') else 'query_failed'
        return row,None,ref
    body=w['obj'](data.get('data'))
    ids,items,filters=body.get('ItemIds'),body.get('Items'),body.get('FilterReason')
    if not isinstance(ids,list) or not isinstance(items,list) or type(body.get('HasMore')) is not bool:
        return dict(row,state='unexpected_schema'),None,ref
    keys=w['identifiers'](body)
    bases=[w['obj'](r.get('BaseInfo')) for r in w['details'](body) if isinstance(r,dict)]
    mapped=set()
    conflicts=0
    for base in bases:
        candidates={w['number'](base.get(k)) for k in ('Id','GroupId')} & keys
        if len(candidates)==1:
            mapped.update(candidates)
        elif len(candidates)>1:
            conflicts+=1
    if not ids and not items:
        state='empty'
    elif not items:
        state='ids_without_items'
    elif len(keys)!=len(ids) or conflicts or len(mapped)!=len(items):
        state='check_mapping'
    elif keys-mapped:
        state='partial_items'
    else:
        state='complete'
    # Compute positions from IDs, never by zipping details with the ID list.
    if len(keys)==len(ids) and not conflicts:
        row['missing_positions']=[i for i,v in enumerate(ids,1) if w['number'](v) not in mapped]
    row.update(state=state,ids=len(ids),items=len(items),matched=len(mapped),
               has_more=body['HasMore'],filters=len(filters) if isinstance(filters,(list,dict)) else None,
               conflicting_ids=conflicts)
    return row,(keys,mapped,body.get('Cursor')),ref


def run(fetch,end):
    report={'requests':[]}
    refs={}
    def request(label,count,upper):
        row,values,ref=fetch(count,upper)
        row.update(label=label,count=count,has_log_id=bool(ref))
        report['requests'].append(row)
        if ref:
            refs[label]=ref
        return values
    first=request('batch',5,end)
    if first is None:
        return report,refs
    target,initial,_=first
    seen,found=set(),set()
    stop='page_limit'
    for i in range(min(len(target),5)):
        page=request('single_'+str(i+1),1,end)
        if page is None:
            stop='query_failed'
            break
        keys,matched,cursor=page
        seen.update(keys)
        found.update(matched)
        if not report['requests'][-1]['has_more']:
            stop='end'
            break
        if type(cursor) is not int or not 10**15<=cursor<end:
            stop='invalid_cursor'
            break
        end=cursor
    report.update(stop=stop,same_ids=seen==target,missing_both=len(target & seen - initial - found),
                  recovered=len((found-initial)&target))
    return report,refs


def fetch(count,end):
    try:
        p=w['invoke']('user','favorites','--count',str(count),'--max-time',str(end))
        return inspect(json.loads(p.stdout),p.returncode)
    except (Failure,ValueError) as exc:
        return {'state':str(exc) if isinstance(exc,Failure) else 'invalid_response'},None,None


def main():
    os.umask(0o077)
    if DEST.resolve()!=DEST:
        sys.exit('拒绝符号链接')
    report,refs=run(fetch,time.time_ns()//1000)
    for row in report['requests']:
        print(row['label'],row['state'],'ID',row.get('ids'),'Items',row.get('items'),'匹配',row.get('matched'))
    if 'same_ids' not in report:
        sys.exit('未取得有效首屏，不生成样本。')
    DEST.mkdir(parents=True,exist_ok=True)
    name='missing-'+uuid.uuid4().hex[:12]+'.json'
    w['dump'](DEST/name,report)
    print(DEST/name)
    if refs:
        print('以下仅为官方排查用请求编号，未保存到共享目录。无需发给 Agent。')
        for label,ref in refs.items():
            print(label,ref)


if __name__=='__main__':
    main()
