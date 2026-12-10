import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from core import db

class CoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "test.sqlite3"
        self.patch = patch.object(db, "DB_PATH", self.path)
        self.patch.start()
        db.init_db()

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def test_seed_projects(self):
        codes = {p["code"] for p in db.list_projects()}
        self.assertIn("CATALOG_RESCUE", codes)
        self.assertIn("TAYR_ASSISTANT", codes)

    def test_create_and_list_task(self):
        task_id = db.add_task("اختبار النظام", "CATALOG_RESCUE")
        self.assertGreater(task_id, 0)
        self.assertEqual(db.list_tasks()[0]["title"], "اختبار النظام")

    def test_empty_task_rejected(self):
        with self.assertRaises(ValueError):
            db.add_task("   ")

if __name__ == "__main__":
    unittest.main()
