"""Compare one complete request with cursor pagination, without saving item IDs."""
import argparse
import os
from pathlib import Path
import runpy
import time
import uuid

diag=runpy.run_path(str(Path(__file__).with_name('douyin-missing.py')))

def compare(fetch, end, expected=9, refs=None):
    report={'expected':expected,'requests':[]}
    def request(count,upper):
        row,values,ref=fetch(count,upper)
        if refs is not None and ref:
            refs.append((len(report['requests'])+1,ref))
        report['requests'].append(dict(row,requested=count))
        if values is None:
            raise RuntimeError(row['state'])
        return values
    full,matched,_=request(expected,end)
    seen,details=set(),set()
    upper=end
    stop='limit'
    for _ in range(expected):
        keys,hits,cursor=request(min(5,expected-len(seen)),upper)
        seen.update(keys)
        details.update(hits)
        if not report['requests'][-1]['has_more']:
            stop='end'
            break
        if len(seen)>=expected:
            stop='expected_reached'
            break
        if type(cursor)!=int or not 10**15<=cursor<upper:
            stop='invalid_cursor'
            break
        upper=cursor
    report.update(batch_ids=len(full),batch_matches=len(matched),paged_ids=len(seen),
                  paged_matches=len(details),same_ids=full==seen,same_matches=matched==details,
                  missing_in_both=len((full&seen)-(matched|details)),stop=stop,
                  verified_nine=(expected==9 and len(full)==9 and full==seen and
                                 stop=='end' and not report['requests'][0]['has_more']))
    return report

if __name__=='__main__':
    os.umask(0o077)
    parser=argparse.ArgumentParser()
    parser.add_argument('--support',action='store_true',help='仅在本机显示本次请求编号，供官方支持排查')
    args=parser.parse_args()
    refs=[]
    try:
        report=compare(diag['fetch'],time.time_ns()//1000,refs=refs)
    except RuntimeError as exc:
        raise SystemExit('查询未完成 '+str(exc))
    dest=diag['DEST']
    if dest.resolve()!=dest:
        raise SystemExit('拒绝符号链接')
    dest.mkdir(parents=True,exist_ok=True)
    path=dest/('recheck-'+uuid.uuid4().hex[:12]+'.json')
    diag['w']['dump'](path,report)
    for r in report['requests']:
        print('请求',r['requested'],'ID',r['ids'],'详情',r['items'],'匹配',r['matched'],'还有下一页',r['has_more'])
    print('两种方式均覆盖 9 条并到末页',report['verified_nine'],'双方都未匹配的 ID 数',report['missing_in_both'])
    first=report['requests'][0]
    if 'missing_positions' in first:
        print('整批 ID 列表中未匹配的位置（从 1 开始，不保证等于 App 顺序）',first['missing_positions'])
    print(path)
    if args.support:
        for index,ref in refs:
            print('请求',index,'官方排查编号（仅本地显示）',ref)
