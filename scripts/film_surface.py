"""Keep a moving foreground and allow local changes only on the visible surface.

Masks are lossless RGB object passes. A fully saturated primary (pure red by
default) permits edits. Ambiguous edges and protected elements are excluded.
This tool composites *decoded RGB* at the test plate resolution. It never
upscales, retimes, samples a model, imports a project script or writes a master.
"""
from contextlib import ExitStack, contextmanager
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import subprocess as sp
import time

from film_guide import check, digest, media, save

CHANNELS = {'red': 0, 'green': 1, 'blue': 2}
FF = ['ffmpeg', '-nostdin', '-v', 'error', '-n', '-threads', '2', '-filter_threads', '1']


def args(group):
    p = group.add_parser('surface', help='只替换可见表面，读回每格保护区。默认仅核素材')
    p.add_argument('batch')
    p.add_argument('base', help='原始静音底片，保留音轨的成片另存')
    p.add_argument('paint', help='同格、同画幅的重绘结果')
    p.add_argument('mask', help='相同机位的 FFV1 RGB 物体遮罩，纯原色允许修改')
    p.add_argument('--channel', choices=list(CHANNELS), default='red')
    p.add_argument('--rim', type=int, default=1, help='允许区内再保留的边缘像素数')
    p.add_argument('--feather', type=int, default=2, help='边缘内侧渐变宽度')
    p.add_argument('--run', help='新运行编号，写无损片与保护区读回检查')
    p.set_defaults(run_guide=execute)


@contextmanager
def process(cmd, **kwargs):
    with sp.Popen(cmd, **kwargs) as p:
        try:
            yield p
            if p.stdin:
                p.stdin.close()
            check(p.wait() == 0, 'FFmpeg 处理未完成')
        except BaseException:
            if p.poll() is None:
                p.kill()
            raise


def reader(group, source):
    command = FF + ['-protocol_whitelist', 'file', '-i', str(source),
                    '-map', '0:v:0', '-fps_mode', 'passthrough', '-an',
                    '-pix_fmt', 'rgb24', '-f', 'rawvideo', 'pipe:1']
    return group.enter_context(process(command, stdout=sp.PIPE)).stdout


