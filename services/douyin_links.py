"""Resolve only canonical Douyin URLs. Never load redirects as arbitrary URLs."""
import hashlib
import hmac
from html.parser import HTMLParser
import json
import re
from urllib.error import HTTPError
from urllib.parse import parse_qs, urljoin, urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, Request


class StopRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def canonical(url):
    if not isinstance(url,str) or not url.isascii() or any(ord(c)<=32 or ord(c)==127 for c in url):
        raise ValueError('invalid_link')
    u=urlsplit(url)
    if u.scheme!='https':
        raise ValueError('invalid_link')
    if u.netloc=='v.douyin.com' and re.fullmatch(r'/[a-zA-Z0-9_-]{4,40}/?',u.path):
        return 'https://v.douyin.com'+u.path.rstrip('/')+'/'
    if u.netloc in ('www.douyin.com','douyin.com','m.douyin.com','www.iesdouyin.com','iesdouyin.com','jingxuan.douyin.com'):
        match=re.fullmatch(r'/(?:m/|share/)?(video|note)/([1-9][0-9]{15,19})/?',u.path)
        if match:
            return 'https://www.douyin.com/'+match[1]+'/'+match[2]
        modal=parse_qs(u.query).get('modal_id',[''])[0]
        if u.netloc=='www.douyin.com' and re.fullmatch('[1-9][0-9]{15,19}',modal):
            return 'https://www.douyin.com/video/'+modal
    raise ValueError('invalid_link')


def validate(data):
    op=data.get('operation')
    links=data.get('links')
    return (set(data)=={'request','operation','links'} and op in ('resolve','public','text-check')
            and isinstance(links,list) and 1<=len(links)<=(1 if op=='text-check' else 5)
            and all(canonical(x)==x for x in links))


def get(url, head_only=False):
    req=Request(url,headers={'Accept':'text/html'})
    try:
        with build_opener(StopRedirect()).open(req,timeout=6) as response:
            if head_only or response.headers.get_content_type()!='text/html':
                return 'no_metadata',''
            return 'html',response.read(262144).decode('utf-8','replace')
    except HTTPError as exc:
        with exc:
            if exc.code in (301,302,303,307,308) and exc.headers.get('Location'):
                return 'redirect',urljoin(url,exc.headers['Location'])
            return 'http_'+str(exc.code),''
    except (OSError,ValueError):
        return 'network_error',''


def resolve(url):
    for _ in range(4):
        try:
            url=canonical(url)
        except ValueError:
            return None,'unsupported_redirect'
        if url.startswith('https://www.douyin.com/'):
            _,kind,key=url.rsplit('/',2)
            return key,kind
        status,value=get(url,True)
        if status!='redirect':
            return None,status
        url=value
    return None,'redirect_limit'


class Title(HTMLParser):
    def __init__(self):
        super().__init__()
        self.active=False
        self.title=''
        self.og=''

    def handle_starttag(self,tag,attrs):
        if tag=='title':
            self.active=True
        if tag=='meta' and dict(attrs).get('property')=='og:title':
            self.og=dict(attrs).get('content') or ''

    def handle_data(self,text):
        if self.active:
            self.title+=text

    def handle_endtag(self,tag):
        if tag=='title':
            self.active=False


def metadata(key,kind,clean):
    urls=['https://www.douyin.com/'+kind+'/'+key]
    if kind=='video':
        urls.insert(0,'https://jingxuan.douyin.com/m/video/'+key)
    for url in urls:
        status,html=get(url)
        if status in ('redirect','http_404') and url!=urls[-1]:
            if status=='redirect' and any(word in html.lower() for word in ('captcha','verify','login','passport')):
                return {'state':'verification'}
            continue
        if status!='html':
            return {'state':status}
        parser=Title()
        parser.feed(html)
        title=clean(parser.og or parser.title)[:180]
        if any(x in title for x in ('验证码','安全验证','访问受限','登录抖音','安全检查')):
            return {'state':'verification'}
        if any(x in title for x in ('作品已删除','作品已下架','作品不存在','私密作品')):
            return {'state':'visibility_notice','notice':title}
        if title and title not in ('抖音','抖音精选','抖音 - 记录美好生活','抖音，记录美好生活','抖音短视频'):
            return {'state':'title','title':title,'source':urlsplit(url).hostname}
    return {'state':'no_metadata'}


def probe(key,base):
    p=base['invoke']('video','text','--video-id',key)
    try:
        r=base['obj'](json.loads(p.stdout))
    except ValueError:
        return 'invalid_response'
    payload=base['obj'](r.get('data'))
    if p.returncode or r.get('ok') is not True or payload.get('err_no')!=0:
        code=base['obj'](r.get('error')).get('code')
        if code in ('AUTH_REQUIRED','AUTH_REFRESH_FAILED','REQUEST_TIMEOUT','NETWORK_ERROR','RATE_LIMITED'):
            return code
        if 'item_id not available' in str(payload.get('err_msg','')).lower():
            return 'item_unavailable'
        return 'not_confirmed'
    text=base['obj'](payload.get('data')).get('high_quality_text')
    return 'nonempty' if isinstance(text,str) and text.strip() else 'empty_or_unknown'


def execute(data,secret,base,clean):
    rows=[]
    for i,url in enumerate(data['links'],1):
        key,kind=resolve(url)
        row={'index':i,'state':kind}
        rows.append(row)
        if not key:
            continue
        row['tag']=hmac.new(secret,key.encode(),hashlib.sha256).hexdigest()[:24]
        if data['operation']=='public':
            row['public']=metadata(key,kind,clean)
        if data['operation']=='text-check':
            row['text_status']=probe(key,base) if kind=='video' else 'unsupported_type'
    return dict(operation=data['operation'],at=base['now'](),links=rows,
                state='ok' if all('tag' in r for r in rows) else 'partial')
