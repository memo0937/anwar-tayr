import tempfile
import unittest
from pathlib import Path

from openpyxl import Workbook

from catalog_rescue.web import extract_ai_records


class WebAIIntegrationTests(unittest.TestCase):
    def make_workbook(self, path, rows):
        wb = Workbook()
        ws = wb.active
        for row in rows:
            ws.append(row)
        wb.save(path)
        wb.close()

    def test_extracts_only_allowed_fields(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "sample.xlsx"
            self.make_workbook(path, [
                ["SKU", "اسم المنتج", "السعر", "العلامة التجارية",
                 "Category", "وصف المنتج", "Unit", "Quantity"],
                ["SECRET-SKU", "هاتف تجريبي", 999, "شركة تجريبية",
                 "Phones", "وصف تجريبي", "قطعة", 50],
            ])

            records = extract_ai_records(path)

            self.assertEqual(len(records), 1)
            self.assertEqual(records[0]["product_name"], "هاتف تجريبي")
            self.assertEqual(records[0]["brand"], "شركة تجريبية")
            self.assertEqual(records[0]["category"], "Phones")
            self.assertEqual(records[0]["description"], "وصف تجريبي")
            self.assertEqual(records[0]["unit"], "قطعة")

            forbidden = {"sku", "price", "quantity"}
            self.assertTrue(forbidden.isdisjoint(records[0].keys()))
            self.assertNotIn("SECRET-SKU", str(records))

    def test_skips_blank_rows(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "blank.xlsx"
            self.make_workbook(path, [
                ["اسم المنتج", "السعر"],
                ["", 100],
                ["", ""],
                ["هاتف", 200],
            ])

            records = extract_ai_records(path)
            self.assertEqual(len(records), 1)
            self.assertEqual(records[0]["product_name"], "هاتف")

    def test_limits_extraction_to_50_records(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "many.xlsx"
            rows = [["اسم المنتج"]]
            rows.extend([[f"منتج {i}"] for i in range(75)])
            self.make_workbook(path, rows)

            records = extract_ai_records(path, limit=50)
            self.assertEqual(len(records), 50)


if __name__ == "__main__":
    unittest.main()

from io import BytesIO
from unittest.mock import patch
from fastapi.testclient import TestClient
from catalog_rescue.web import app


class WebUploadIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.inbox = self.root / "inbox"
        self.out = self.root / "output"
        self.inbox.mkdir()
        self.out.mkdir()
        self.patcher1 = patch("catalog_rescue.web.INBOX", self.inbox)
        self.patcher2 = patch("catalog_rescue.web.OUT", self.out)
        self.patcher1.start()
        self.patcher2.start()
        self.client = TestClient(app)

    def tearDown(self):
        self.patcher1.stop()
        self.patcher2.stop()
        self.temp.cleanup()

    def workbook_bytes(self):
        wb = Workbook()
        ws = wb.active
        ws.append(["SKU", "اسم المنتج", "السعر", "Brand"])
        ws.append(["PRIVATE-123", "هاتف تجريبي", 500, "شركة تجريبية"])
        stream = BytesIO()
        wb.save(stream)
        wb.close()
        return stream.getvalue()

    def test_upload_without_consent_does_not_call_ai(self):
        with patch("catalog_rescue.web.analyze_records") as mocked:
            response = self.client.post(
                "/upload",
                files={"file": (
                    "sample.xlsx",
                    self.workbook_bytes(),
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                )}
            )

        self.assertEqual(response.status_code, 200)
        mocked.assert_not_called()
        self.assertIn("not_requested", response.text)
        self.assertEqual(len(list(self.out.glob("*_cleaned_*.xlsx"))), 1)

    def test_upload_with_consent_saves_ai_result(self):
        fake_result = {
            "summary": "تحليل تجريبي",
            "needs_human_review": True,
            "issues": []
        }

        with patch(
            "catalog_rescue.web.analyze_records",
            return_value=fake_result
        ) as mocked:
            response = self.client.post(
                "/upload",
                data={"ai_consent": "yes"},
                files={"file": (
                    "sample.xlsx",
                    self.workbook_bytes(),
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                )}
            )

        self.assertEqual(response.status_code, 200)
        mocked.assert_called_once()
        sent_records = mocked.call_args.args[0]
        self.assertNotIn("sku", str(sent_records).lower())
        self.assertNotIn("PRIVATE-123", str(sent_records))
        self.assertNotIn("500", str(sent_records))

        reports = list(self.out.glob("*_report_*.json"))
        self.assertEqual(len(reports), 1)

        import json
        report = json.loads(reports[0].read_text(encoding="utf-8"))
        self.assertEqual(report["ai_status"], "success")
        self.assertEqual(report["ai_analysis"], fake_result)


if __name__ == "__main__":
    unittest.main()
