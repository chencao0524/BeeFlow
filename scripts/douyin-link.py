"""Check a Douyin redirect against existing local aliases. No login, media or raw IDs saved."""
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import runpy
import sys
from urllib.parse import urljoin, urlsplit, parse_qs
from urllib.request import build_opener, HTTPRedirectHandler, Request
from urllib.error import HTTPError, URLError

root=Path(__file__).resolve().parents[1]
worker=runpy.run_path(str(root/'services/douyin.py'))
folder=(root/worker['REL']).parent/'requests'
domains={'v.douyin.com','www.douyin.com','www.iesdouyin.com','iesdouyin.com','m.douyin.com','douyin.com'}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args):
        return None


def resolve(url):
    opener=build_opener(NoRedirect())
    for _ in range(5):
        u=urlsplit(url)
        if u.scheme!='https' or u.netloc not in domains:
            raise ValueError('非预期跳转，已停止')
        m=re.fullmatch(r'/(?:share/)?(video|note)/(\d{16,20})/?',u.path)
        if m:
            return m.group(2),m.group(1)
        modal=parse_qs(u.query).get('modal_id', [''])[0]
        if u.hostname=='www.douyin.com' and re.fullmatch(r'\d{16,20}',modal):
            return modal,'modal'
        if u.hostname!='v.douyin.com' or not re.fullmatch(r'/[A-Za-z0-9_-]+/?',u.path):
            break
        try:
            with opener.open(Request(url,headers={'Accept':'text/html'}),timeout=10):
                break
        except HTTPError as e:
            if e.code not in (301,302,303,307,308) or not e.headers.get('Location'):
                raise ValueError('短链未返回可核对的跳转')
            url=urljoin(url,e.headers['Location'])
            e.close()
    raise ValueError('未识别作品地址，请使用浏览器跳转后的抖音长链接')


def identify(key,secret,report):
    tag=hmac.new(secret,key.encode(),hashlib.sha256).hexdigest()[:24]
    for i,r in enumerate(report['rows'],1):
        if hmac.compare_digest(tag,r['tag']):
            return dict(tag=tag[:8],position=i,matched=r['matched'])
    return {'position':None}


def main():
    key,kind=resolve(sys.argv[1])
    if folder.resolve()!=folder:
        raise ValueError('目录异常')
    for p in sorted(folder.glob('*.json'),key=lambda p:p.lstat().st_mtime_ns,reverse=True):
        if p.is_symlink() or not re.fullmatch('[a-f0-9]{32}',p.stem):
            continue
        report=json.loads(p.read_text())
        if report.get('complete') and report.get('state')=='ok':
            result=identify(key,(worker['STATE']/'request-key').read_bytes(),report)
            print('跳转类型',kind,'收藏快照',report['at'])
            if result['position'] is None:
                sys.exit('跳转 ID 未匹配到最近全量快照')
            print('代号',result['tag'],'接口位置',result['position'],'详情匹配',result['matched'])
            return
    sys.exit('没有全量快照')


if __name__=='__main__':
    try:
        main()
    except (OSError,URLError,ValueError) as e:
        sys.exit(str(e) if type(e) is ValueError else '网络或本地读取失败')
