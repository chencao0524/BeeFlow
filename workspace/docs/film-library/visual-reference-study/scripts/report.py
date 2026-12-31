"""Build a local, read-only visual study page. No network requests or external embeds."""
import argparse
from html import escape
import json
from pathlib import Path
from urllib.parse import quote
from check import check

CSS = """
:root{color-scheme:light;--ink:#321b14;--paper:#fbf6ea;--accent:#9e2b1c}
*{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font:16px/1.75 system-ui,sans-serif}
main{width:min(1050px,91vw);margin:auto;padding:3.5rem 0}header{padding:0 0 2rem;border-bottom:3px solid var(--accent)}
h1,h2{font-family:'Songti SC','STSong',serif;line-height:1.3}h1{font-size:clamp(36px,6vw,64px);margin:.55em 0 .3em}
h2{margin:.3em 0;font-size:clamp(23px,3vw,31px)}a{color:var(--accent);text-underline-offset:.24em}
header p{max-width:52em;margin:.6em 0}small{color:#745242;font-size:14px}
nav{display:flex;gap:.4rem;align-items:center;flex-wrap:wrap;padding:1rem 0}
button{font:inherit;border:1px solid #cfa78e;padding:.2rem .87rem;background:transparent;border-radius:9rem;cursor:pointer;color:var(--ink)}
button[aria-pressed=true]{background:var(--accent);color:#fff;border-color:var(--accent)}
article{border-top:1px solid #cfb797;padding:2rem 0}article p{margin:.65rem 0}strong{color:var(--accent)}
.meta,.score{display:flex;flex-wrap:wrap;gap:0 1em;font-variant-numeric:tabular-nums}.mark{font-weight:700;color:var(--accent)}
.score{background:#f4ebd6;padding:.55rem 1rem;margin:1rem 0}.result{padding:1rem 1.6rem;border-left:3px solid #bb4b34;background:#fffaf1}
img{display:block;max-width:100%;height:auto;margin:.9rem 0 0;border-radius:6px}details{margin:.6rem 0;color:#6d4939}
summary{cursor:pointer}code{font-size:13px;overflow-wrap:anywhere} .up{float:right}@media print{nav,.up{display:none}article{break-inside:avoid}}
"""
SCRIPT = """
const buttons=document.querySelectorAll('button')
for(const b of buttons) b.addEventListener('click',()=>{
  for(const item of buttons)item.setAttribute('aria-pressed',String(b===item))
  for(const a of document.querySelectorAll('article'))a.hidden=Boolean(b.value)&&b.value!==a.dataset.group
  document.querySelector('output').textContent=document.querySelectorAll('article:not([hidden])').length+' 条'
})
"""

def esc(text):
    return escape(str(text), quote=True)


def local(path, name, types=None):
    if not isinstance(name, str) or not name or '\\' in name:
        return ''
    file = Path(name)
    if file.is_absolute() or '..' in file.parts:
        return ''
    base = path.resolve().parent.parent
    child = (base/file).resolve()
    if base not in child.parents or not child.is_file() or (types and child.suffix.lower() not in types):
        return ''
    return '../' + quote(file.as_posix(), safe='/')

def html_page(path):
    data = json.loads(path.read_text(encoding='utf-8'))
    caption = esc(data.get('title', '从参考到原创分镜'))
    rows = data['rows']
    windows = [w for r in rows for w in r.get('windows', [r['pts']])]
    output = ['<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">',
              f'<title>{caption} · 视觉研究</title><style>{CSS}</style><main id="top"><header>',
              f'<small>{esc(data["platform"])}　/　{esc(data["time"])}</small><h1>{caption}</h1>',
              f'<strong>{len(data["types"])} 类体验　{len(rows)} 条作品记录　{len(windows)} 个窗口　{sum(map(len, windows))} 格</strong>',
              f'<p>{esc(data["scope"])}</p><p>互动数据沿用页面显示精度。取舍和试验结论由制作端填写。图示只展示本地试验，网页观察只覆盖标出的展示窗口。</p>',
              f'<a href="{quote(path.name)}">逐格时间记录</a>']
    for label, name in data.get('related',{}).items():
        ref = local(path, name,{'.md','.csv','.json','.html','.txt'})
        if ref:
            output.append(f'　<a href="{ref}">{esc(label)}</a>')
    output.append('</header><nav><button type="button" value="" aria-pressed="true">全部</button>')
    for name in data['types']:
        output.append(f'<button type="button" value="{esc(name)}" aria-pressed="false">{esc(name)}</button>')
    output.append(f'<output aria-live="polite">{len(rows)} 条</output></nav>')
    for i,r in enumerate(rows,1):
        parts = r.get('windows',[r['pts']])
        moments = '　/　'.join(f'{w[0]:g}–{w[-1]:g} 秒 · {len(w)} 格' for w in parts)
        metrics = ''.join(f'<span><b>{esc(k)}</b>　{esc(v)}</span>' for k,v in r['metrics'].items())
        times = '<br>'.join('　'.join(f'{t:g}' for t in w) for w in parts)
        preview = local(path,r.get('preview'),{'.jpg','.jpeg','.png','.webp'})
        proof = local(path,r.get('proof'),{'.mp4','.jpg','.jpeg','.png','.webp','.mov','.html','.csv','.md','.json'})
        output += [
          f'<article id="v{i:02d}" data-group="{esc(r["type"])}"><small class="mark">V{i:02d}　{esc(r["type"])}　/　{esc(r["query"])}</small>',
          f'<h2><a target="_blank" rel="noopener noreferrer" href="{esc(r["url"])}">{esc(r.get("title") or r["author"])} ↗</a></h2>',
          f'<small>{esc(r["author"])}　·　{esc(r["published"])}</small>',
          f'<div class="score">{metrics}<span>评分　{esc(r["rating"])}</span></div>',
          f'<p><strong>选择理由</strong>　{esc(r["choice"])}</p><p><strong>{moments}</strong>　{esc(r["observed"])}</p>',
          f'<details><summary>核对窗口和范围</summary>{esc(r["coverage"])}<br><code>{times}</code></details>',
          f'<div class="result"><b>第 {esc(r["shot"])} 镜</b>　{esc(r["hypothesis"])}<p>{esc(r["test"])}</p>']
        if preview:
            output.append(f'<img alt="本片试验 V{i:02d}" loading="lazy" src="{preview}"><small>{esc(r.get("legend","本片试验画面"))}</small><br>')
        if proof:
            output.append(f'<a href="{proof}">打开本片证据</a>')
        output.append('<a class="up" href="#top">返回筛选 ↑</a></div></article>')
    output.append(f'</main><script>{SCRIPT}</script></html>')
    return '\n'.join(output)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path',type=Path)
    parser.add_argument('--out',default='拆片.html')
    parser.add_argument('--tested',action='store_true')
    args = parser.parse_args()
    if Path(args.out).name != args.out or not args.out.endswith('.html') or '\\' in args.out:
        parser.error('输出仅允许同目录 HTML 文件名')
    problems = check(args.path,args.tested)
    if problems:
        raise SystemExit('\n'.join(problems))
    out = args.path.with_name(args.out)
    with out.open('x',encoding='utf-8') as handle:
        handle.write(html_page(args.path))
    print(out)
