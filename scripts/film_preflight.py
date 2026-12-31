"""BeeFlow short-video preflight. Offline, no publishing or inferred audience approval."""
import argparse
import datetime as dt
import hashlib
import json
import math
import re
import unicodedata
import wave
from pathlib import Path
from urllib.parse import urlsplit

ACTIVE='docs/film/preflight.json'
PLACEHOLDERS={'待填','待定','待补','待验','占位','略','通过','无','无问题','符合','是','ok','todo','tbd','...','...待补','待填写'}
def kind(text):
    return isinstance(text,str) and bool(text.strip()) and text.lower().strip() not in PLACEHOLDERS

def path(b,rel):
    if not isinstance(rel,str) or not rel or Path(rel).is_absolute() or '..' in Path(rel).parts:
        raise ValueError('须提供批次内的相对路径')
    p=b/rel
    if p!=p.resolve() or not p.is_file() or not p.stat().st_size:
        raise ValueError('缺文件、空文件或路径包含符号链接 '+rel)
    return p

def read(b,rel):
    return json.loads(path(b,rel).read_text(encoding='utf-8'))

def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for row in iter(lambda:f.read(1024*1024),b''):h.update(row)
    return h.hexdigest()

def norm(s):
    return re.sub(r'[^a-z0-9\u3400-\u9fff]+','',str(s).lower())
def clean(s):
    return s.replace('|','').strip()
def present(value,group):
    return any(norm(word) in norm(value) for word in group if norm(word))
def url(x):
    if not kind(x):return False
    q=urlsplit(x)
    return bool(q.scheme in ('http','https') and q.hostname and '.' in q.hostname and not q.username and not q.password
                and not re.search(r'(?:^|&)(?:token|sign|signature|cookie|secret|x-amz-[a-z-]+)=',q.query,re.I))
def seconds(t):
    return isinstance(t,(int,float)) and not isinstance(t,bool) and math.isfinite(t)

def template(n):
    return {'version':1,'expected':n,'require_trend':False,'script':'docs/film/scripts.json','evidence':'docs/film/evidence.json',
        'review':'docs/film/review.json','pilot':'docs/film/pilot.json','audience':'','portfolio':'','forbidden':[],
        'checks':[dict(k=i,mode='spoken',digital_human=False,digital_human_request='',audience='',need='',issue='',subject=[],contrast=[],frame='',screen_text=[],action='',
            at2='',clue='',clue_s=None,payoff='',explain='',finish='',discussion='',topics=[],signals=[],connection='',
            sources=[],boundary='',skin='',quality='',risks='')for i in range(1,n+1)]}

