import tempfile
import unittest
from pathlib import Path
from openpyxl import Workbook
from PIL import Image
from pypdf import PdfWriter
from catalog_rescue.processor import validate_xlsx, validate_pdf, validate_image, MAX_PDF_PAGES


class ValidationTests(unittest.TestCase):
    def test_rejects_text_file_disguised_as_xlsx(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "fake.xlsx"
            p.write_text("not an xlsx", encoding="utf-8")
            with self.assertRaises(ValueError):
                validate_xlsx(p)

    def test_accepts_real_xlsx(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "real.xlsx"
            wb = Workbook(); wb.active.append(["SKU", "Name", "Price"]); wb.save(p)
            validate_xlsx(p)

    def test_rejects_text_file_disguised_as_image(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "fake.png"
            p.write_text("not an image", encoding="utf-8")
            with self.assertRaises(ValueError):
                validate_image(p)

    def test_accepts_real_image(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "real.png"
            Image.new("RGB", (20, 20), "white").save(p)
            self.assertEqual(validate_image(p)["format"], "PNG")


    def test_rejects_mismatched_image_extension(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "wrong.png"
            Image.new("RGB", (20, 20), "white").save(p, format="JPEG")
            with self.assertRaises(ValueError):
                validate_image(p)

    def test_rejects_fake_pdf(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "fake.pdf"
            p.write_text("not a pdf", encoding="utf-8")
            with self.assertRaises(ValueError):
                validate_pdf(p)

    def test_rejects_pdf_over_page_limit(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "many.pdf"
            writer = PdfWriter()
            for _ in range(MAX_PDF_PAGES + 1):
                writer.add_blank_page(width=72, height=72)
            with p.open("wb") as stream:
                writer.write(stream)
            with self.assertRaises(ValueError):
                validate_pdf(p)


if __name__ == "__main__":
    unittest.main()
