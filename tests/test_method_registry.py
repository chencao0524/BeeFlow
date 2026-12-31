import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import method_registry


class MethodRegistryTests(unittest.TestCase):
    def test_catalog_methods_and_profiles_are_valid(self):
        for row in method_registry.method_rows():
            self.assertEqual(method_registry.check_method(row["method_id"]), [])
        for row in method_registry.profile_rows():
            self.assertEqual(method_registry.check_profile(row["profile_id"]), [])

    def test_lock_writes_hashes_to_batch(self):
        with tempfile.TemporaryDirectory() as tmp:
            batch = Path(tmp) / "workspace" / "batches" / "batch"
            (batch / "docs").mkdir(parents=True)
            with patch.object(method_registry, "ROOT", Path(tmp)), patch.object(method_registry, "METHODS", Path(tmp) / "methods"), patch.object(method_registry, "CATALOG", Path(tmp) / "methods" / "catalog.json"):
                methods = Path(tmp) / "methods"
                (methods / "qinghe-digital-human-v1").mkdir(parents=True)
                (methods / "profiles").mkdir(parents=True)
                for name, content in (("catalog.json", {"methods": [{"method_id": "m", "version": "1", "path": "m/method.json"}], "profiles": [{"profile_id": "p", "path": "profiles/p.json"}]}),):
                    (methods / name).write_text(json.dumps(content), encoding="utf-8")
                (methods / "m").mkdir()
                (methods / "m/method.json").write_text(json.dumps({"schema":"beeflow.method.v1","method_id":"m","version":"1","status":"ready","title":"m","workflow":"production.md","hard_gates":"qa.md"}), encoding="utf-8")
                (methods / "m/production.md").write_text("x", encoding="utf-8")
                (methods / "m/qa.md").write_text("x", encoding="utf-8")
                (methods / "profiles/p.json").write_text(json.dumps({"schema":"beeflow.method-profile.v1","profile_id":"p","status":"ready","method_ids":["m"]}), encoding="utf-8")
                ns = type("Args", (), {"profile":"p", "batch":"batch", "reason":"test"})()
                self.assertEqual(method_registry.cmd_lock(ns), 0)
                data = json.loads((batch / "docs/method-lock.json").read_text())
                self.assertEqual(data["profile_id"], "p")
                self.assertEqual(data["methods"][0]["method_id"], "m")
                self.assertTrue(data["catalog_sha256"])


if __name__ == "__main__":
    unittest.main()
