"""Build the effect-first view of the film library, using the same case and evidence records.
No executable is loaded from a source pack. Browsing, suggestions and selection are offline.
"""
import json
from pathlib import Path
import re
from urllib.parse import urlparse, quote
from collections import Counter

GROUPS = ('动效','视觉风格','视频模板','PPT 模板','Skill 与工具','字体','图片素材','音乐','音效','配音','视频素材','制作经验')
MARKER = '<!-- BeeFlow generated resource showcase -->'
ENTRY = 'showcase.html'


def enabled(lib):
    return (lib.LIB / 'resources').is_dir()


def relative(batch, name):
    return str(Path('batches') / batch / name)


def visible(case):
    return case.get('status') != '待验证'


def from_cases(records):
    for c in records:
        if not visible(c):
            continue
        work = c['batch']
        ref = 'case-' + c['id']
        root = dict(case=c['id'], edition=c['edition'], date=c.get('date',''), state=c['status'],
                    ready=False, license='案例供学习。按原项目核对授权，形象、音乐与原片不能自动沿用。')
        movie = c.get('movie',c.get('sample',''))
        movie = relative(work,movie) if Path(movie).suffix.lower() in {'.mp4','.mov','.m4v','.webm'} else ''
        if movie:
            root['video'] = movie
        if c.get('library_ids') and not c.get('origin'):
            root['tools'] = c['library_ids']
        styles = list(dict.fromkeys(name for row in c['cards'] for name in row['styles'] if name != '通用'))
        common = c.get('origin',{}).get('project','BeeFlow')
        # The movie remains a reference. Original, production-approved footage has its own explicit row.
        yield dict(root, id=ref, group='视觉风格', title=c['title'], poster=relative(work,c['poster']),
                   tags=[*styles,common,c['id']], style=' / '.join(styles) or '剪辑与复核',
                   desc=c['intro'], use=c['basis'], study=True)
        for card in c['cards']:
            tags = list(dict.fromkeys([card['stage'],*card['styles'],*card['tags'],*card.get('cues',[]),c['title']]))
            yield dict(root, id=card['id'], group='制作经验', title=card['title'],
                       poster=relative(work,card['image']), style=' / '.join(card['styles']),
                       tags=tags, desc=card['seen'], use=card['use'], test=card['test'], scope=card['limit'],
                       ready=True, study=True, tools=[ref,*root.get('tools',[])])


def validate(lib, row, verify=False):
    lib.fields(row,'id title group state use desc license', '橱窗')
    label = row['id']
    check = lib.check
    check(re.fullmatch(r'[a-z0-9][a-z0-9-]{0,90}',label), '无效素材编号 '+label)
    check(row['group'] in GROUPS and type(row.get('ready')) is bool, '缺素材分类或复用状态 '+label)
    for key in ('tags','also','tools'):
        arr=row.get(key,[])
        check(isinstance(arr,list) and all(isinstance(v,str) and v.strip() for v in arr), '检查标签和关联 '+label)
    check(all(key in GROUPS for key in row.get('also',[])), '未知的橱窗分类 '+label)
    kinds = {'image':lib.THUMB, 'poster':lib.THUMB, 'video':lib.VIDEO,
             'gif':{'.gif'},'audio':{'.wav','.mp3','.ogg','.m4a','.flac'},'font':{'.woff2','.ttf','.otf'}}
    for key,ext in kinds.items():
        name = row.get(key)
        if not name:continue
        q=lib.local(lib.SPACE,name)
        check(q.suffix.lower() in ext,'资源类型不匹配 '+name)
        if verify:
            check(q.is_file() and q.stat().st_size>0,'缺本地素材 '+name)
            expected=row.get('digests',{}).get(key)
            if expected:check(lib.digest(q)==expected,'素材变更，请评估新版本 '+label)
    check(any(row.get(k) for k in ('poster','font','audio')), '请为素材提供预览 '+label)
    for key in ('links','external'):
        obj=row.get(key,{})
        check(isinstance(obj,dict) and all(isinstance(k,str) and k.strip() for k in obj),'链接无效 '+label)
    for v in [row.get('source'),*row.get('external',{}).values()]:
        if not v: continue
        u=urlparse(v)
        check(u.scheme=='https' and u.hostname and not (u.username or u.password or u.query or u.params)
              and not re.search(r'[\s\\\x00-\x1f]',v),'只允许公开 https 资料链接 '+label)
    files=row.get('links',{})
    if row.get('blocked'):
        check(not row['ready'] and not row.get('work') and not row.get('hash')
              and not any(Path(path).suffix.lower()=='.motion' for path in files.values()),
              '已排除的模板不允许挂载原包或制作入口 '+label)
    if row.get('work'):
        q=lib.local(lib.SPACE,row['work'])
        if verify:check(q.is_dir(),'找不到本机试装路径 '+label)
    pinned=row.get('link_digests',{})
    check(isinstance(pinned,dict) and set(pinned)<=set(files),'附件校验缺少对应文件 '+label)
    for key,name in files.items():
        q=lib.local(lib.SPACE,name)
        if q.suffix.lower()=='.pptx':
            check(row['group']=='PPT 模板' and key in pinned and not row.get('blocked'),'PPTX 需要模板分类与校验值 '+label)
        else:
            check(q.suffix.lower() in {'.mp4','.jpg','.png','.webp','.pdf','.md','.txt','.json','.motion','.csv','.py','.js','.ts','.tsx','.html'},'附件类型不支持 '+name)
        if key in pinned:
            check(isinstance(pinned[key],str) and re.fullmatch('[0-9a-f]{64}',pinned[key]),'附件校验格式错误 '+key)
        if verify:
            check(q.is_file() and q.stat().st_size>0,'材料已移走 '+name)
            if key in pinned:check(lib.digest(q)==pinned[key],'附件版本已变更 '+name)
    if row.get('hash'):
        check('官网原包' in files and re.fullmatch('[a-f0-9]{64}',row['hash']),'模板原包记录不全 '+label)
        if verify:
            p=lib.local(lib.SPACE,files['官网原包'])
            check(p.stat().st_size==row.get('bytes') and lib.digest(p)==row['hash'],'模板版本与摘要不符 '+label)
    if row.get('peaks'):
        check(len(row['peaks'])==68 and all(isinstance(v,int) and 0<=v<=100 for v in row['peaks']),'波形错误 '+label)