def signature(data):
    return hashlib.sha256(json.dumps(data,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()

# Editorial prompts from the existing per-clip checklist. Only the first rule is
# a project-wide exclusion. Other matches require context, not automatic deletion.
WORDING_RULES=(
    ('项目避用',re.compile(r'擦边球?'),'改为具体动作，如“球先碰到台面还是侧面？”'),
    ('歧义',re.compile(r'擦[着著到过]边|走光|露点|湿身|大尺度|想歪了|不可描述|少儿不宜|春光乍泄|激情四射'),
     '单看画面与配字是否会被误读，专业含义应在原处讲清'),
    ('夸大',re.compile(r'震惊全网|全网(?:第一|唯一)|保证(?:涨粉|爆火|赚钱)|(?:百分之?百|100%)有效|包治(?:百病)?|稳赚不赔|必火秘籍'),
     '核对可验证的范围和依据，删除无据承诺'),
    ('诱导',re.compile(r'(?:点赞|关注|转发|分享|收藏)(?:后|才能?|即可|就能|再)?(?:解锁|领取|送资料|告诉你|可见)|(?:评论区|留言区)?扣[1一](?:领|送|发)|评论区扣[1一]'),
     '讲完整结论，不用资料或答案交换互动'),
)

def wording_check(script,card,fail):
    """Review published words only. Paths, search candidates and production notes are internal."""
    def normalized(text):
        text=unicodedata.normalize('NFKC',text).replace('邊','边').replace('辺','边')
        return re.sub(r'[\s|·•_\-—/\\\u200b-\u200f\ufeff]+','',text)
    hits=[];fields=[]
    notes=[normalized(t) for t in re.split(r'[。\n；;]',str(card.get('risks','')))]
    def explained(word):
        for note in notes:
            if word not in note:continue
            detail=note.replace(word,'').strip('，,：:「」“” 《》')
            if kind(detail) and norm(detail) and not re.search(r'待复核|待确认|待核|待补|待定|需复核|待验',detail):
                return True
        return False
    def inspect(label,text):
        s=normalized(text)
        if not s:return
        fields.append(label)
        for category,pattern,help_text in WORDING_RULES:
            for word in dict.fromkeys(pattern.findall(s)):
                # A note must address this expression and give an actual reason.
                reviewed=category!='项目避用' and explained(word)
                action='已说明' if reviewed else '改写' if category=='项目避用' else '待复核'
                hits.append(dict(field=label,word=word,category=category,action=action))
                if not reviewed:
                    suffix='' if category=='项目避用' else '。确需保留时在本条 risks 说明该词的具体语境和依据'
                    fail('wording.'+('avoid' if category=='项目避用' else 'review'),
                         f'{label}出现“{word}” · {category} · {help_text}'+suffix)
    for obj,prefix,keys in [
        (script,'稿件','title headline groups opening frame screen screen_text overlays captions subtitles desc description tags topics comment tip post wxshort wxdesc wxtags wxpost titleWx descWx tagsWx hot'),
        (card,'检查卡','frame screen_text discussion topics hot')]:
        for key in keys.split():
            if key not in obj:continue
            value=obj[key]; label=prefix+'.'+key
            if key=='screen_text' and (not isinstance(value,list) or not all(map(kind,value))):
                fail('wording.format',label+' 按整句列出每处画面文字，没有额外文字填空列表')
                continue
            if key=='hot' and isinstance(value,dict):
                value=value.get('name') or value.get('title') or value.get('text')
            if isinstance(value,str):
                inspect(label,value)
            elif isinstance(value,list):
                if key in ('groups','headline') and all(isinstance(z,str) for z in value):
                    inspect(label,''.join(value))
                else:
                    for i,v in enumerate(value,1):
                        if isinstance(v,dict):v=v.get('text')
                        if isinstance(v,str):inspect(f'{label}[{i}]',v)
    return dict(fields=fields,hits=hits)

def public_entry(script,card,signals,fail):
    """Check what a viewer encounters without reading anything else first."""
    headline=script.get('headline',[])
    cover=''.join(map(str,headline)) if isinstance(headline,list) else str(headline or '')
    channels={'标题':script.get('title',''),'封面':cover,'首屏':card.get('frame','')}
    groups=script.get('groups') or []
    if card.get('mode')=='spoken' and isinstance(groups,list) and groups:
        channels['首句']=groups[0]
    # An input sequence is not a measurement. Don't flag dates, prices, speeds or counts.
    keyboard=re.compile(r'九键|9键|盲打|九宫格|输入法|键盘')
    if any(keyboard.search(norm(x)) for x in channels.values()):
        code=re.compile(r'(?:按下?|输入|敲出?|点按|打出|九键|9键|盲打|九宫格|键盘|输入法|^)(?:\d{3,}|[〇零一二三四五六七八九]{3,})(?![\d〇零一二三四五六七八九年月日秒次元个字万亿米度倍岁页条人])')
        for label,line in channels.items():
            line=re.sub(r'[０-９]',lambda m:str(int(m[0])),str(line))
            if code.search(norm(line)):
                fail('code.'+label,label+'用按键串开场。先让没玩过的人听懂动作和目标，再解释按键')
    for name in ('subject','contrast'):
        anchors=card.get(name)
        if isinstance(anchors,list) and anchors and not present(cover,anchors):
            fail('cold.cover.'+name,'独立封面也要交代对象和具体疑问')
    terms=[signals.get(v) for v in card.get('signals',[])]
    direct=card.get('reach')=='direct' and any(isinstance(t,dict) and '挑战' in str(t.get('term')) for t in terms)
    if direct or 'challenge' in card:
        info=card.get('challenge')
        if not isinstance(info,dict):
            fail('challenge','给出本片实际邀请、预留秒数和揭晓原话')
            return
        invite,reveal=[norm(info.get(n) or '') for n in ('invite','reveal')]
        text=norm(''.join(map(str,groups))) if isinstance(groups,list) else ''
        if not invite or not reveal or invite not in text or reveal not in text or text.find(reveal)<text.find(invite)+len(invite):
            fail('challenge.order','剧本必须先发出邀请，再揭晓答案，检查两段原话')
        secs=info.get('try_s')
        if not seconds(secs) or secs<=0:
            fail('challenge.pause','标出在哪里留时间让观众尝试')

def public_read(script, card, review, reject):
    """Require a producer's non-specialist retelling and verify the actual lines it cites."""
    record=review.get('public')
    if not isinstance(record,dict):
        reject('public','热点需从普通观众的角度复述问题、例子和原因')
        return
    if record.get('assumes_expertise') is not False:
        reject('specialist','换成不需要专业背景的切口')
    for key,reason in [('why','普通人也会好奇的具体理由'),('retell','用日常话复述结果和原因')]:
        if not kind(record.get(key)) or norm(record.get(key)) in {'大众','普罗大众','普通人','所有人','大家都关心'}:
            reject('public.'+key,'需写清'+reason)
    groups=script.get('groups')
    if not isinstance(groups,list):return
    parts=list(map(norm,groups))
    story=''.join(parts)
    quotes=[norm(record.get(name)or '') for name in ('example','explain')]
    if not all(q and q in story for q in quotes):
        reject('quotes','大众例子和白话解释须都能在真实剧本中找到')
    elif quotes[0]==quotes[1] or story.find(quotes[0])>=story.rfind(quotes[1]):
        reject('sequence','先让观众看到具体情境，再说清原因')
    terms=record.get('terms')
    if not isinstance(terms,dict):
        reject('terms','逐个列出保留生词及稿内的通俗解释，无生词时给空对象')
        return
    # Hints only. The editor must also identify all unfamiliar terms not listed here.
    visible=' '.join([str(script.get('title','')),str(card.get('frame','')),
                      *map(str,script.get('headline',[])),*map(str,groups)])
    hard=set(re.findall(r'词元|分词器|光刻机|数值孔径|高带宽内存|减速器|端侧推理|语音识别|节拍器|[A-Z]{3,}[0-9]*',visible))
    for w in sorted(hard):
        if not any(norm(w) in norm(t) and norm(t) in norm(visible) for t in terms):
            reject('term','请删去或用日常话解释 '+w)
    positions=[]
    for i,p in enumerate(parts):positions.extend([i]*len(p))
    for term,quote in terms.items():
        w=norm(term);q=norm(quote)
        if not kind(term) or not w or w not in norm(visible) or not kind(quote) or q not in story or not q.replace(w,''):
            reject('gloss','需提供实际出现的术语和解释原句 '+str(term))
            continue
        if w in story:
            first=positions[story.index(w)]
            if not any(abs(positions[m.start()]-first)<=1 and abs(positions[m.end()-1]-first)<=1
                       for m in re.finditer(re.escape(q),story)):
                reject('late','首次用到生词就要就近解释 '+term)
        if w in norm(record.get('retell')or ''):
            reject('retell','去掉行话后再复述 '+term)

def check(base,plan=ACTIVE,pilot=False):
    cfg=read(base,plan)
    scripts=read(base,cfg['script'])
    signals=read(base,cfg['evidence']) if cfg.get('evidence') else {}
    checks=cfg['checks']
    if not isinstance(scripts,list) or not isinstance(checks,list) or not isinstance(signals,dict):
        raise ValueError('脚本和检查卡需为列表，证据需为带编号的对象')
    ids=list(range(1,len(checks)+1))
    lines=[];notes=[];series=[];sources={}
    def issue(name,msg):series.append({'id':name,'reason':msg})
    def material(local):
        p=path(base,local)
        sources[local]=sha(p)
        return p
    if cfg.get('version')!=1:issue('format','方案版本应为 1')
    if (type(cfg.get('expected'))!=int or cfg['expected']!=len(checks) or not checks or
        any([x.get('k')for x in records]!=ids for records in (scripts,checks))):
        issue('coverage','计划数量、脚本与逐片卡必须一一对应，从 1 开始，不得漏片或重复')
    if not isinstance(cfg.get('require_trend'),bool):issue('policy','需指明是否按热点选题')
    if not kind(cfg.get('audience')) or not kind(cfg.get('portfolio')):issue('batch','补上全组受众和各集为何值得各自成片')
    blocked=cfg.get('forbidden',[])
    if not isinstance(blocked,list) or any(not kind(x) for x in blocked):raise ValueError('禁用品牌和广告语必须逐项记录')
    common={};fingerprints=set()
    for script,card in zip(scripts,checks):
        k=script['k']; errors=[]
        def fail(name,msg):errors.append({'id':name,'reason':msg})
        wording=wording_check(script,card,fail)
        mode=card.get('mode')
        if mode not in ('spoken','visual','story'):fail('mode','选择口播、视觉或故事')
        spoken=mode=='spoken'
        # Voice and cover selections never opt a clip in. Legacy cards default to off too.
        host=card.get('digital_human',False)
        if type(host) is not bool:
            fail('digital_human','数字人开关须为布尔值，未指定时关闭')
        if host is True and not kind(card.get('digital_human_request')):
            fail('digital_human.request','缺用户明确要求本片数字人出镜的依据。只有口播、配音或封面需求时保持关闭')
        for field,label in [('audience','具体观众'),('need','生活场景和切身理由'),('issue','要解决的事'),('frame','首屏所见'),
            ('action','第一秒动作'),('at2','两秒停留理由'),('clue','五秒内可验证的第一条线索'),('explain','因果和演示'),
            ('finish','最后两镜如何收住'),('discussion','观众能说出自身经历的问题'),('boundary','事实边界或创作范围'),
            ('skin','造型与配色'),('quality','画面、声音和难点试验'),('risks','广告、术语和误解排查')]:
            if not kind(card.get(field)):fail('missing.'+field,'缺'+label)
        if not isinstance(card.get('topics'),list)or not card['topics'] or not all(map(kind,card['topics'])):
            fail('tags','缺与本片直接相关的发布话题')
        groups=script.get('groups')
        if not isinstance(groups,list) or len(groups)<2 or not all(map(kind,groups)):
            fail('arc','缺可检查的完整剧本，请按故事节拍分段')
            groups=['','']
        title=script.get('title','')
        if not kind(title):fail('title','缺标题')
        if 'prefix' in card:
            prefix=card['prefix']
            if not kind(prefix) or not norm(prefix) or not norm(title).startswith(norm(prefix)):
                fail('prefix','标题须在开头说清指定的主体 '+str(prefix))
            if not present(''.join(script.get('headline',[])),[prefix]):
                fail('cover','独立封面也要出现指定的主体 '+str(prefix))
        opening=clean(groups[0]);body=''.join(map(clean,groups))
        end=clean(groups[-1]);screen=card.get('frame','')
        if cfg.get('require_trend') or card.get('signals'):
            public_entry(script,card,signals,fail)
        if kind(card.get('prefix')):
            for label,t in [('首屏',screen)]+([('首句',opening)] if spoken else []):
                if not norm(t).startswith(norm(card['prefix'])):
                    fail('prefix.'+label,label+'开头也要有指定主体 '+card['prefix'])
        if not card.get('payoff') or norm(card['payoff'])=='' or norm(card['payoff'])not in norm(''.join(groups[1:])):
            fail('answer','承诺兑现的原话或动作不在实际脚本后文里')
        if not seconds(card.get('clue_s')) or not 0<=card['clue_s']<=5:fail('clue','首次具体线索没有落在前五秒')
        if not (kind(card.get('action')) and norm(card['action'])!=norm(screen)):
            fail('motion','将首帧动作和首屏正文分别写清楚')
        # A shared anchor may be a name or one of several naturally equivalent phrasings.
        cold={'标题':title,'首屏':screen}
        if spoken:cold['只听首句']=opening
        for field,label in [('subject','对象'),('contrast','具体矛盾或疑问')]:
            anchors=card.get(field)
            if not isinstance(anchors,list) or not anchors or not all(kind(a)and norm(a) for a in anchors):
                fail('anchors.'+field,'缺少'+label+'的措辞或同义说法')
                continue
            for channel,copy in cold.items():
                if not present(copy,anchors):fail('cold.'+field,channel+'没交代'+label)
            if not present(body,anchors):fail('match.'+field,'剧本缺少'+label)
        if spoken and re.match(r'^(大家好|哈[啰喽]|欢迎|我是青禾|今天我们来)',opening):
            fail('lead','自我介绍占了第一口气')
        if re.search(r'(下期揭晓|关注我.{0,3}告诉你|下集告诉你|下期再解释)',end):fail('withheld','片尾把答案留给了下一集')
        for n,z in [('title',title),('opening',opening),('issue',card.get('issue')),('frame',screen)]:
            val=(n,norm(z))
            if val in common:fail('duplicate.'+n,'与第 '+str(common[val])+' 条重复')
            common[val]=k
        if norm(body) in fingerprints:fail('repeat','全稿与前一条重复')
        fingerprints.add(norm(body))
        for name in blocked:
            if any(norm(name) in norm(v) for v in [title,opening,body,screen,card.get('action'),card.get('clue'),card.get('finish'),
                    script.get('headline'),card.get('topics'),script.get('desc'),script.get('comment')]):
                fail('ad','观众可见材料含限制品牌、机型或广告语 '+name)
        proof=card.get('sources',[])
        if not isinstance(proof,list) or (spoken and not proof) or not all(url(x) or (isinstance(x,str) and x.startswith('local:')) for x in proof):
            fail('facts','缺具体事实出处或可复现的本地实验')
        elif proof:
            for ref in proof:
                if ref.startswith('local:'):
                    try:material(ref[6:])
                    except (OSError,ValueError)as e:fail('source',str(e))
        found=False
        for ref in card.get('signals',[]):
            sig=signals.get(ref)
            if not isinstance(sig,dict):fail('observation','找不到榜单证据 '+str(ref));continue
            if sig.get('kind') not in ('ranking','topic'):
                fail('not-trend','发稿、产品公告或大类新闻不能当作该问题的热度')
                continue
            if not all(kind(sig.get(m))for m in ('platform','term','value','scope','at','proof')) or not url(sig.get('url')):
                fail('signal','缺平台、原词、观测值、榜单口径、时间、链接或快照')
                continue
            try:
                stamp=dt.datetime.fromisoformat(sig['at'])
                if not stamp.utcoffset() and stamp.tzinfo is None:raise ValueError('缺时区')
                if stamp>dt.datetime.now(dt.timezone.utc)+dt.timedelta(minutes=5):raise ValueError('观测时间在未来')
                if cfg.get('valid_hours') is not None:
                    h=cfg['valid_hours']
                    if not seconds(h) or h<=0 or (dt.datetime.now(dt.timezone.utc)-stamp).total_seconds()>h*3600:
                        raise ValueError('超出本批观察窗口，需重查')
                p=material(sig['proof'])
                text=p.read_text(encoding='utf-8')
                if p.suffix=='.json':text=json.dumps(json.loads(text),ensure_ascii=False,separators=(',',':'))
                if sig['term']not in text or sig['value']not in text:raise ValueError('结论与快照不符')
                if 'row'in sig:
                    for key in sig['row']:
                        if key=='':raise ValueError('空路径')
                    row=json.loads(text)
                    for field in sig['row']:row=row[field]
                    if not all(str(x)in [str(y)for y in row]for x in (sig['term'],sig['value'])):raise ValueError('榜单词条与数值不在指定行')
            except (OSError,ValueError,KeyError,IndexError,TypeError)as e:
                fail('snapshot','核对榜单原始记录 '+str(e));continue
            if not kind(card.get('connection')):fail('bridge','说明该热点如何引出本片问题');continue
            if card.get('reach') not in ('related','direct') or sig['kind']=='topic'and card.get('reach')=='direct':
                fail('scope','分类或品牌话题只能标为关联选题，不能写成问题本身上榜')
                continue
            found=True
        if cfg.get('require_trend') and not found:fail('heat','本批要求热点，当前没有可接受的榜单记录')
        lines.append({'k':k,'title':title,'opening':opening,'screen':screen,'clue':card.get('clue'),'last':end,
                      'digital_human':host is True and kind(card.get('digital_human_request')),'wording':wording,'issues':errors})
    payload=signature([cfg,scripts,signals,sources])
    # A producer records actual judgement. We never manufacture it from a score.
    for is_pilot in ([False,True] if pilot else [False]):
        file='pilot' if is_pilot else 'review'
        try:review=read(base,cfg[file])
        except (KeyError,OSError,ValueError)as e:
            issue(file,'缺'+('声画试读' if is_pilot else '逐片编辑复核')+' '+str(e))
            continue
        if review.get('for_sha256')!=payload:issue('stale.'+file,'脚本、选题或证据已变，原复核失效')
        if not kind(review.get('by'))or not kind(review.get('batch_note')):issue(file+'.overall','缺全组横向复核、意见来源或复核人')
        rows=review.get('rows',[])
        if [x.get('k')for x in rows]!=ids:issue(file+'.all','未逐条核对或编号不符')
        for script,card,r,line in zip(scripts,checks,rows,lines):
            def reject(n,msg):line['issues'].append({'id':file+'.'+n,'reason':msg})
            if r.get('result')!='pass':reject('verdict',r.get('reason')or'需修改再查')
            required=['seen','heard'] if is_pilot else ['stranger','value','cause','bias','closing']
            if is_pilot and card.get('mode')!='spoken':required.remove('heard')
            for name in required:
                if not kind(r.get(name)):reject(name,'缺具体的复核观察 '+name)
            if not is_pilot:
                if cfg.get('require_trend') or card.get('signals'):
                    public_read(script,card,r,reject)
                    line['public']=r.get('public')
                continue
            for key in (['first','fifth','audio'] if card.get('mode')=='spoken' else ['first','fifth']):
                try:
                    item=r[key];p=path(base,item['file'])
                    if sha(p)!=item['sha256']:raise ValueError('文件摘要变化')
                    with p.open('rb')as f:prefix=f.read(12)
                    if key=='audio':
                        if prefix[:4]!=b'RIFF' or prefix[8:12]!=b'WAVE':raise ValueError('试读须为 WAV')
                        with wave.open(str(p),'rb') as wv:
                            required_s=r.get('duration',5)
                            if not seconds(required_s) or required_s<=0 or not wv.getframerate():raise ValueError('试读时长或采样率无效')
                            size=math.ceil(wv.getframerate()*min(5,required_s))
                            if wv.getnframes()<size or len(wv.readframes(size))<size*wv.getsampwidth()*wv.getnchannels():
                                raise ValueError('试读不满开场长度')
                    elif not (prefix.startswith(b'\xff\xd8\xff') or prefix.startswith(b'\x89PNG\r\n\x1a\n')):
                        raise ValueError('样张应为 JPEG 或 PNG')
                except (OSError,KeyError,TypeError,ValueError,EOFError,wave.Error) as e:reject(key,'样片材料无法复核 '+str(e))
            if not seconds(r.get('first_clue_s')) or not 0<=r['first_clue_s']<=5:
                reject('time','试读在五秒内没有送出第一条线索')
            if r.get('first',{}).get('sha256')==r.get('fifth',{}).get('sha256'):
                reject('still','首屏和五秒没变化，核实是否用了静态封面')
    ok=not series and not any(r['issues']for r in lines)
    # Research is a separate editorial check. Keep earlier plans and their signatures valid.
    reference_note='按视觉体验分别搜片、逐帧拆解并写入 docs/视觉研究.json。复用或未验项在交接中说明。'
    try:
        research=read(base,'docs/视觉研究.json')
        names=research.get('types',[])
        rows=research.get('rows',[])
        if names and isinstance(names,list) and all(isinstance(t,str) and t.strip() for t in names) and isinstance(rows,list):
            covered={r['type'] for r in rows if isinstance(r,dict) and isinstance(r.get('type'),str) and r.get('observed') and r.get('shot')}
            missing=[t for t in names if t not in covered]
            reference_note=f'已列 {len(names)} 类，{len(rows)} 条记录。'+('缺镜头观察或对应镜号：'+'、'.join(missing) if missing else '请核对互动、评分和连续帧证据，试片后回填经验。')
    except (OSError,ValueError,AttributeError,TypeError):
        pass
    return {'pass':ok,'stage':'pilot'if pilot else'plan','for_sha256':payload,'batch':series,'clips':lines,'visual_reference':reference_note,
            'files':sources,'scope':'本地材料与制作者复核。观众反应、平台推荐和发布授权单独确认。'}

def summary(r):
    n=sum(not x['issues']for x in r['clips'])
    report=[('可进入下一步'if r['pass']else'退回修改')+'  ·  '+str(n)+'/'+str(len(r['clips']))+' 条无逐片退回项',
            '方案指纹 '+r['for_sha256']]
    if r.get('visual_reference'):report.append('视觉参考 · $visual-reference-study · '+r['visual_reference'])
    report+=['全组  '+x['id']+'  '+x['reason']for x in r['batch']]
    for row in r['clips']:
        report.append(str(row['k'])+'  '+row['title']+'  '+('数字人已启用' if row.get('digital_human') else '数字人关闭')+'  '+('退回' if row['issues']else'逐项已核'))
        if 'wording' in row:
            info=row['wording']
            report.append(f"  文案用词  已查 {len(info['fields'])} 处文本，命中 {len(info['hits'])} 处。成片画面和平台预览另按检查表核对")
            report.extend('  '+h['field']+' “'+h['word']+'” 已说明语境' for h in info['hits'] if h['action']=='已说明')
        report.extend('  '+x['id']+'  '+str(x['reason'])for x in row['issues'])
    report.append(r['scope'])
    return '\n'.join(report)

def gate(base,pilot=False,expected=None,*,digital_human_for=(),plan=ACTIVE):
    """Presenter generators supply their clip IDs. An empty set covers ordinary production."""
    value=check(base,plan=plan,pilot=pilot)
    if not value['pass']:raise ValueError(summary(value))
    if expected and value['for_sha256']!=expected:raise ValueError('本次运行引用的方案已变，请另起版本')
    allowed={row['k']for row in value['clips']if row['digital_human']}
    for k in digital_human_for:
        if type(k) is not int or k not in allowed:
            raise ValueError(f'第 {k} 条未启用数字人，跳过出镜与口型生成')
    return value['for_sha256']

def args(group):
    a=group.add_parser('preflight',help='制作前检查整组方案，逐片退回或放行，默认只读')
    a.add_argument('batch')
    a.add_argument('--plan',default=ACTIVE,help='相对批次路径，默认 docs/film/preflight.json')
    a.add_argument('--init',type=int,metavar='N',help='创建 N 条空白检查卡，保留已有文件')
    a.add_argument('--pilot',action='store_true',help='包含实际开场试读和静音画面复核')
    a.add_argument('--save',metavar='ID',help='存入 artifacts/preflight 下的全新编号')
    a.add_argument('--json',action='store_true',help='打印机器可读结果')
    a.add_argument('--blind',action='store_true',help='只读首句、首屏及线索，先不看标题与封面')

def topic_gate(b):
    """Run the correct cardinality gate for a hot batch or a requested small run."""
    pool_path = b / 'docs/热点选题池.json'
    if not pool_path.is_file():
        return
    try:
        pool = json.loads(pool_path.read_text(encoding='utf8'))
    except (OSError, ValueError) as exc:
        raise ValueError('热点选题池无法读取：' + str(exc)) from exc
    if pool.get('mode') == 'small-batch':
        candidates = pool.get('candidates')
        expected = pool.get('production_count')
        ids = [row.get('id') for row in candidates] if isinstance(candidates, list) else []
        if not isinstance(candidates, list) or not candidates:
            raise ValueError('小批次缺热点候选')
        if expected != len(ids) or len(set(ids)) != len(ids) or any(not isinstance(x, str) or not x for x in ids):
            raise ValueError('小批次 production_count 必须等于候选数，且 id 不得重复或为空')
        missing = [x for x in ids if not (b / 'docs/videos' / x).is_dir()]
        if missing:
            raise ValueError('小批次缺独立任务目录：' + '、'.join(missing))
        return
    try:
        import hot_batch
        if hot_batch.check(b.name) != 0:
            raise ValueError('热点批量门禁未通过，请先修复候选数、独立任务或榜单证据')
    except ImportError as exc:
        raise ValueError('热点批量门禁脚本不可用，禁止继续制作') from exc

def run(a,b,inside,token,new_folder):
    # Hot-topic batches must pass the cardinality gate before editorial checks.
    # This prevents a future session from silently collapsing 5–10 candidates
    # into one selected clip while still using the ordinary film preflight.
    if (b/'docs/热点选题池.json').is_file():
        topic_gate(b)
    if a.init is not None:
        if not 0<a.init<=500 or a.pilot or a.save or a.plan!=ACTIVE or a.blind:raise ValueError('用 --init 片数 单独建空白卡，片数 1 至 500')
        dest=inside(b,ACTIVE)
        dest.parent.mkdir(parents=True,exist_ok=True)
        with dest.open('x',encoding='utf-8')as f:json.dump(template(a.init),f,ensure_ascii=False,indent=2)
        print(dest.relative_to(b))
        return
    try:r=check(b,a.plan,a.pilot)
    except (AttributeError,IndexError,TypeError,KeyError,ValueError,OverflowError,OSError) as e:
        raise ValueError('方案资料异常，制作前检查未通过。'+str(e))from e
    if a.blind:
        for row in r['clips']:print(row['k'],row['opening'],' / ',row['screen'],' / ',row['clue'])
    else:print(json.dumps(r,ensure_ascii=False,indent=2)if a.json else summary(r))
    if a.save:
        def write(target):
            (target/'review.json').write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
            (target/'结果.txt').write_text(summary(r)+'\n',encoding='utf-8')
            # These are suggestions only. They must never change the approved words or enable an avatar.
            if (Path(__file__).parent/'film_assets.py').is_file():
                import film_library as library
                if library.resources():
                    cfg=read(b,a.plan)
                    try:
                        library.asset_suggestions(target,inside(b,'artifacts/preflight/'+a.save),cfg)
                    except (OSError,ValueError) as exc:
                        (target/'资源选用.md').write_text('素材匹配尚未完成。'+str(exc)+'\n',encoding='utf-8')
        new_folder(b,inside(b,'artifacts/preflight/'+token(a.save)),write)
    if not r['pass']:raise SystemExit(2)
