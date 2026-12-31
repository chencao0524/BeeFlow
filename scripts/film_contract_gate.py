#!/usr/bin/env python3
"""BeeFlow cross-session production contract gate.

This gate checks evidence artifacts, not prose claims. It is intentionally
conservative and never publishes or renders anything.
"""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
SPACE=ROOT/'workspace'
STAGES=('design','pilot','delivery')


def fail(errors, message):
    errors.append(message)


def load(path, errors, label):
    if not path.is_file():
        fail(errors, f'缺少 {label}: {path.relative_to(ROOT)}')
        return None
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except Exception as exc:
        fail(errors, f'{label} 不是有效 JSON: {path.relative_to(ROOT)} ({exc})')
        return None


def batch_path(name):
    if not name or '/' in name or '..' in name:
        raise ValueError('批次名必须是单层目录')
    path=SPACE/'batches'/name
    if not path.is_dir():
        raise ValueError(f'批次不存在: {name}')
    return path


def first_existing(base, names):
    for name in names:
        path=base/name
        if path.is_file():
            return path
    return None


def read_text(path):
    return path.read_text(encoding='utf-8') if path and path.is_file() else ''


def check_visual_research(batch, errors):
    candidates=sorted((batch/'docs').glob('视觉研究*.json'))
    if not candidates:
        fail(errors, '缺少视觉参考研究 JSON。必须先做同类作品拆片')
        return
    valid=False
    for path in candidates:
        try:
            data=json.loads(path.read_text(encoding='utf-8'))
        except Exception:
            continue
        rows=data.get('rows') if isinstance(data,dict) else None
        types=data.get('types') if isinstance(data,dict) else None
        if not isinstance(rows,list) or not rows or not isinstance(types,list) or not types:
            continue
        seen={r.get('type') for r in rows if isinstance(r,dict)}
        if not set(types).issubset(seen):
            continue
        good=True
        for row in rows:
            if not isinstance(row,dict): good=False; break
            required=('type','query','url','metrics','rating','choice','pts','coverage','observed','hypothesis','shot','test','proof')
            if any(not row.get(k) for k in required): good=False; break
            if str(row.get('test','')).strip().startswith(('待验','未试','待试','未验','待补')): good=False; break
            proof=batch/str(row.get('proof'))
            if not proof.is_file(): good=False; break
        if good:
            valid=True; break
    if not valid:
        fail(errors, '视觉研究记录缺字段、缺逐类覆盖或缺本机试片证据')


def check_materials(batch, errors):
    paths=[]
    for pattern in ('资源选用*.md','资源选用*.json','素材来源与署名*.md','素材来源*.json'):
        paths.extend((batch/'docs').glob(pattern))
    if not paths:
        fail(errors, '缺少素材检索/选用/来源记录。不能直接进入制作')
        return
    text='\n'.join(read_text(p) for p in paths)
    if not any(k in text for k in ('采用','选用','淘汰','许可','来源','SHA','sha256')):
        fail(errors, '素材记录缺少采用、淘汰、来源、许可或校验值证据')


def check_script(batch, plan, errors):
    script_ref=plan.get('script') if isinstance(plan,dict) else None
    script=(batch/script_ref) if isinstance(script_ref,str) else None
    if not script or not script.is_file():
        fail(errors, 'preflight 未绑定有效的逐片 scripts.json')
    else:
        data=load(script,errors,'逐片脚本')
        if not isinstance(data,list) or not data:
            fail(errors, '逐片脚本必须是非空数组')
    detail=first_existing(batch/'docs',['短片脚本与分镜.md','短片脚本与分镜-v02.md','分镜.md'])
    if not detail:
        fail(errors, '缺少详细逐镜脚本。梗概不能替代分镜')
    else:
        text=read_text(detail)
        if not any(k in text for k in ('镜','shot','time','起止')):
            fail(errors, '详细分镜缺镜号或时间码')
    card=first_existing(batch/'docs',['策划卡.md','策划卡-v02.md'])
    if not card or not all(k in read_text(card) for k in ('Stop','Stay','Feel','Finish','Send')):
        fail(errors, '缺少 Five-S Story 五项策划证据')


