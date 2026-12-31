"""Manage the current user's BeeFlow LaunchAgent from a normal macOS terminal."""
import argparse
import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
STATE = Path.home()/'Library/Application Support/BeeFlow/douyin'
LABEL = 'local.beeflow.douyin'
DOMAIN = 'gui/'+str(os.getuid())
PLIST = Path.home()/'Library/LaunchAgents'/(LABEL+'.plist')
WORKER = STATE/'worker.py'
PYTHON = '/usr/bin/python3'
STATUS = ROOT/'workspace/batches/20261222-douyin-access-01/artifacts/snapshots/status.json'


def spec(minutes):
    return dict(Label=LABEL, ProgramArguments=[PYTHON,'-I',str(WORKER),str(ROOT),'scheduled'],
                StartInterval=minutes*60,RunAtLoad=True,ProcessType='Background',Umask=0o077)


def ctl(*args):
    return subprocess.run(['/bin/launchctl',*args],capture_output=True,timeout=15).returncode


def run(mode):
    return subprocess.run([PYTHON,'-I',str(WORKER),str(ROOT),mode]).returncode


def install(minutes):
    if PLIST.exists() or WORKER.exists() or not ctl('print',DOMAIN+'/'+LABEL):
        sys.exit('发现已有服务或安装文件，请先检查状态。升级时先执行 uninstall。')
    if STATE.resolve()!=STATE or PLIST.resolve()!=PLIST:
        sys.exit('安装路径包含符号链接，停止安装。')
    STATE.mkdir(mode=0o700,parents=True,exist_ok=True)
    PLIST.parent.mkdir(exist_ok=True)
    source = (ROOT/'services/douyin.py').read_bytes()
    with WORKER.open('xb') as f:
        f.write(source)
    created = loaded = False
    try:
        print('正在验证前台只读访问及收藏匹配…',flush=True)
        if run('diagnose'):
            sys.exit('前台检查未通过，未启用定时任务。请检查登录与网络。')
        prior = STATUS.read_bytes()
        with PLIST.open('xb') as f:
            created=True
            plistlib.dump(spec(minutes),f)
        if ctl('bootstrap',DOMAIN,str(PLIST)):
            sys.exit('无法加载当前用户的 LaunchAgent。')
        loaded = True
        print('正在验证后台首次同步…',flush=True)
        for _ in range(120):
            time.sleep(1)
            raw = STATUS.read_bytes()
            if raw==prior:
                continue
            state = json.loads(raw)
            if state['mode']!='scheduled' or state['state']=='running':
                continue
            if state['state']=='ok':
                print('后台验证通过，同步间隔',minutes,'分钟。')
                return
            break
        sys.exit('后台未通过检查，保留前台快照，撤销定时任务。')
    except BaseException:
        if loaded and ctl('bootout',DOMAIN+'/'+LABEL):
            sys.exit('卸载未确认，请检查 launchctl 状态，安装文件暂时保留。')
        if created:
            PLIST.unlink(missing_ok=True)
        WORKER.unlink(missing_ok=True)
        raise


def uninstall():
    if not PLIST.exists() or plistlib.loads(PLIST.read_bytes()).get('ProgramArguments')!=spec(30)['ProgramArguments']:
        sys.exit('未找到与此项目匹配的任务，未改动文件。')
    if not ctl('print',DOMAIN+'/'+LABEL) and ctl('bootout',DOMAIN+'/'+LABEL):
        sys.exit('停止任务失败，文件已保留。')
    PLIST.unlink()
    WORKER.unlink(missing_ok=True)
    print('定时同步已停止，历史和登录状态保留。')


if __name__=='__main__':
    os.umask(0o077)
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['install','uninstall','once','diagnose','status'])
    parser.add_argument('--minutes',type=int,default=30)
    args=parser.parse_args()
    if args.action=='install':
        if not 15<=args.minutes<=1440:
            parser.error('间隔范围为 15 至 1440 分钟')
        install(args.minutes)
    elif args.action=='uninstall':
        uninstall()
    elif args.action=='status':
        print('当前用户任务已加载' if not ctl('print',DOMAIN+'/'+LABEL) else '未确认任务已加载')
    else:
        source=WORKER if WORKER.exists() else ROOT/'services/douyin.py'
        sys.exit(subprocess.call([PYTHON,'-I',str(source),str(ROOT),args.action]))
