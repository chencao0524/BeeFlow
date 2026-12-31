"""Serial, offline LTX comparisons within one batch. Use through film guide-set.

Only read centrally installed Python modules. The ticket contains data, never
callbacks. The model is released when the last shot finishes or a check fails.
"""
import contextlib
import gc
import json
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from film import inside, token
from film_guide import build, check, digest, readback, save


class Resident:
    """Reuse only verified weights. Recreate the generator and latent state per shot."""
    def __init__(self, loader):
        self.loader = loader
        self.weights = None
        self.loads = 0

    def __call__(self, key):
        check(key == 'transformer-distilled', 'unexpected checkpoint')
        if self.weights is None:
            self.weights = self.loader(key)
            self.loads += 1
        # used tracks the named tensors consumed by this shot's prediction.
        self.weights.used.clear()
        return self.weights


def inputs(ticket, expected, root):
    check(ticket.parent.parent == root/'artifacts/runs' and ticket.name == 'set.json'
          and ticket.resolve() == ticket and digest(ticket) == expected, '对照清单路径或内容不符')
    spec = json.loads(ticket.read_text())
    check(spec['worker_sha'] == digest(Path(__file__)), '执行程序有变化')
    check(digest(inside(root, spec['brief'])) == spec['brief_sha'], '本次清单已更改')
    jobs = []
    for item in spec['jobs']:
        name = token(item['run'])
        check(name.startswith(ticket.parent.name + '-'), '运行编号不符')
        path = inside(root, 'artifacts/runs/' + name + '/plan.json')
        check(digest(path) == item['plan_sha'], '镜头方案已变化')
        plan = json.loads(path.read_text())
        brief = inside(root, plan['brief'])
        check(plan['brief_sha'] == digest(brief) and plan['series'] == ticket.parent.name,
              '本次镜头或所属组已变化')
        verified = build(root, json.loads(brief.read_text()), inside, token, 'local-ltx', plan['mode'])
        check(all(plan[k] == v for k, v in verified.items()), '镜头与计划不一致')
        jobs.append((path, plan, item['plan_sha']))
    return jobs


def run(ticket, expected):
    root = Path.cwd().resolve()
    jobs = inputs(ticket, expected, root)
    from film_ltx import drive, text_input, Weights
    # Project all distinct prompts before holding the large model in memory.
    # Avoid simultaneous encoder and transformer allocations on small machines.
    warm = {}
    for path, plan, _ in jobs:
        item = plan['inputs']['prompt']
        if item['sha256'] not in warm:
            start = time.monotonic()
            print('prepare', path.parent.name, flush=True)
            source = inside(root, item['path'])
            check(digest(source) == item['sha256'], '提示词已变更')
            tensors, state = text_input(source, path.parent)
            del tensors
            gc.collect()
            warm[item['sha256']] = dict(source=state, seconds=round(time.monotonic()-start, 3))
    save(ticket.parent/'text.json', warm)

    cached = Resident(Weights)
    for path, plan, code in jobs:
        start = time.monotonic()
        dest = path.parent
        print('begin', dest.name, flush=True)
        check(digest(path) == code, '运行时计划有变化')
        with (dest/'local.log').open('x') as out, contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            try:
                cold = cached.weights is None
                drive(path, cached)
                check(digest(path) == code, '渲染中计划有变化')
                result = readback(root, dest, plan, start)
                check(cached.loads == 1, '未按计划使用同一模型')
                check(json.loads((dest/'local.json').read_text())['source']['sha256'] ==
                      warm[plan['inputs']['prompt']['sha256']]['source']['sha256'], '本次文本条件不符')
                result.update(review='pending', plan_sha=code, set_sha=expected, model_load=cold)
                save(dest/'receipt.json', result)
            except Exception:
                traceback.print_exc()
                raise
        print('finished', dest.name, result['elapsed'], flush=True)
        gc.collect()


if __name__ == '__main__':
    run(Path(sys.argv[1]), sys.argv[2])

