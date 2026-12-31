import hashlib
import importlib.util
from pathlib import Path
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


def load_worker():
    path = ROOT / "scripts/icloud_archive_worker.py"
    spec = importlib.util.spec_from_file_location("icloud_archive_worker_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ICloudArchiveWorker(unittest.TestCase):
    def test_stable_file_is_verified_then_moved(self):
        worker = load_worker()
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            inbox = root / "workspace/.runtime/icloud-outbox"
            icloud = root / "CloudDocs"
            icloud.mkdir()
            source = inbox / "20261230-demo" / "成片.mp4"
            source.parent.mkdir(parents=True)
            source.write_bytes(b"demo artifact")
            archive = worker.ArchiveWorker(inbox, icloud, settle_seconds=0)
            archive.prepare()

            self.assertEqual(archive.process_once(), [])
            result = archive.process_once()[0]
            target = icloud / "BeeFlow归档/20261230-demo/成片.mp4"
            self.assertEqual(result["status"], "moved")
            self.assertFalse(source.exists())
            self.assertEqual(target.read_bytes(), b"demo artifact")
            self.assertEqual(result["sha256"], hashlib.sha256(b"demo artifact").hexdigest())

    def test_identical_destination_is_deduplicated(self):
        worker = load_worker()
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            inbox = root / "inbox"
            icloud = root / "CloudDocs"
            icloud.mkdir()
            source = inbox / "batch" / "a.txt"
            target = icloud / "BeeFlow归档/batch/a.txt"
            source.parent.mkdir(parents=True)
            target.parent.mkdir(parents=True)
            source.write_text("same", encoding="utf8")
            target.write_text("same", encoding="utf8")
            archive = worker.ArchiveWorker(inbox, icloud, settle_seconds=0)
            archive.prepare()
            archive.process_once()
            result = archive.process_once()[0]
            self.assertEqual(result["status"], "already_present")
            self.assertFalse(source.exists())

    def test_conflict_keeps_staged_source(self):
        worker = load_worker()
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            inbox = root / "inbox"
            icloud = root / "CloudDocs"
            icloud.mkdir()
            source = inbox / "batch" / "a.txt"
            target = icloud / "BeeFlow归档/batch/a.txt"
            source.parent.mkdir(parents=True)
            target.parent.mkdir(parents=True)
            source.write_text("new", encoding="utf8")
            target.write_text("old", encoding="utf8")
            archive = worker.ArchiveWorker(inbox, icloud, settle_seconds=0)
            archive.prepare()
            archive.process_once()
            result = archive.process_once()[0]
            self.assertEqual(result["status"], "failed")
            self.assertTrue(source.exists())
            self.assertEqual(target.read_text(encoding="utf8"), "old")

    def test_partial_and_hidden_files_are_ignored(self):
        worker = load_worker()
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            inbox = root / "inbox"
            icloud = root / "CloudDocs"
            icloud.mkdir()
            inbox.mkdir(parents=True)
            (inbox / "draft.mp4.part").write_bytes(b"partial")
            (inbox / ".hidden.mp4").write_bytes(b"hidden")
            archive = worker.ArchiveWorker(inbox, icloud, settle_seconds=0)
            archive.prepare()
            self.assertEqual(archive.process_once(), [])
            self.assertEqual(worker.staged_files(inbox), [])


if __name__ == "__main__":
    unittest.main()
