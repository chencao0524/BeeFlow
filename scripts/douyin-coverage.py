"""Compare three small favorites queries. Raw IDs stay in memory."""
import json
import runpy
import subprocess
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'workspace/batches/20261222-douyin-access-01/artifacts'
CLI = Path.home() / '.local/bin/douyin-open-cli'
summarize = runpy.run_path(str(ROOT/'scripts/douyin-fields.py'))['summarize']

def norm(value):
    if type(value) in (int,str) and str(value).isascii() and str(value).isdigit() and int(value)>0:
        return str(int(value))

def compare(pages):
    def ids(values):
        return {i for v in values if (i:=norm(v))}
    def details(page, key):
        bases = (item['ItemInfo'].get('BaseInfo') for item in page['Items']
                 if isinstance(item,dict) and isinstance(item.get('ItemInfo'),dict))
        return ids(base.get(key) for base in bases if isinstance(base,dict))
    base=ids(pages[0]['ItemIds'])
    stats=[]
    for page in pages:
        found=ids(page['ItemIds'])
        stats.append(dict(unique_ids=len(found), outside_first=len(found-base),
                          invalid_ids=sum(norm(v) is None for v in page['ItemIds']),
                          matched_id=len(found & details(page,'Id')),
                          matched_group_id=len(found & details(page,'GroupId'))))
    result={'pages':stats}
    for key in ('Id','GroupId'):
        initial=details(pages[0],key)
        combined=set().union(*(details(p,key) for p in pages))
        result[key]=dict(first_matches=len(base & initial), combined_matches=len(base & combined),
                         additional_matches=len((base & combined)-initial))
    return result

def main():
    end=time.time_ns()//1000
    pages=[]
    report={'queries':[]}
    for n in (5,1,2):
        try:
            p=subprocess.run([CLI,'user','favorites','--count',str(n),'--max-time',str(end)],
                             capture_output=True,timeout=60)
            data=json.loads(p.stdout)
        except (ValueError,OSError,subprocess.TimeoutExpired):
            print('未获得有效响应，已停止。')
            return 1
        row=summarize(data,('user','favorites'),p.returncode)
        row.pop('fields',None)
        print(n,row)
        if row['status'] not in ('records','empty_page'):
            return 1
        body=data['data']['data']
        if not isinstance(body.get('ItemIds'),list):
            print('缺少 ID 列表，无法对照。')
            return 1
        pages.append(body)
        report['queries'].append(dict(requested=n,**row))
        if n==5 and not body['ItemIds']:
            break
        if n!=2:
            time.sleep(1)
    report.update(compare(pages))
    with tempfile.NamedTemporaryFile('w',dir=OUT,prefix='coverage-',suffix='.json',delete=False) as f:
        json.dump(report,f,indent=2)
        print(f.name)
    return 0

if __name__=='__main__':
    raise SystemExit(main())