def curated(lib):
    for f in sorted((lib.LIB/'resources').glob('*.json')):
        file=lib.local(lib.LIB, 'resources/'+f.name)
        collection=lib.read(file)
        lib.check(isinstance(collection,list),'资源入口须为列表 '+f.name)
        for record in collection:
            if set(record)=={'catalog'}:
                name=record['catalog']
                lib.check(name.endswith('.json') and name.startswith(('batches/','assets/')), '资源目录必须指向本地 JSON')
                yield from lib.read(lib.local(lib.SPACE,name))
            else:
                yield record


def catalog(lib, records, verify=False):
    rows=[*curated(lib),*from_cases(records)]
    ids=set()
    for row in rows:
        validate(lib,row,verify)
        label=row['id']
        lib.check(label not in ids,'资源编号重复 '+label)
        ids.add(label)
    for row in rows:
        for link in row.get('tools',[]):
            lib.check(link in ids and link!=row['id'],'不存在的经验关联 '+row['id']+' → '+str(link))
    return rows


def page(lib,records):
    rows=catalog(lib,records,True)
    data=json.dumps({'items':rows,'groups':list(GROUPS)},ensure_ascii=False,separators=(',',':'),allow_nan=False)
    src=lib.local(lib.LIB,'showcase.html.in').read_text(encoding='utf-8')
    lib.check(MARKER in src and src.count('__SHOWCASE__')==1,'橱窗模板需要唯一的数据位置')
    return src.replace('__SHOWCASE__', data.replace('<',r'\u003c'))


def matches(lib, rows, words=(), category=None, ready=False):
    if category and category not in GROUPS:raise ValueError('未知分类，可选 '+ ' / '.join(GROUPS))
    keys=[lib.norm(t) for t in words if lib.norm(t)]
    def fields(r):
        return [r['id'],r['title'],r['group'],r['state'],*r['tags'],r['desc'],r['use'],r.get('style',''),
                r['license'],r.get('version',''),*r.get('also',[]),*r.get('tools',[])]
    def hit(r):
        if ready and not r['ready']:return False
        if category and category not in [r['group'],*r.get('also',[])]:return False
        s=lib.norm(' '.join(fields(r)))
        return all(k in s for k in keys)
    return [r for r in rows if hit(r)]


ENGINES = ('tool-hyperframes', 'local-remotion-player', 'tool-blender-cycles')


def production_hints(lib, brief, items):
    """Suggest trial routes from visual directions only. Never alter or run a plan."""
    def assigned(part):
        return any(i in ENGINES or items[i]['group'] == '视频模板'
                   for i in part.get('library_ids', []) if i in items and items[i]['ready'])
    if assigned(brief):
        return []
    fields = ('style','skin','layout','motion','medium','quality','visual','action','format')
    sections = [brief] + [p for key in ('checks','shots') for p in brief.get(key, [])
                          if isinstance(p,dict) and not assigned(p)]
    hints = {}
    for part in sections:
        text = lib.norm(' '.join(str(part.get(k,'')) for k in fields))
        if not text:
            continue
        def has(*terms):
            return any(t in text for t in terms)
        if has('blender','三维','3d','纸艺','立体纸','真实折轴','空间特效','产品结构','折痕') and not has('threejs','webgl'):
            hints[ENGINES[2]] = '三维小样，先看接触、光影和遮挡'
        if has('remotion','react组件','复杂数据动画','复杂数据联动','交互预览','交互式预览','批量定制'):
            hints[ENGINES[1]] = '评估组件复用和许可后再选用'
        if has('hyperframes','二维','2d','信息图','图文口播','科技动效','网页动画','产品演示','动画图表','刻度尺','作品墙','计分器','数据图表'):
            hints[ENGINES[0]] = '二维首选，先核对试片与实际导出路径'
    return [(items[i],hints[i]) for i in ENGINES if i in hints and i in items
            and items[i]['ready'] and not items[i].get('blocked')]


