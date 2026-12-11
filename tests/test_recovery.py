from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from storage import Library, categorize


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.library = self.open_library()

    def open_library(self):
        library = Library(self.root, lambda *_: ("Technology", "test classifier"))
        library.initialize()
        self.addCleanup(self.close_log, library)
        return library

    @staticmethod
    def close_log(library):
        for handler in library.log.handlers[:]:
            handler.close()
            library.log.removeHandler(handler)

    def status(self, resource):
        with self.library.connect() as db:
            return db.execute("SELECT status FROM resources WHERE id=?", (resource,)).fetchone()[0]

    def test_process_and_reopen_index(self):
        resource = self.library.submit("manual.txt", b"FastAPI search indexing")["id"]
        self.assertTrue(self.library.submit("copy.txt", b"FastAPI search indexing")["duplicate"])
        self.assertTrue(self.library.process_one())
        self.library = self.open_library()
        self.assertEqual(self.status(resource), "ready")
        with self.library.connect() as db:
            found = db.execute("SELECT rowid FROM search WHERE search MATCH 'indexing'").fetchone()
        self.assertEqual(found[0], resource)

    def test_startup_requeues_interrupted_claim(self):
        resource = self.library.submit("restart.txt", b"Recover this job")["id"]
        with self.library.connect() as db:
            db.execute("UPDATE resources SET status='processing', attempts=1")
        self.library = self.open_library()
        self.assertEqual(self.status(resource), "queued")
        self.assertTrue(self.library.process_one())
        self.assertEqual(self.status(resource), "ready")

    def test_recovers_from_second_backup_after_two_failures(self):
        resource = self.library.submit("snapshot.txt", b"Restore this file")["id"]
        self.library.backup()
        self.assertTrue(self.library.process_one())
        self.library.backup()
        self.library.db.write_bytes(b"corrupt database")
        (self.root / "backup-1.sqlite3").write_bytes(b"corrupt backup")
        self.library = self.open_library()
        self.assertTrue(self.library.process_one())
        self.assertEqual(self.status(resource), "ready")
        self.assertEqual(len(list(self.root.glob("quarantine-*.sqlite3"))), 1)

    def test_retries_automatically_when_classifier_recovers(self):
        resource = self.library.submit("retry.txt", b"Temporary failure")["id"]
        original = self.library.classifier
        with patch.object(self.library, "classifier", side_effect=OSError("offline")):
            self.assertTrue(self.library.process_one())
        self.assertEqual(self.status(resource), "queued")
        self.assertFalse(self.library.process_one())
        with self.library.connect() as db:
            db.execute("UPDATE resources SET retry_at=0")
        self.assertIs(self.library.classifier, original)
        self.assertTrue(self.library.process_one())
        self.assertEqual(self.status(resource), "ready")

    def test_offline_classifier(self):
        with patch("storage.urlopen", side_effect=OSError("offline")):
            self.assertEqual(categorize("guide.txt", "Python database API"), ("Technology", "Local rules"))

    def test_all_corrupt_copies_are_preserved(self):
        self.library.backup()
        paths = [self.library.db, self.root / "backup-1.sqlite3", self.root / "backup-2.sqlite3"]
        for index, path in enumerate(paths):
            path.write_bytes(f"corrupt copy {index}".encode())
        candidate = Library(self.root)
        self.addCleanup(self.close_log, candidate)
        with self.assertRaisesRegex(RuntimeError, "Database recovery failed"):
            candidate.initialize()
        for index, path in enumerate(paths):
            self.assertEqual(path.read_bytes(), f"corrupt copy {index}".encode())
