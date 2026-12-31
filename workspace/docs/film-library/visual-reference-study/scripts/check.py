"""Check documentation only. Never fetch a video, infer popularity or grade imagery."""
import argparse
import json
import math
from pathlib import Path
from urllib.parse import urlsplit


def times(values):
    return (isinstance(values, list) and len(values) >= 2 and
            all(type(v) in (float, int) and 0 <= v < math.inf for v in values) and
            all(a < b for a, b in zip(values, values[1:])))


def link(value):
    if not isinstance(value, str) or any(c.isspace() for c in value):
        return False
    try:
        page = urlsplit(value)
        return (page.scheme in {'http', 'https'} and page.hostname and
                page.username is None and page.password is None)
    except ValueError:
        return False


def check(path, tested=False):
    d = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(d, dict):
        return ['总表应为 JSON 对象']
    errors = []

    def require(obj, fields, label):
        for field in fields.split():
            if not str(obj.get(field) or '').strip():
                errors.append(f'{label} 缺 {field}')

    require(d, 'platform time scope', '总表')
    names, rows = d.get('types'), d.get('rows')
    if not (isinstance(names, list) and names and
            all(isinstance(x, str) and x.strip() for x in names)):
        return errors + ['types 应为非空体验名数组']
    if len(set(names)) != len(names):
        errors.append('types 有重名')
    if not isinstance(rows, list) or not rows:
        return errors + ['rows 应为非空记录数组']
    seen = set()
    for i, r in enumerate(rows, 1):
        if not isinstance(r, dict):
            errors.append(f'{i} 记录应为对象')
            continue
        require(r, 'type query url author published metrics rating choice coverage observed hypothesis shot test', i)
        label = r.get('type')
        if label in names:
            seen.add(label)
        else:
            errors.append(f'{i} 体验未列入 types')
        if not link(r.get('url')):
            errors.append(f'{i} 缺公开作品链接')
        if not isinstance(r.get('metrics'), dict) or not r.get('metrics'):
            errors.append(f'{i} metrics 应列互动原值或未显示')
        pts = r.get('pts')
        if not times(pts):
            errors.append(f'{i} 时间戳未核')
        if 'windows' in r:
            windows = r['windows']
            if not (isinstance(windows, list) and windows and all(times(w) for w in windows)):
                errors.append(f'{i} 观察窗时间戳未核')
            elif pts not in windows:
                errors.append(f'{i} 主观察窗未列入 windows')
        if tested:
            base = path.resolve().parent.parent
            proof, test = r.get('proof'), r.get('test')
            try:
                if not isinstance(proof, str) or Path(proof).is_absolute():
                    raise ValueError()
                p = (base / proof).resolve()
                if (base not in p.parents or not p.is_file() or not p.stat().st_size or
                        not isinstance(test, str) or test.strip().startswith(('待验', '未试', '待试', '未验', '待补'))):
                    raise ValueError()
            except (OSError, RuntimeError, ValueError):
                errors.append(f'{i} 缺本机试验')
    errors.extend('未覆盖 ' + s for s in names if s not in seen)
    contract = d.get('reference_contract') or d.get('contract')
    if contract == 2:
        requested = d.get('requested_references')
        searches = d.get('searches')
        materials = d.get('materials')
        if not isinstance(requested, list):
            errors.append('v2 缺 requested_references 数组')
        if not isinstance(searches, list) or not searches:
            errors.append('v2 缺平台同类作品 searches')
        if not isinstance(materials, list) or not materials:
            errors.append('v2 缺素材检索与许可 materials')
        for i, item in enumerate(searches or [], 1):
            if not isinstance(item, dict):
                errors.append(f'v2 search {i} 应为对象')
                continue
            require(item, 'id platform query url captured_at status', f'v2 search {i}')
            if item.get('status') != 'observed':
                errors.append(f'v2 search {i} 未标为 observed')
            if not isinstance(item.get('results'), list) or not item.get('results'):
                errors.append(f'v2 search {i} 缺 results')
        for i, item in enumerate(materials or [], 1):
            if not isinstance(item, dict):
                errors.append(f'v2 material {i} 应为对象')
                continue
            require(item, 'id kind path_or_url license_status usage status', f'v2 material {i}')
            if item.get('status') not in ('candidate', 'adopted', 'rejected'):
                errors.append(f'v2 material {i} status 无效')
        for i, row in enumerate(rows, 1):
            if not isinstance(row, dict):
                continue
            require(row, 'video_id search_ids material_ids', f'v2 row {i}')
            if not isinstance(row.get('search_ids'), list) or not row.get('search_ids'):
                errors.append(f'v2 row {i} 缺 search_ids')
            if not isinstance(row.get('material_ids'), list) or not row.get('material_ids'):
                errors.append(f'v2 row {i} 缺 material_ids')
        if tested and d.get('tested') is not True:
            errors.append('v2 视觉研究未标 tested=true')
    return errors


if __name__ == '__main__':
    a = argparse.ArgumentParser()
    a.add_argument('path', type=Path)
    a.add_argument('--tested', action='store_true')
    x = a.parse_args()
    try:
        errors = check(x.path, x.tested)
    except (OSError, ValueError) as exc:
        raise SystemExit('无法读取研究记录 ' + str(exc))
    if errors:
        raise SystemExit('\n'.join(errors))
    print('记录结构通过，视觉判断与源帧完整性须另核。')
