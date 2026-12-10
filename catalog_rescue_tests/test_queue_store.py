import tempfile
import unittest
from pathlib import Path
from PIL import Image
from pypdf import PdfWriter

from catalog_rescue.queue_store import (
    add_job, get_job, has_consent, init_db, list_pending,
    purge_job, purge_user_data, record_consent, set_status, process_file,
)


class QueueStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.db = self.root / "test.sqlite3"
        init_db(self.db)

    def tearDown(self):
        self.temp.cleanup()

    def test_consent_roundtrip(self):
        self.assertFalse(has_consent(123, self.db))
        record_consent(123, self.db)
        self.assertTrue(has_consent(123, self.db))

    def test_job_review_state(self):
        src = self.root / "input.xlsx"
        out = self.root / "out.xlsx"
        rep = self.root / "report.json"
        for p in (src, out, rep):
            p.write_text("x", encoding="utf-8")
        processed = {
            "job_id": "abc123def0", "output_path": str(out),
            "report_path": str(rep), "rows_checked": 5,
            "issues_count": 2, "note": "review",
        }
        job_id = add_job(1, 2, "catalog.xlsx", str(src), processed, self.db)
        self.assertEqual(job_id, "abc123def0")
        self.assertEqual(len(list_pending(db_path=self.db)), 1)
        self.assertEqual(get_job(job_id, self.db)["status"], "pending_review")
        self.assertTrue(set_status(job_id, "approved", self.db))
        self.assertFalse(set_status(job_id, "rejected", self.db))
        self.assertEqual(len(list_pending(db_path=self.db)), 0)


    def test_process_sample_xlsx_creates_review_artifacts(self):
        sample = Path(__file__).resolve().parents[1] / "sample_catalog.xlsx"
        outdir = self.root / "processed"
        result = process_file(sample, "sample_catalog.xlsx", outdir)
        self.assertTrue(Path(result["output_path"]).is_file())
        self.assertTrue(Path(result["report_path"]).is_file())
        self.assertGreaterEqual(result["rows_checked"], 1)


    def test_process_pdf_and_image_create_artifacts(self):
        pdf = self.root / "scan.pdf"
        writer = PdfWriter()
        writer.add_blank_page(width=72, height=72)
        with pdf.open("wb") as stream:
            writer.write(stream)
        image = self.root / "scan.png"
        Image.new("RGB", (24, 24), "white").save(image)
        outdir = self.root / "text_outputs"
        for src in (pdf, image):
            result = process_file(src, src.name, outdir)
            self.assertTrue(Path(result["output_path"]).is_file())
            self.assertTrue(Path(result["report_path"]).is_file())


    def test_user_data_deletion_removes_files_and_consent(self):
        src = self.root / "source.bin"
        out = self.root / "output.bin"
        rep = self.root / "report.bin"
        for path in (src, out, rep):
            path.write_bytes(b"x")
        record_consent(44, self.db)
        processed = {
            "job_id": "forget12345", "output_path": str(out),
            "report_path": str(rep), "rows_checked": 0,
            "issues_count": 0, "note": "",
        }
        add_job(44, 99, "catalog.xlsx", str(src), processed, self.db)
        self.assertEqual(purge_user_data(44, self.db), 1)
        self.assertFalse(has_consent(44, self.db))
        self.assertTrue(all(not path.exists() for path in (src, out, rep)))

    def test_purge_removes_artifacts(self):
        paths = [self.root / name for name in ("src", "out", "report")]
        for p in paths:
            p.write_text("x", encoding="utf-8")
        processed = {
            "job_id": "purge12345", "output_path": str(paths[1]),
            "report_path": str(paths[2]), "rows_checked": 0,
            "issues_count": 0, "note": "",
        }
        add_job(7, 8, "x.pdf", str(paths[0]), processed, self.db)
        self.assertTrue(purge_job("purge12345", self.db))
        self.assertTrue(all(not p.exists() for p in paths))
        self.assertEqual(get_job("purge12345", self.db)["status"], "deleted")


if __name__ == "__main__":
    unittest.main()