def check_preflight(plan, errors):
    if not isinstance(plan,dict): return
    checks=plan.get('checks')
    if not isinstance(checks,list) or not checks:
        fail(errors, 'preflight 缺少逐片检查卡')
        return
    for i,c in enumerate(checks,1):
        for key in ('mode','audience','need','issue','frame','action','at2','clue','payoff','explain','finish','boundary','quality','risks'):
            if not c.get(key): fail(errors, f'preflight 第{i}条缺 {key}')
        if not isinstance(c.get('sources'),list) or not c['sources']:
            fail(errors, f'preflight 第{i}条缺事实/素材来源')


def check_pilot(batch, plan, errors):
    ref=plan.get('pilot') if isinstance(plan,dict) else None
    path=(batch/ref) if isinstance(ref,str) else None
    data=load(path,errors,'pilot 复核') if path else None
    if not isinstance(data,dict) or not data.get('rows'):
        fail(errors, '缺少 pilot 首帧、第五秒和音轨证据')
        return
    for i,row in enumerate(data['rows'],1):
        if row.get('result') not in ('pass','通过'):
            fail(errors, f'pilot 第{i}条未通过')
        for key in ('first','fifth','audio'):
            item=row.get(key)
            if not isinstance(item,dict) or not item.get('file') or not (batch/item['file']).is_file():
                fail(errors, f'pilot 第{i}条缺 {key} 文件')


def check_delivery(batch, plan, errors):
    qa=sorted((batch/'artifacts/qa').glob('*/audit.json'))
    reviews=[]
    for audit in qa:
        review=audit.parent/'review.json'
        if review.is_file(): reviews.append(review)
    if not reviews:
        fail(errors, '缺少成片逐帧审片 review.json')
        return
    good=False
    for review in reviews:
        try: data=json.loads(review.read_text(encoding='utf-8'))
        except Exception: continue
        windows=data.get('windows',[])
        playback=data.get('playback'); listening=data.get('listening')
        if windows and isinstance(playback,dict) and playback.get('state')=='已核' and isinstance(listening,dict) and listening.get('state')=='已核':
            good=True; break
    if not good:
        fail(errors, '逐帧审片未同时完成全帧覆盖、原速回放和独听')
    delivery=list((batch/'artifacts/delivery').rglob('*.mp4'))
    if not delivery: fail(errors, '缺少 delivery MP4')
    covers=list((batch/'artifacts/delivery').rglob('*封面*.png'))
    if not covers: fail(errors, '缺少独立封面')


def run(name, stage='design', as_json=False):
    if stage not in STAGES: raise ValueError('stage 必须是 design、pilot 或 delivery')
    batch=batch_path(name); errors=[]
    plan_path=batch/'docs/film/preflight.json'
    if not plan_path.is_file():
        alt=batch/'docs/film/preflight-v02.json'
        plan_path=alt if alt.is_file() else plan_path
    plan=load(plan_path,errors,'preflight 方案')
    if plan:
        check_preflight(plan,errors); check_script(batch,plan,errors)
    check_visual_research(batch,errors); check_materials(batch,errors)
    if stage in ('pilot','delivery'): check_pilot(batch,plan or {},errors)
    if stage=='delivery': check_delivery(batch,plan or {},errors)
    payload={'pass':not errors,'batch':name,'stage':stage,'errors':errors,'plan':str(plan_path.relative_to(ROOT))}
    if as_json: print(json.dumps(payload,ensure_ascii=False,indent=2))
    else:
        print(('PASS' if not errors else 'FAIL')+' film contract gate '+name+' ['+stage+']')
        for e in errors: print(' - '+e)
    return 0 if not errors else 1


def main():
    p=argparse.ArgumentParser(); p.add_argument('batch'); p.add_argument('--stage',choices=STAGES,default='design'); p.add_argument('--json',action='store_true'); a=p.parse_args()
    try: return run(a.batch,a.stage,a.json)
    except (OSError,ValueError) as exc: print('FAIL '+str(exc)); return 2

if __name__=='__main__': sys.exit(main())
