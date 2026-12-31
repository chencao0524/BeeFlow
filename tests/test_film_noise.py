"""The common noise of the two comparisons must not depend on reference count."""
import os
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]

# Exercise the sampler, without importing the large model, compiling Metal or
# loading a checkpoint. Opaque attention operators are unused in this test.
CHECK = """
import ast, math, sys
from pathlib import Path
from types import ModuleType
from unittest.mock import Mock

import torch
torch.set_num_threads(1)
base = Path(sys.argv[1])
sys.path.insert(0,str(base))
ops = ModuleType('film_ltx_cpu.ops')
for name in ['disp', 'heads', 'log', 'rms', 'rope_table', 'rotate', 'sa', 'unheads']:
    setattr(ops, name, Mock(side_effect=AssertionError('unnecessary model operator')))
sys.modules[ops.__name__] = ops
from film_ltx_cpu.diffusion import step, SIGMAS

call, = [a for a in ast.walk(ast.parse((base/'film_ltx.py').read_text())) if
    isinstance(a,ast.Call) and isinstance(a.func,ast.Name) and a.func.id=='step'
    and isinstance(a.args[0],ast.Name) and a.args[0].id=='v']
assert any(k.arg=='sample_tokens' and isinstance(k.value,ast.Attribute)
           and k.value.attr=='count' for k in call.keywords)

for length,extra in [(720,144),(12,6),(24,2),(300,100)]:
    x=torch.linspace(-1,1,(length+extra)*128).reshape(-1,128)
    y=x.add(.2)
    g1=torch.Generator().manual_seed(159)
    g2=torch.Generator().manual_seed(159)
    for s,n in zip(SIGMAS,SIGMAS[1:]):
        base=step(x[:length],y[:length],s,n,g1)
        test=step(x,y,s,n,g2,sample_tokens=length)
        assert torch.equal(base,test[:length])
        assert torch.equal(test[length:],y[length:])
        a=x[:3]
        assert torch.equal(step(a,a,s,n,g1),step(a,a,s,n,g2))
        assert torch.equal(g1.get_state(),g2.get_state())
    for bad in (-1,0,len(x)+1):
        try:step(x,y,1.,.75,g2,sample_tokens=bad)
        except ValueError:pass
        else:raise AssertionError('out of range')
"""


class Sampler(unittest.TestCase):
    def test_references_do_not_change_draws(self):
        configured = os.environ.get('BEEFLOW_LTX_PYTHON')
        default = ROOT.parent/'BeeModel/var/environments/kokoro-zh/bin/python'
        python = configured or (str(default) if default.is_file() else sys.executable)
        probe = subprocess.run([python, '-I', '-B', '-c',
            'import importlib.util,sys;sys.exit(importlib.util.find_spec("torch") is None)'],
            capture_output=True,timeout=10)
        if probe.returncode:
            self.skipTest("PyTorch unavailable")
        result = subprocess.run([python, '-I', '-B', '-c', CHECK, str(ROOT/'scripts')],
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)


if __name__=='__main__':
    unittest.main()
