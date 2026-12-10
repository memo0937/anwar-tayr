from pathlib import Path
from openpyxl import load_workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from pypdf import PdfReader
from PIL import Image
import datetime
import json
import re
import shutil
import subprocess
import tempfile
import uuid
import zipfile
import warnings

ALIASES = {
    "sku": ["sku", "code", "product code", "item code", "كود", "رمز", "رقم المنتج", "باركود"],
    "name": ["name", "product", "product name", "title", "اسم", "اسم المنتج", "المنتج"],
    "price": ["price", "السعر", "ثمن", "سعر"],
    "brand": ["brand", "manufacturer", "make", "الماركة", "العلامة التجارية", "الشركة المصنعة"],
    "category": ["category", "type", "product category", "الفئة", "التصنيف", "نوع المنتج"],
    "description": ["description", "details", "product description", "الوصف", "تفاصيل المنتج", "وصف المنتج"],
    "unit": ["unit", "uom", "measurement unit", "الوحدة", "وحدة القياس"],
}

MAX_OCR_IMAGE_SIDE = 2200
MAX_OCR_PDF_PAGES = 10
MAX_PDF_PAGES = 100
MAX_SOURCE_BYTES = 15 * 1024 * 1024
MAX_XLSX_UNCOMPRESSED = 100 * 1024 * 1024
MAX_XLSX_MEMBERS = 5000
MAX_IMAGE_PIXELS = 40_000_000


def _check_source_size(src: Path):
    src = Path(src)
    if not src.is_file():
        raise ValueError("الملف غير موجود")
    size = src.stat().st_size
    if size <= 0:
        raise ValueError("الملف فارغ")
    if size > MAX_SOURCE_BYTES:
        raise ValueError("حجم الملف يتجاوز 15 ميغابايت")
    return size


def validate_xlsx(src: Path):
    _check_source_size(src)
    if not zipfile.is_zipfile(src):
        raise ValueError("الملف ليس ملف XLSX صالحاً")
    try:
        with zipfile.ZipFile(src) as archive:
            items = archive.infolist()
            if len(items) > MAX_XLSX_MEMBERS:
                raise ValueError("ملف Excel يحتوي عدداً غير مسموح من المكونات")
            names = {item.filename for item in items}
            if "[Content_Types].xml" not in names or "xl/workbook.xml" not in names:
                raise ValueError("بنية ملف XLSX غير مكتملة")
            total = 0
            for item in items:
                if item.flag_bits & 0x1:
                    raise ValueError("ملفات Excel المشفرة غير مدعومة")
                total += item.file_size
                if item.file_size > MAX_XLSX_UNCOMPRESSED:
                    raise ValueError("أحد مكونات ملف Excel أكبر من الحد المسموح")
                if item.compress_size and item.file_size / item.compress_size > 1000:
                    raise ValueError("نسبة ضغط ملف Excel غير آمنة")
            if total > MAX_XLSX_UNCOMPRESSED:
                raise ValueError("الحجم الداخلي لملف Excel يتجاوز 100 ميغابايت")
    except zipfile.BadZipFile as exc:
        raise ValueError("ملف XLSX تالف") from exc


def validate_pdf(src: Path):
    _check_source_size(src)
    with Path(src).open("rb") as stream:
        if stream.read(5) != b"%PDF-":
            raise ValueError("الملف لا يحمل ترويسة PDF صحيحة")
    reader = PdfReader(str(src), strict=False)
    if reader.is_encrypted:
        raise ValueError("ملفات PDF المحمية بكلمة مرور غير مدعومة")
    page_count = len(reader.pages)
    if page_count > MAX_PDF_PAGES:
        raise ValueError(f"ملف PDF يتجاوز حد النسخة التجريبية: {MAX_PDF_PAGES} صفحة")
    return reader


