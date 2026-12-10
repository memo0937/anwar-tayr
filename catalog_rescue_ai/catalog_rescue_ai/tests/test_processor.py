
import unittest, tempfile
from pathlib import Path
from openpyxl import Workbook, load_workbook
from catalog_rescue.processor import process_xlsx

class ProcessorTests(unittest.TestCase):
    def test_detects_issues_and_preserves_values(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); src = root/"sample.xlsx"; out = root/"out"
            wb = Workbook(); ws = wb.active
            ws.append(["SKU", "اسم المنتج", "السعر"])
            ws.append(["A1", " منتج أول ", 100])
            ws.append(["A1", "", "abc"])
            ws.append(["A3", "منتج ثالث", -5])
            wb.save(src)
            result, output, report = process_xlsx(src, out)
            self.assertEqual(result["rows_checked"], 3)
            types = {x["type"] for x in result["issues"]}
            self.assertTrue({"duplicate_sku","missing_name","invalid_price","negative_price"}.issubset(types))
            cleaned = load_workbook(output).active
            self.assertEqual(cleaned["C2"].value, 100)
            self.assertEqual(cleaned["C4"].value, -5)
            self.assertTrue(report.exists())

if __name__ == "__main__":
    unittest.main()

class AIColumnMappingTests(unittest.TestCase):
    def test_recognizes_arabic_and_english_ai_columns(self):
        from catalog_rescue.processor import header_map

        mapping = header_map([
            "SKU",
            "اسم المنتج",
            "السعر",
            "العلامة التجارية",
            "Category",
            "وصف المنتج",
            "Unit"
        ])

        self.assertEqual(mapping["sku"], 0)
        self.assertEqual(mapping["name"], 1)
        self.assertEqual(mapping["price"], 2)
        self.assertEqual(mapping["brand"], 3)
        self.assertEqual(mapping["category"], 4)
        self.assertEqual(mapping["description"], 5)
        self.assertEqual(mapping["unit"], 6)
