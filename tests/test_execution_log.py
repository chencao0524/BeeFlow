import importlib.util
import json
import tempfile
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


def load_log():
    path = ROOT / 'scripts' / 'execution_log.py'
    spec = importlib.util.spec_from_file_location('execution_log_test', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ExecutionLog(unittest.TestCase):
    def test_disabled_does_not_write(self):
        log = load_log()
        with tempfile.TemporaryDirectory() as directory:
            old_runtime, old_config, old_global, old_space = log.RUNTIME, log.CONFIG, log.GLOBAL_LOG, log.SPACE
            try:
                log.RUNTIME = Path(directory) / 'runtime'
                log.CONFIG = log.RUNTIME / 'execution-log.json'
                log.GLOBAL_LOG = log.RUNTIME / 'execution.jsonl'
                log.SPACE = Path(directory) / 'workspace'
                log.configure(False)
                self.assertIsNone(log.log_event(action='x', status='started'))
                self.assertFalse(log.GLOBAL_LOG.exists())
            finally:
                log.RUNTIME, log.CONFIG, log.GLOBAL_LOG, log.SPACE = old_runtime, old_config, old_global, old_space

    def test_enabled_writes_batch_jsonl_and_redacts_sensitive_keys(self):
        log = load_log()
        with tempfile.TemporaryDirectory() as directory:
            old_runtime, old_config, old_global, old_space = log.RUNTIME, log.CONFIG, log.GLOBAL_LOG, log.SPACE
            try:
                log.RUNTIME = Path(directory) / 'runtime'
                log.CONFIG = log.RUNTIME / 'execution-log.json'
                log.GLOBAL_LOG = log.RUNTIME / 'execution.jsonl'
                log.SPACE = Path(directory) / 'workspace'
                log.configure(True, 'batch-01')
                path = log.log_event(
                    batch_id='batch-01', stage='topic_evidence', action='fetch', status='ok',
                    details={'count': 2, 'api_key': 'secret-value'},
                )
                self.assertTrue(path.is_file())
                event = json.loads(path.read_text(encoding='utf-8').strip())
                self.assertEqual(event['batch_id'], 'batch-01')
                self.assertEqual(event['details']['count'], 2)
                self.assertNotIn('api_key', event['details'])
                self.assertEqual(len(log.read_events('batch-01')), 1)
            finally:
                log.RUNTIME, log.CONFIG, log.GLOBAL_LOG, log.SPACE = old_runtime, old_config, old_global, old_space


if __name__ == '__main__':
    unittest.main()
