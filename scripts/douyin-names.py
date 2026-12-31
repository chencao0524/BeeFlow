"""Read titles and compare official public page metadata. Never download media."""
import json
import os
import re
import runpy
import time
import uuid
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError

sample=runpy.run_path(str(Path(__file__).with_name('douyin-sample.py')))
w=sample['worker']
dest=sample['OUT'].parent/'selection'


class DouyinOnly(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        url=urlsplit(newurl)
        if url.scheme!='https' or url.hostname not in ('www.douyin.com','douyin.com','m.douyin.com'):
            return None
        return super().redirect_request(req,fp,code,msg,headers,newurl)


class Head(HTMLParser):
    def __init__(self):
        super().__init__()
        self.title=''
        self.og=''
        self.in_title=False
    def handle_starttag(self,tag,attrs):
        if tag=='title':
            self.in_title=True
        if tag=='meta' and dict(attrs).get('property')=='og:title':
            self.og=dict(attrs).get('content') or ''
    def handle_endtag(self,tag):
        if tag=='title':
            self.in_title=False
    def handle_data(self,text):
        if self.in_title:
            self.title+=text


def clean(text):
    return re.sub(r'\d{16,}', '[编号]',sample['clean'](text))[:100]


def public(key):
    if not re.fullmatch('[0-9]{16,20}',key):
        return 'no_public_id',''
    url='https://www.douyin.com/video/'+key
    try:
        with build_opener(DouyinOnly()).open(Request(url,headers={'Accept':'text/html'}),timeout=6) as resp:
            actual=urlsplit(resp.geturl()).path.rstrip('/')
            if actual not in ('/video/'+key,'/note/'+key):
                return 'redirected',''
            if resp.headers.get_content_type()!='text/html':
                return 'not_html',''
            page=Head()
            page.feed(resp.read(262144).decode('utf-8','replace'))
    except HTTPError as exc:
        return 'http_'+str(exc.code),''
    except (URLError, OSError, ValueError):
        return 'network_error',''
    title=clean(page.og or page.title)
    if any(word in title for word in ('验证','访问受限','登录抖音','安全检查')):
        return 'verification',''
    if any(word in title for word in ('已删除','已下架','无法查看','作品不存在','私密作品')):
        return 'visibility_notice',title
    if not title or title in ('抖音','抖音 - 记录美好生活','抖音短视频','抖音，记录美好生活'):
        return 'no_metadata',''
    return ('note_title' if actual.startswith('/note/') else 'page_title'),title


def inventory(page,lookup):
    keys=[w['number'](v) for v in page['ItemIds']]
    if None in keys or len(set(keys))!=len(keys) or len(keys)>9:
        raise ValueError('ID 列表异常，已停止。')
    rows=dict(sample['matched'](page,set(keys)))
    result=[]
    for i,key in enumerate(keys,1):
        row=rows.get(key)
        base=w['obj']((row or {}).get('BaseInfo'))
        title=clean(base.get('ItemTitle'))
        desc=clean(base.get('Desc'))
        state,web=lookup(key)
        name,source=next(((v,k) for v,k in [(title,'作品标题'),
            (web if state in ('page_title','note_title') else '','网页标题'),
            (desc[:55],'描述摘要')] if v),('未知','未取得'))
        result.append(dict(position=i,matched=row is not None,name=name,source=source,public=state))
    return result


def main():
    os.umask(0o077)
    if dest.resolve()!=dest:
        raise SystemExit('拒绝符号链接')
    try:
        page=w['query']('favorites',9,time.time_ns()//1000)
    except w['Failure'] as e:
        raise SystemExit(str(e))
    report=dict(at=w['now'](),has_more=page['HasMore'],items=len(page['Items']))
    blocked=False
    def lookup(key):
        nonlocal blocked
        if blocked:
            return 'skipped',''
        state,title=public(key)
        blocked=state in ('verification','http_403','http_429','network_error')
        time.sleep(0.5)
        return state,title
    report['rows']=inventory(page,lookup)
    dest.mkdir(parents=True,exist_ok=True)
    path=dest/('names-'+uuid.uuid4().hex[:12]+'.json')
    w['dump'](path,report)
    for r in report['rows']:
        print(r['position'],'有详情' if r['matched'] else '未匹配',r['source'],r['name'],r['public'])
    print(path)


if __name__=='__main__':
    main()
