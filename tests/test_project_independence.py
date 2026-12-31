import re
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
FORBIDDEN = re.compile(r"(?:/Users/[^\s'\"]+/Developer/|\.\./)(?:BeeMedia|BeeKB|BeeTable|BeeLive|BeeScribe|Test)(?:[/\\]|$)")


class ProjectIndependence(unittest.TestCase):
    """Core BeeFlow code must not acquire sibling-project runtime paths."""

    def test_core_has_no_sibling_project_paths(self):
        roots = [ROOT / 'beeflow', ROOT / 'scripts', ROOT / 'services']
        allowed = {ROOT / 'scripts/external_ltx_mlx_worker.py'}
        findings = []
        for entry in roots:
            files = [entry] if entry.is_file() else [p for p in entry.rglob('*') if p.is_file()]
            for path in files:
                if path in allowed or path.suffix not in {'.py', '.sh', '.mjs', '.js'}:
                    continue
                text = path.read_text(encoding='utf-8', errors='ignore')
                for line_no, line in enumerate(text.splitlines(), 1):
                    if FORBIDDEN.search(line):
                        findings.append(f'{path.relative_to(ROOT)}:{line_no}:{line.strip()}')
        self.assertEqual(findings, [], '\n'.join(findings))

    def test_cpu_ltx_defaults_are_explicit(self):
        for rel in ('scripts/film_guide.py', 'scripts/film_ltx.py', 'scripts/film_ltx_cpu/ops.py'):
            text = (ROOT / rel).read_text(encoding='utf-8')
            self.assertNotIn('ROOT.parent/\'BeeModel', text, rel)
            self.assertNotIn('HOME.parent/\'BeeModel', text, rel)
            self.assertNotIn("'/Volumes/Model/models/ltx-2.5-mlx-q8-fixed'", text, rel)


if __name__ == '__main__':
    unittest.main()