def pure(pixels, channel):
    """One byte per pixel. Mixed IDs and antialiased pixels are protected."""
    full = bytes(255 if i == 255 else 0 for i in range(256))
    zero = bytes(255 if i == 0 else 0 for i in range(256))
    planes = (pixels[c::3].translate(full if c == channel else zero) for c in range(3))
    a, b, c = (int.from_bytes(row, 'little') for row in planes)
    return (a & b & c).to_bytes(len(pixels)//3, 'little')


def erode(mask, width):
    """3x3 binary erosion with a black border, no wrap across scanlines."""
    rows = [0] + [int.from_bytes(mask[i:i + width], 'little')
                   for i in range(0, len(mask), width)] + [0]
    out = bytearray()
    for upper, row, lower in zip(rows, rows[1:], rows[2:]):
        bits = upper & row & lower
        out.extend((bits & (bits >> 8) & (bits << 8)).to_bytes(width, 'little'))
    return bytes(out)


def weights(mask, width, rim, feather):
    allowed = mask
    for _ in range(rim):
        allowed = erode(allowed, width)
    alpha = bytearray(len(mask))
    for step in range(feather + 1):
        value = round(255 * (step + 1)/(feather + 1))
        cursor = allowed.find(b'\xff')
        while cursor != -1:
            end = allowed.find(b'\0', cursor)
            if end < 0:
                end = len(mask)
            alpha[cursor:end] = bytes([value]) * (end - cursor)
            cursor = allowed.find(b'\xff', end)
        if step < feather:
            allowed = erode(allowed, width)
    return alpha


def blend(base, paint, alpha):
    output = bytearray(base)
    for j, coef in enumerate(alpha):
        if not coef:
            continue
        i = j * 3
        if coef == 255:
            output[i:i + 3] = paint[i:i + 3]
        else:
            for k in range(i, i + 3):
                output[k] = (paint[k]*coef + base[k]*(255 - coef) + 127)//255
    return bytes(output)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def render(paths, plan, dest):
    spec = plan['inputs']['base']
    w, h, n = (spec[k] for k in ['width', 'height', 'count'])
    size = w*h*3
    out = dest/'result.mkv'
    steps = []
    with ExitStack() as group:
        sources = [reader(group, paths[key]) for key in ['base', 'paint', 'mask']]
        cmd = FF + ['-f', 'rawvideo', '-s', f'{w}x{h}', '-r', spec['fps'], '-pix_fmt', 'rgb24',
                    '-i', 'pipe:0', '-an', '-fps_mode', 'passthrough', '-c:v', 'ffv1',
                    '-threads', '2', '-pix_fmt', 'bgr0', str(out)]
        sink = group.enter_context(process(cmd, stdin=sp.PIPE)).stdin
        for i in range(n):
            a, b, m = (f.read(size) for f in sources)
            check(len(a) == len(b) == len(m) == size, '第 %d 格未读全' % i)
            mask = pure(m, CHANNELS[plan['channel']])
            alpha = weights(mask, w, plan['rim'], plan['feather'])
            result = blend(a, b, alpha)
            steps.append(dict(frame=i, allowed=mask.count(255), active=w*h-alpha.count(0),
                              solid=alpha.count(255), sha256=sha(result), base=sha(a),
                              paint=sha(b), mask=sha(m), alpha=sha(alpha)))
            sink.write(result)
        check(all(not f.read(1) for f in sources), '有额外画格')
    check(any(r['active'] for r in steps), '未选中可修改区域，请核对通道和边缘宽度')
    check(any(r['allowed'] < w*h for r in steps), '遮罩全开，未保护任何像素')
    info = media(out, 'motion')
    check(all(info[k] == spec[k] for k in ('width', 'height', 'count')) and
          Fraction(info['fps']) == Fraction(spec['fps']), '合成后规格不符')
    # Re-open the file, base and masks to check the protected region independently.
    with ExitStack() as group:
        output, original, masks = (reader(group, p) for p in (out, paths['base'], paths['mask']))
        for record in steps:
            data, base, raw = (f.read(size) for f in (output, original, masks))
            check(sha(data) == record['sha256'] and sha(base) == record['base'] and
                  sha(raw) == record['mask'], '无损读回不一致')
            permitted = pure(raw, CHANNELS[plan['channel']])
            for _ in range(plan['rim']):
                permitted = erode(permitted, w)
            # Collapse the three channels to a per-pixel changed flag.
            delta = int.from_bytes(data, 'little') ^ int.from_bytes(base, 'little')
            rgb = delta.to_bytes(size, 'little')
            diffs = [int.from_bytes(rgb[c::3], 'little') for c in range(3)]
            changed = (diffs[0] | diffs[1] | diffs[2]).to_bytes(w*h, 'little')
            check(not (int.from_bytes(changed, 'little') & ~int.from_bytes(permitted, 'little')),
                  '检测到保护区有变动')
            record.update(changed=w*h-changed.count(0), outside=0)
        check(all(not f.read(1) for f in (output, original, masks)), '回读帧数不符')
    save(dest/'pixels.json', steps)
    return dict(observed=info, changed=sum(r['changed'] for r in steps), outside=0,
                frames_sha=digest(dest/'pixels.json'), sha256=digest(out), file=out.name)


def execute(a, base, inside, token):
    check(0 <= a.rim <= 32 and 0 <= a.feather <= 32, '边缘宽度范围 0 至 32')
    paths = {name:inside(base,getattr(a, name)) for name in ('base','paint','mask')}
    check(len(set(paths.values())) == 3, '原片、重绘和遮罩需要单独指定')
    inputs = {}
    for key,path in paths.items():
        check(path.is_file(), '缺少影片 '+key)
        item = media(path, 'motion')
        check(item['count'] > 1, '需要连续画格')
        inputs[key] = dict(path=str(path.relative_to(base)), sha256=digest(path), **item)
    check(len({(x['width'],x['height'],x['count'],Fraction(x['fps']))
               for x in inputs.values()}) == 1, '画幅、帧数或帧率不符，未进行缩放或补帧')
    mask = inputs['mask']
    check(mask['codec'] == 'ffv1', '遮罩须为无损 FFV1 RGB')
    pix = sp.check_output(['ffprobe','-v','error','-protocol_whitelist','file',
        '-show_entries','stream=pix_fmt','-of','csv=p=0',str(paths['mask'])], text=True)
    check(pix.strip() in ('bgr0','bgra','gbrp','rgb24'), '遮罩须为 RGB 原色物体通道')
    plan = dict(schema='beeflow.surface/1', inputs=inputs, channel=a.channel, rim=a.rim,
                feather=a.feather, online=False, script=digest(Path(__file__)),
                registration='按帧号配对。请另验相机、动作相位和全部遮挡。')
    if not a.run:
        print(json.dumps(plan,ensure_ascii=False,indent=2))
        return
    start = time.monotonic()
    dest = inside(base,'artifacts/runs/'+token(a.run))
    dest.mkdir(parents=True,exist_ok=False)
    save(dest/'plan.json', plan)
    try:
        info = render(paths, plan, dest)
    except sp.SubprocessError as err:
        raise ValueError('本机画格处理失败') from err
    check(all(digest(path) == inputs[name]['sha256'] for name,path in paths.items()),
          '合成期间输入有变化')
    check(json.loads((dest/'plan.json').read_text()) == plan, '合成记录有变化')
    result = dict(status='composited-unreviewed', review='pending', online=False, **info,
                  plan_sha=digest(dest/'plan.json'),elapsed=round(time.monotonic()-start,3))
    result['file'] = str((dest/result['file']).relative_to(base))
    save(dest/'receipt.json', result)
    print(json.dumps(result, ensure_ascii=False))