def recommend(lib, records, brief):
    """Emit only production tips in automatic matches. Manual references may stay unavailable."""
    rows=catalog(lib,records)
    items={r['id']:r for r in rows}
    ids=[]
    def selected(row):
        values=row.get('library_ids',[])
        lib.check(isinstance(values,list) and all(isinstance(x,str) for x in values),'library_ids 需要编号列表')
        ids.extend(x for x in values if x not in ids)
    selected(brief)
    for key in ('checks','shots'):
        for shot in brief.get(key,[]):
            if isinstance(shot,dict):selected(shot)
    # Ignore keys, file names, links and exclusions, including those on individual shots.
    # Otherwise "scripts.json" matches "PTS" and an old reference can choose a new tool.
    def prose(value):
        if isinstance(value,dict):
            for key,part in value.items():
                if key not in ('script','sources','evidence','review','pilot','library_ids','forbidden'):
                    yield from prose(part)
        elif isinstance(value,list):
            for part in value:
                yield from prose(part)
        elif isinstance(value,str) and not value.startswith(('https://','http://')):
            yield lib.norm(value)
    need=' '.join(prose(brief))
    output=['# 素材与方法推荐','','[本地素材橱窗](showcase.html)','','项目自动匹配仅作试拍参考，按原用途核对授权。指定配音不会启用数字人。','']
    hits=set()
    def save(row,way):
        if row['id'] in hits:return
        hits.add(row['id'])
        output.extend(['- '+way+'　['+row['title'].replace(']','')+'](showcase.html#'+row['id']+')　'+row['id']+'　'+row['state'],
                       '  '+row['use']+' '+row['license'],''])
    if ids:output.extend(['## 本次指定',''])
    for label in ids:
        if label not in items:
            raise ValueError('素材编号未找到 '+label)
        if items[label].get('blocked'):
            output.extend(['- '+label+' 已排除，不可选用。',''])
            continue
        save(items[label],'指定' if items[label]['ready'] else '仅参考，暂不直接选用')
    routes = production_hints(lib, brief, items)
    if routes:
        output.extend(['## 制作选型建议','','已有合格工程优先沿用。不同镜头可分层制作，用 FFmpeg 合成后解码和回放。',''])
        for row, reason in routes:
            save(row, reason)
    scores=[]
    for row in rows:
        if not row['ready'] or row['id'] in hits:continue
        # Keep archived packs available by explicit ID only. Engine selection has its own cues.
        if row['id'] in ENGINES or row['id'].startswith('mg-') or row['id']=='tool-motiongit':continue
        if row['group']=='视频模板':
            requires=set(ENGINES).intersection(row.get('tools',[]))
            if requires and not any(r['id'] in requires for r,_ in routes):continue
        if row['group']=='配音' and not any(x in need for x in ['青禾','女声','女主播']):continue
        terms={lib.norm(x) for x in [row['title'],*row['tags']]}
        found=sorted([x for x in terms if len(x)>=2 and x in need and x not in {'制作','复用','动作','造型','声音','配音','试拍','交付','视频','转场','文字','标题','镜头','剪辑','通用','本机','示意','方法','叙事','青禾电台','动效','参考','蜂羽映境','画面','中文','原创','项目','讲解','skill','编号'}])
        if not found:continue
        score=sum(min(9,len(x))for x in found)
        if row['group'] in ('动效','视频模板'):score+=2
        if row['id']=='voice-qinghe-a':score+=5
        scores.append((-score,row['id'],row,found))
    output.extend(['## 可先试用',''])
    count=Counter()
    for _,label,row,found in sorted(scores):
        cat=row['group']
        if count[cat]>=2:continue
        save(row,' / '.join(found[:3]))
        count.update([cat])
        if sum(count.values())>=8:break
    if not count:output.append('暂无其他匹配项。' if hits else '本次没有明确的可用匹配，可补一项小样后归档。')
    return '\n'.join(output)+'\n'


def attach(lib,records,folder,dest,brief):
    import os
    if not enabled(lib):return
    text=recommend(lib,records,brief)
    link=quote(os.path.relpath(lib.LIB/ENTRY,dest))
    with (folder/'资源选用.md').open('x',encoding='utf-8')as f:f.write(text.replace('(showcase.html','('+link))


def cli(lib,records,a):
    rows=matches(lib,catalog(lib,records),a.words,a.category,a.usable)
    if a.json:
        print(json.dumps(rows,ensure_ascii=False,indent=2));return
    print('%d 项 · %s'%(len(rows),lib.LIB/ENTRY))
    for row in rows:
        print('  '.join([row['id'],row['title'],row['group'],row['state']]))
        if a.words:
            print('  '+row['use']+' '+row['license'])
            print('  '+str(lib.LIB/ENTRY)+'#'+row['id'])