def validate_image(src: Path):
    _check_source_size(src)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(src) as image:
                expected = {".png": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG", ".webp": "WEBP"}.get(Path(src).suffix.lower())
                if image.format not in {"PNG", "JPEG", "WEBP"} or image.format != expected:
                    raise ValueError("امتداد الصورة لا يطابق محتواها أو صيغتها غير مدعومة")
                width, height = image.size
                if width <= 0 or height <= 0 or width * height > MAX_IMAGE_PIXELS:
                    raise ValueError("أبعاد الصورة تتجاوز حد النسخة التجريبية")
                image.verify()
                return {"format": image.format, "width": width, "height": height}
    except (Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise ValueError("الصورة تتجاوز حد الأمان للحجم المفكوك") from exc
    except (OSError, SyntaxError) as exc:
        raise ValueError("ملف الصورة تالف أو غير صالح") from exc


def norm(v):
    if v is None:
        return ""
    return re.sub(r"\s+", " ", str(v)).strip()


def header_map(headers):
    result = {}
    for idx, h in enumerate(headers):
        s = norm(h).lower()
        for key, aliases in ALIASES.items():
            if s in aliases and key not in result:
                result[key] = idx
    return result


def process_xlsx(src: Path, outdir: Path):
    validate_xlsx(src)
    wb = load_workbook(src)
    ws = wb.active
    if ws.max_row < 1:
        raise ValueError("ملف Excel فارغ")
    if ws.max_row > 20001 or ws.max_column > 200:
        raise ValueError("الملف يتجاوز حدود النسخة التجريبية: 20,000 صف و200 عمود")

    headers = [norm(c.value) for c in ws[1]]
    mapping = header_map(headers)
    if not headers or not any(headers):
        raise ValueError("الصف الأول يجب أن يحتوي أسماء الأعمدة")

    issues, seen, checked = [], set(), 0
    for rownum in range(2, ws.max_row + 1):
        vals = [ws.cell(rownum, c).value for c in range(1, ws.max_column + 1)]
        vals = [norm(v) if isinstance(v, str) else v for v in vals]
        if not any(norm(v) for v in vals):
            continue
        checked += 1

        if "name" in mapping and not norm(vals[mapping["name"]]):
            issues.append({"row": rownum, "type": "missing_name", "detail": "اسم المنتج فارغ"})

        if "price" in mapping:
            raw = vals[mapping["price"]]
            if raw in (None, ""):
                issues.append({"row": rownum, "type": "missing_price", "detail": "السعر فارغ"})
            else:
                try:
                    price = float(str(raw).replace(",", "").replace("،", ""))
                    if price < 0:
                        issues.append({"row": rownum, "type": "negative_price", "detail": "السعر سالب"})
                except Exception:
                    issues.append({"row": rownum, "type": "invalid_price", "detail": f"السعر غير رقمي: {raw}"})

        if "sku" in mapping:
            sku = norm(vals[mapping["sku"]]).lower()
            if sku:
                if sku in seen:
                    issues.append({"row": rownum, "type": "duplicate_sku", "detail": f"كود مكرر: {sku}"})
                seen.add(sku)

        # Whitespace-only cleanup. Commercial values remain unchanged.
        for col, value in enumerate(vals, 1):
            if isinstance(value, str):
                ws.cell(rownum, col).value = value.strip()

    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="244062")

    for col in range(1, ws.max_column + 1):
        letter = get_column_letter(col)
        maxlen = max(
            [len(norm(ws.cell(r, col).value)) for r in range(1, min(ws.max_row, 300) + 1)] or [10]
        )
        ws.column_dimensions[letter].width = min(max(maxlen + 2, 12), 42)

    job = uuid.uuid4().hex[:10]
    outdir.mkdir(parents=True, exist_ok=True)
    output = outdir / f"{src.stem}_cleaned_{job}.xlsx"
    report = outdir / f"{src.stem}_report_{job}.json"
    wb.save(output)
    wb.close()
    payload = {
        "job_id": job,
        "source": src.name,
        "output": output.name,
        "rows_checked": checked,
        "issues_count": len(issues),
        "issues": issues,
        "created_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "note": "لم يتم تغيير الأسعار أو أكواد المنتجات؛ التنظيف شكلي والتقرير يحتاج مراجعة بشرية.",
    }
    report.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return payload, output, report


def _tesseract_languages():
    if not shutil.which("tesseract"):
        return None, "محرك Tesseract غير مثبت؛ OCR غير متاح."
    try:
        run = subprocess.run(
            ["tesseract", "--list-langs"], capture_output=True, text=True, timeout=10, check=False
        )
        langs = set((run.stdout or "").split())
    except Exception:
        return None, "تعذر التحقق من لغات Tesseract المثبتة."
    has_ara, has_eng = "ara" in langs, "eng" in langs
    if has_ara and has_eng:
        return "ara+eng", None
    if has_ara:
        return "ara", "الإنجليزية غير مثبتة؛ سيُستخدم OCR العربي فقط."
    if has_eng:
        return "eng", "العربية غير مثبتة؛ سيُستخدم OCR الإنجليزي فقط."
    return None, "لا توجد بيانات لغة ara أو eng في Tesseract."


def _run_tesseract(image_path: Path, lang: str):
    result = subprocess.run(
        ["tesseract", str(image_path), "stdout", "-l", lang, "--psm", "6"],
        capture_output=True,
        text=True,
        timeout=45,
        check=False,
    )
    if result.returncode != 0:
        detail = (result.stderr or "").strip()[-500:]
        raise RuntimeError(detail or "فشل Tesseract في قراءة الصورة")
    return (result.stdout or "").strip()


def _prepare_image(src: Path, destination: Path):
    Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS
    with Image.open(src) as original:
        original.verify()
    with Image.open(src) as original:
        image = original.convert("RGB")
        image.thumbnail((MAX_OCR_IMAGE_SIDE, MAX_OCR_IMAGE_SIDE))
        image.save(destination, format="PNG", optimize=True)


def extract_image_text(src: Path):
    image_info = validate_image(src)

    lang, warning = _tesseract_languages()
    if not lang:
        return {
            "text": "",
            "ocr_used": False,
            "language": None,
            "image": image_info,
            "note": warning,
        }

    try:
        with tempfile.TemporaryDirectory(prefix="catalog_ocr_") as temp:
            prepared = Path(temp) / "image.png"
            _prepare_image(src, prepared)
            text = _run_tesseract(prepared, lang)
    except Exception as exc:
        return {
            "text": "",
            "ocr_used": False,
            "language": lang,
            "image": image_info,
            "note": f"تعذر تنفيذ OCR: {exc}",
        }

    note = warning or "تم استخراج النص محلياً؛ راجع الأسماء والأرقام يدوياً لأن OCR قد يخطئ."
    if not text:
        note = "لم يعثر OCR على نص واضح؛ قد تكون الصورة منخفضة الجودة أو بلا نص مطبوع."
    return {"text": text, "ocr_used": True, "language": lang, "image": image_info, "note": note}


def extract_pdf_text(src: Path):
    reader = validate_pdf(src)
    embedded_pages = []
    needs_ocr = []
    for i, page in enumerate(reader.pages, 1):
        page_text = (page.extract_text() or "").strip()
        embedded_pages.append(page_text)
        if len(re.sub(r"\s", "", page_text)) < 30:
            needs_ocr.append(i)

    if not needs_ocr:
        text = "\n".join(f"--- الصفحة {i} ---\n{page_text}" for i, page_text in enumerate(embedded_pages, 1))
        return {
            "text": text.strip(),
            "ocr_used": False,
            "pages_processed": len(reader.pages),
            "note": "تم استخراج النص المضمن من جميع الصفحات. راجع النتيجة يدوياً.",
        }

    lang, warning = _tesseract_languages()
    if not lang:
        text = "\n".join(f"--- الصفحة {i} ---\n{page_text}" for i, page_text in enumerate(embedded_pages, 1))
        return {
            "text": text.strip(),
            "ocr_used": False,
            "pages_processed": 0,
            "note": f"بعض الصفحات لا تحتوي نصاً مضمنًا كافياً. {warning}",
        }
    if not shutil.which("pdftoppm"):
        text = "\n".join(f"--- الصفحة {i} ---\n{page_text}" for i, page_text in enumerate(embedded_pages, 1))
        return {
            "text": text.strip(),
            "ocr_used": False,
            "pages_processed": 0,
            "note": "بعض الصفحات لا تحتوي نصاً مضمنًا كافياً، وأداة pdftoppm غير مثبتة لتحويلها إلى صور.",
        }

    page_limit = min(len(reader.pages), MAX_OCR_PDF_PAGES)
    ocr_targets = {page_no for page_no in needs_ocr if page_no <= page_limit}
    ocr_by_page = {}
    try:
        with tempfile.TemporaryDirectory(prefix="catalog_pdf_ocr_") as temp:
            prefix = str(Path(temp) / "page")
            render = subprocess.run(
                [
                    "pdftoppm", "-f", "1", "-l", str(page_limit), "-r", "150", "-png",
                    str(src), prefix,
                ],
                capture_output=True,
                text=True,
                timeout=90,
                check=False,
            )
            if render.returncode != 0:
                raise RuntimeError((render.stderr or "فشل تحويل صفحات PDF").strip()[-500:])
            page_images = sorted(Path(temp).glob("page-*.png"))
            for page_no, page_image in enumerate(page_images, 1):
                if page_no in ocr_targets:
                    ocr_by_page[page_no] = _run_tesseract(page_image, lang)
    except Exception as exc:
        text = "\n".join(f"--- الصفحة {i} ---\n{page_text}" for i, page_text in enumerate(embedded_pages, 1))
        return {
            "text": text.strip(),
            "ocr_used": False,
            "pages_processed": 0,
            "note": f"تعذر OCR لملف PDF: {exc}",
        }

    sections = []
    for page_no, page_text in enumerate(embedded_pages, 1):
        if page_no in ocr_by_page:
            chosen = ocr_by_page[page_no] or page_text
            label = "OCR" if ocr_by_page[page_no] else "نص مضمن"
        else:
            chosen = page_text
            label = "نص مضمن"
        sections.append(f"--- الصفحة {page_no} ({label}) ---\n{chosen}")

    text = "\n".join(sections).strip()
    skipped = [page_no for page_no in needs_ocr if page_no > page_limit]
    if skipped:
        note = f"تم OCR للصفحات التي تحتاجه ضمن أول {page_limit} صفحات فقط؛ بقيت صفحات غير مفحوصة OCR بسبب حد الهاتف."
    else:
        note = "تم OCR للصفحات التي لا تحتوي نصاً مضمناً كافياً؛ راجع الأسماء والأرقام يدوياً."
    if warning:
        note += " " + warning
    if not text:
        note = "لم يتم استخراج نص واضح من الملف؛ قد تكون جودة المسح منخفضة."
    return {
        "text": text,
        "ocr_used": bool(ocr_by_page),
        "pages_processed": len(ocr_by_page),
        "note": note,
    }


def extract_image_note(src: Path):
    result = extract_image_text(src)
    return result["note"]
