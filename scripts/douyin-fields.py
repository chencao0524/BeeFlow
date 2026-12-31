"""Report schema, status and counts without persisting CLI responses."""
import json, re, subprocess, sys, tempfile
from pathlib import Path

def fields(obj, path='$'):
    yield path + ' ' + type(obj).__name__
    if isinstance(obj, dict):
        for key, value in obj.items():
            if re.fullmatch('[a-zA-Z_][a-zA-Z0-9_]{0,63}', key) and not re.search('token|cookie|secret|session|password|signature',key,re.I):
                yield from fields(value, path+'.'+key)
    elif isinstance(obj,list):
        for item in obj[:5]:
            yield from fields(item,path+'[]')

def check(cli, args):
    def run(extra):
        return subprocess.run([cli,*args,*extra],capture_output=True,timeout=60)
    help_result=run(['--help'])
    if help_result.returncode or b'--count' not in help_result.stdout+help_result.stderr:
        return {'status':'skipped_count_unconfirmed'}
    result=run(['--count','5'])
    try:
        data=json.loads(result.stdout)
    except (ValueError,UnicodeError):
        return {'status':'non_json'}
    return summarize(data, args, result.returncode)

def summarize(data, args, exit_code):
    outer = data if isinstance(data, dict) else {}
    payload = outer.get('data')
    payload = payload if isinstance(payload, dict) else {}
    body = payload.get('data')
    body = body if isinstance(body, dict) else {}
    err = payload.get('err_no')
    row = {'exit':exit_code, 'err_no':err if type(err) is int else None}
    if exit_code or outer.get('ok') is not True or row['err_no'] != 0:
        row['status']='unconfirmed'
        error = outer.get('error')
        if isinstance(error,dict) and re.fullmatch('[A-Z_]{2,50}',str(error.get('code'))):
            row['error']=error['code']
        return row
    items = body.get('AwemeList' if args[0]=='video' else 'Items')
    if not isinstance(items,list):
        return dict(row,status='unexpected_schema')
    row.update(status='records' if items else 'empty_page', count=len(items),
               fields=sorted(set(fields(body))))
    if type(body.get('HasMore')) is bool:
        row['has_more']=body['HasMore']
    for key in ['ItemIds','FilterReason']:
        if isinstance(body.get(key),(dict,list)):
            row[key+'_count']=len(body[key])
    return row

if __name__=='__main__':
    cli,folder=sys.argv[1:]
    report={}
    for args in [('video','list'),('user','favorites')]:
        try:
            row=check(cli,args)
        except subprocess.TimeoutExpired:
            row={'status':'timeout'}
        report[' '.join(args)]=row
        print(*args,row['status'],row.get('count',''),row.get('error',''))
    with tempfile.NamedTemporaryFile(mode='w',dir=Path(folder),prefix='fields-',suffix='.json',delete=False) as f:
        json.dump(report,f,indent=2)
        print(f.name)
    if any(r['status'] not in ('records','empty_page') for r in report.values()):
        sys.exit(1)
