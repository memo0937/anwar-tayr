import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from catalog_rescue.processor import extract_image_text


class OCRFallbackTests(unittest.TestCase):
    def test_image_returns_clear_note_when_tesseract_missing(self):
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "image.png"
            Image.new("RGB", (40, 40), "white").save(src)
            with patch("catalog_rescue.processor.shutil.which", return_value=None):
                result = extract_image_text(src)
            self.assertFalse(result["ocr_used"])
            self.assertIn("Tesseract", result["note"])
            self.assertEqual(result["text"], "")


if __name__ == "__main__":
    unittest.main()
