import hashlib
import importlib.util
import json
from pathlib import Path
import stat
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


def load_worker():
    path = ROOT / 'scripts/external_ltx_mlx_worker.py'
    spec = importlib.util.spec_from_file_location('external_ltx_mlx_worker_test', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ExternalLtxWorker(unittest.TestCase):
    def test_python_path_preserves_venv_symlink(self):
        worker = load_worker()
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            target = root / 'python-target'
            target.write_text('#!/bin/sh\n')
            target.chmod(stat.S_IRWXU)
            link = root / 'venv-python'
            link.symlink_to(target)
            self.assertEqual(worker.python_path(str(link)), link)

    def test_claim_validate_execute_and_do_not_repeat_finished_job(self):
        worker = load_worker()
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / 'BeeFlow'
            root.mkdir()
            queue = root / 'jobs'
            queue.mkdir()
            output = root / 'out'
            output.mkdir()
            prompt = root / 'prompt.txt'
            prompt.write_text('a test prompt', encoding='utf8')
            audio = root / 'driver.wav'
            audio.write_bytes(b'fake wav')
            model = root / 'model'
            model.mkdir()
            (model / 'transformer-distilled.safetensors').write_bytes(b'weights')
            (model / 'tokenizer.json').write_bytes(b'tokenizer')
            runner = root / 'fake_runner.py'
            runner.write_text(
                "from pathlib import Path\n"
                "import sys\n"
                "Path(sys.argv[sys.argv.index('-o')+1]).write_bytes(b'video')\n",
                encoding='utf8')
            job = queue / 'job-one'
            job.mkdir()
            sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
            (job / 'request.json').write_text(json.dumps({
                'schema': worker.JOB_SCHEMA,
                'job_id': 'job-one',
                'provider': 'external-ltx-mlx',
                'model_id': model.name,
                'inputs': {'prompt': {'path': 'prompt.txt', 'sha256': sha(prompt)},
                           'audio': {'path': 'driver.wav', 'sha256': sha(audio)}},
                'output_dir': 'out',
                'params': {'width': 64, 'height': 64, 'frames': 9, 'frame_rate': 24, 'seed': 7},
            }), encoding='utf8')
            result = worker.run_job(job, root.resolve(), Path('/usr/bin/python3'), model.resolve(), runner.resolve(), {})
            self.assertEqual(result['status'], 'done')
            self.assertEqual((output / 'result.mp4').read_bytes(), b'video')
            self.assertTrue((output / 'external-ltx-mlx-receipt.json').is_file())
            self.assertEqual(result['model_id'], model.name)
            self.assertNotIn('model', result)
            self.assertNotIn(str(model), json.dumps(result))
            self.assertEqual(result['audio_sha256'], sha(audio))
            self.assertNotIn(' -I ', ' '.join(result['command_template']))
            self.assertEqual(worker.jobs(queue), [])

    def test_rejects_unsupported_last_frame_and_bad_digest(self):
        worker = load_worker()
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            job = root / 'job'
            job.mkdir()
            model = root / 'model'
            model.mkdir()
            (model / 'transformer-distilled.safetensors').write_bytes(b'w')
            (model / 'tokenizer.json').write_bytes(b't')
            prompt = root / 'prompt.txt'
            prompt.write_text('x', encoding='utf8')
            (job / 'request.json').write_text(json.dumps({
                'schema': worker.JOB_SCHEMA, 'job_id': 'job', 'provider': 'external-ltx-mlx',
                'model': str(model),
                'inputs': {'prompt': {'path': 'prompt.txt', 'sha256': hashlib.sha256(prompt.read_bytes()).hexdigest()},
                           'last': {'path': 'prompt.txt', 'sha256': '0'*64}},
                'output_dir': '.',
                'params': {'width': 64, 'height': 64, 'frames': 9, 'frame_rate': 24, 'seed': 1},
            }), encoding='utf8')
            result = worker.run_job(job, root, Path('/usr/bin/python3'), model, root/'runner.py', {})
            self.assertEqual(result['status'], 'failed')
            self.assertIn('当前 worker 只支持', result['error'])


if __name__ == '__main__':
    unittest.main()
