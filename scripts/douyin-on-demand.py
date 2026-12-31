"""Only the interactive client starts a job. No listener, arbitrary commands or token transfer."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import plistlib
import re
import shutil
import runpy
import tempfile
import subprocess
import sys
import time
import uuid

ROOT=Path(__file__).resolve().parents[1]
LABEL='local.beeflow.douyin.query'
DOMAIN='gui/'+str(os.getuid())
TARGET=DOMAIN+'/'+LABEL
PLIST=Path.home()/'Library/LaunchAgents'/(LABEL+'.plist')
INSTALL=Path.home()/'Library/Application Support/BeeFlow/douyin/query'
OUT=ROOT/'workspace/batches/20261222-douyin-access-01/artifacts/requests'
FILES=('douyin.py','douyin_request.py','douyin_links.py','douyin_render.mjs')


def spec():
    return dict(Label=LABEL,ProgramArguments=['/usr/bin/python3','-I','-B',str(INSTALL/FILES[1]),str(ROOT)],
                ProcessType='Background',Umask=0o077)


def ctl(*args):
    return subprocess.run(['/bin/launchctl',*args],capture_output=True,timeout=15).returncode


def request(count,operation=None,links=None):
    if type(count)!=int or not 0<=count<=1000:
        raise ValueError('数量须为 1 到 1000，全部查询使用 --all')
    payload={'count':count}
    if operation:
        if not (INSTALL/FILES[2]).is_file():
            raise RuntimeError('按需服务需要升级。请运行 upgrade')
        mod=runpy.run_path(str(ROOT/'services'/FILES[2]))
        payload={'operation':operation,'links':[mod['canonical'](u) for u in links]}
        if not mod['validate'](dict(payload,request='0'*32)):
            raise ValueError('每次允许 1 至 5 条抖音链接，文稿可用性检查仅接受一条')
    if ctl('print',TARGET):
        raise RuntimeError('尚未加载按需查询服务')
    if OUT.resolve()!=OUT:
        raise RuntimeError('目录含符号链接')
    OUT.mkdir(mode=0o700,parents=True,exist_ok=True)
    fd=os.open(OUT/'client.lock',os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'r+') as lock:
        try:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError('另一个查询正在进行，请稍后重试')
        name=uuid.uuid4().hex
        pending=OUT/'pending.json'
        result=OUT/(name+'.json')
        if pending.exists():
            if time.time()-pending.stat().st_mtime<180:
                raise RuntimeError('已有未完成请求')
            raise RuntimeError('存在过期 pending.json，先确认任务已结束再移走该文件')
        with pending.open('x') as f:
            json.dump(dict(request=name,**payload),f)
        try:
            if ctl('kickstart',TARGET):
                raise RuntimeError('无法启动查询任务')
            deadline=time.monotonic()+180
            while time.monotonic()<deadline:
                if result.exists() and not result.is_symlink():
                    report=json.loads(result.read_text())
                    if report['request']!=name:
                        raise RuntimeError('请求编号不一致')
                    if report['state']=='failed':
                        raise RuntimeError(report['reason'])
                    return report
                time.sleep(0.5)
            raise RuntimeError('等待超时，可用 history 查看稍后返回的结果')
        finally:
            pending.unlink(missing_ok=True)


def history():
    if OUT.resolve()!=OUT:
        raise RuntimeError('目录含符号链接')
    for p in sorted(OUT.glob('*.json'),key=lambda f:f.lstat().st_mtime_ns,reverse=True):
        if re.fullmatch('[a-f0-9]{32}',p.stem) and not p.is_symlink():
            row=json.loads(p.read_text())
            if row.get('request')==p.stem and 'operation' not in row:
                yield row


def named_rows(r):
    aliases=OUT/'aliases.json'
    names=json.loads(aliases.read_text()) if aliases.is_file() and not aliases.is_symlink() else {}
    rendered={}
    for file in sorted(OUT.glob('rendered-*.json')):
        if not file.is_symlink():
            for record in json.loads(file.read_text())['rows']:
                rendered[record['tag']]=record['title']
    past={}
    for report in history():
        if report.get('state')!='ok' or report['at']>=r['at']:
            continue
        for old in report['rows']:
            if old['matched'] and old.get('title'):
                past.setdefault(old['tag'],old['title'])
    for item in r['rows']:
        tag=item['tag']
        public=item.get('public',{})
        title=public.get('title') if public.get('state')=='title' else None
        options=[('官方标题',item.get('title')),('官方描述摘要',(item.get('description') or '')[:60]),
                 ('浏览器公开页',title if public.get('source')=='browser' else rendered.get(tag)),('已核实分享文案',names.get(tag)),('历史标题',past.get(tag)),('公开页标题',title)]
        source,value=next(((s,v) for s,v in options if isinstance(v,str) and v.strip()),('待补','未知'))
        yield dict(item,display_name=''.join(c for c in value if c.isprintable())[:180],name_source=source)


def show(r):
    rows=list(named_rows(r))
    print(r['at'],'收藏 ID',r['total'],'匹配详情',r['matched'],'有名称或摘要',sum(x['name_source']!='待补' for x in rows),
          '页数',len(r['pages']),'已到末页' if r['complete'] else '未到末页 '+r['stop'])
    for i,item in enumerate(rows,1):
        print(i,item['tag'][:8],item['name_source'],item['display_name'],
              item['metrics'] if item['matched'] else '未匹配详情')
    print(OUT/(r['request']+'.json'))


def compare(a,b):
    def index(r):
        return {x['tag']:x['matched'] for x in r['rows']}
    old,new=index(a),index(b)
    common=set(old)&set(new)
    return {'两轮都缺详情':[k[:8] for k in sorted(common) if not old[k] and not new[k]],
            '补回详情':[k[:8] for k in sorted(common) if not old[k] and new[k]],
            '本轮缺失':[k[:8] for k in sorted(common) if old[k] and not new[k]],
            '仅在前一轮出现':len(old.keys()-new.keys()),'仅在本轮出现':len(new.keys()-old.keys())}


def install():
    if INSTALL.resolve()!=INSTALL or PLIST.resolve()!=PLIST or not  ctl('print',TARGET):
        raise RuntimeError('安装路径异常或任务已加载')
    if INSTALL.exists() or PLIST.exists():
        raise RuntimeError('已有安装文件，请先核实状态')
    INSTALL.mkdir(parents=True,mode=0o700)
    loaded=created=False
    try:
        for filename in FILES:
            shutil.copyfile(ROOT/'services'/filename,INSTALL/filename)
        PLIST.parent.mkdir(exist_ok=True)
        with PLIST.open('xb') as f:
            created=True
            plistlib.dump(spec(),f)
        if ctl('bootstrap',DOMAIN,str(PLIST)):
            raise RuntimeError('注册失败')
        loaded=True
        print('正在后台验证最近 9 条收藏…',flush=True)
        report=request(9)
        if report['state']!='ok':
            raise RuntimeError('首轮分页未完成')
        print('安装成功，返回',report['total'],'条，匹配',report['matched'],'条')
    except BaseException:
        if loaded and ctl('bootout',TARGET):
            raise RuntimeError('无法确认新任务已停止，保留新安装文件')
        if created:
            PLIST.unlink(missing_ok=True)
        for filename in FILES:
            (INSTALL/filename).unlink(missing_ok=True)
        INSTALL.rmdir()
        raise


def uninstall():
    if INSTALL.resolve()!=INSTALL or PLIST.resolve()!=PLIST or plistlib.loads(PLIST.read_bytes())!=spec():
        raise RuntimeError('未找到当前项目的匹配任务')
    if not ctl('print',TARGET) and ctl('bootout',TARGET):
        raise RuntimeError('停止任务失败')
    PLIST.unlink()
    for filename in FILES:
        (INSTALL/filename).unlink(missing_ok=True)
    INSTALL.rmdir()
    print('按需任务已移除，原定时服务、历史记录和登录状态保留')


def replace_file(path,content):
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as temp:
        temp.write(content)
    try:
        os.replace(temp.name,path)
    finally:
        Path(temp.name).unlink(missing_ok=True)


def upgrade():
    if (INSTALL.resolve()!=INSTALL or PLIST.resolve()!=PLIST or
            plistlib.loads(PLIST.read_bytes())!=spec() or ctl('print',TARGET)):
        raise RuntimeError('未找到当前项目的已加载任务')
    if any((INSTALL/f).is_symlink() for f in FILES) or (OUT/'pending.json').exists():
        raise RuntimeError('安装路径异常或存在未完成查询')
    if (INSTALL/FILES[0]).read_bytes()!=(ROOT/'services'/FILES[0]).read_bytes():
        raise RuntimeError('基础采集模块版本不一致，停止升级')
    paths=[INSTALL/FILES[2],INSTALL/FILES[3],INSTALL/FILES[1]]
    original={p:p.read_bytes() if p.exists() else None for p in paths}
    changed=[]
    try:
        for path in paths:
            content=(ROOT/'services'/path.name).read_bytes()
            if path.suffix=='.py':
                compile(content,str(path),'exec')
            else:
                subprocess.run(['/opt/homebrew/bin/node','--check',str(ROOT/'services'/path.name)],check=True,timeout=5)
            if original[path]!=content:
                replace_file(path,content)
                changed.append(path)
        # Verify the actual launchd worker using an offline, synthetic long URL.
        check=request(0,'resolve',['https://www.douyin.com/video/1000000000000000000'])
        if check.get('state')!='ok' or check['links'][0].get('state')!='video':
            raise RuntimeError('本地解析自检失败')
        print('按需服务升级成功。已验证后台长链接解析，短链联网由实际查询验证。')
    except BaseException:
        for path in reversed(changed):
            if original[path] is None:
                path.unlink(missing_ok=True)
            else:
                replace_file(path,original[path])
        raise


def match_links(report,snapshot):
    positions={item['tag']:(i,item['matched']) for i,item in enumerate(snapshot['rows'],1)}
    return [dict(row,position=positions.get(row.get('tag'),(None,None))[0],
                 matched=positions.get(row.get('tag'),(None,None))[1]) for row in report['links']]


def show_links(report):
    snapshot=next((r for r in history() if r.get('complete') and r.get('state')=='ok'),None)
    print('最新全量快照',snapshot['at'] if snapshot else '无')
    for row in match_links(report,snapshot or {'rows':[]}):
        print(row['index'],row['state'],row.get('tag','')[:8],
              '位置',row['position'],'收藏详情匹配',row['matched'],
              row.get('public',row.get('text_status','')))
    print(OUT/(report['request']+'.json'))


def main():
    os.umask(0o077)
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['install','uninstall','status','fetch','history','diff','latest','resolve','public','text-check','upgrade'])
    parser.add_argument('links',nargs='*')
    limit=parser.add_mutually_exclusive_group()
    limit.add_argument('--count',type=int,default=9)
    limit.add_argument('--all',action='store_true')
    args=parser.parse_args()
    if args.action in ('resolve','public','text-check'):
        show_links(request(0,args.action,args.links))
    elif args.links:
        parser.error('该操作不接受链接')
    elif args.action=='upgrade':
        upgrade()
    elif args.action=='install':
        install()
    elif args.action=='uninstall':
        uninstall()
    elif args.action=='status':
        print('按需任务未加载' if ctl('print',TARGET) else ('按需任务已加载，支持链接' if (INSTALL/FILES[2]).is_file() else '按需任务已加载，仅收藏'))
    elif args.action=='fetch':
        if not args.all and args.count<1:
            raise ValueError('请用 --all 查询全部')
        show(request(0 if args.all else args.count))
    elif args.action=='history':
        for r in history():
            print(r.get('at'),r['state'],r.get('reason',''),r.get('total'),r.get('matched'),r.get('stop'))
    else:
        reports=[r for r in history() if r['state']=='ok']
        if not reports:
            raise RuntimeError('尚无成功的按需查询')
        if args.action=='latest':
            show(reports[0])
        else:
            if len(reports)<2:
                raise RuntimeError('需要两轮成功的按需查询')
            a,b=reports[1],reports[0]
            print(a['at'],'→',b['at'])
            print(compare(a,b))
            if not (a['complete'] and b['complete']):
                print('仅比较请求范围，至少一轮未到末页')


if __name__=='__main__':
    try:
        main()
    except (RuntimeError,OSError,ValueError,subprocess.TimeoutExpired) as e:
        sys.exit(str(e))
