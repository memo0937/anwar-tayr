from pathlib import Path
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import HTMLResponse, FileResponse, JSONResponse
from .processor import process_xlsx, extract_pdf_text, extract_image_text, header_map, norm
from .ai_engine import analyze_records
from openpyxl import load_workbook
import json
import uuid
from html import escape

ROOT = Path(__file__).resolve().parent.parent
INBOX, OUT = ROOT / "data" / "inbox", ROOT / "data" / "output"
INBOX.mkdir(parents=True, exist_ok=True)
OUT.mkdir(parents=True, exist_ok=True)
app = FastAPI(title="Catalog Rescue AI", version="0.3.1")
ALLOWED = {".xlsx", ".pdf", ".png", ".jpg", ".jpeg", ".webp"}
MAX_UPLOAD = 15 * 1024 * 1024

PAGE = """<!doctype html><html lang="ar" dir="rtl"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Catalog Rescue AI</title><style>
body{font-family:Arial,sans-serif;background:#f3f5f8;margin:0;color:#182230}.wrap{max-width:760px;margin:28px auto;padding:16px}
.card{background:white;border:1px solid #dce2ea;border-radius:16px;padding:22px;margin:14px 0}
h1{margin-top:0;color:#183b63}.muted{color:#667085}.btn{background:#183b63;color:white;border:0;border-radius:9px;padding:12px 18px;font-size:16px}
input{display:block;margin:16px 0;max-width:100%}a{color:#145da0}
</style><div class="wrap"><div class="card"><h1>Catalog Rescue AI</h1><p>تنظيف أولي وتدقيق كتالوجات التجار — النسخة 0.3.1</p><p class="muted">نسخة تجريبية محلية. لا ترفع ملفات سرية أو بيانات شخصية دون موافقة صاحبها.</p>
<form action="/upload" method="post" enctype="multipart/form-data"><label>اختر ملف Excel أو PDF أو صورة:</label><input type="file" name="file" required accept=".xlsx,.pdf,.png,.jpg,.jpeg,.webp"><label style="display:flex;gap:9px;align-items:flex-start;line-height:1.7"><input type="checkbox" name="ai_consent" value="yes" style="margin-top:5px">أوافق على إرسال أسماء المنتجات والعلامات التجارية والفئات والأوصاف ووحدات القياس لأول 50 سجل إلى خدمة الذكاء الاصطناعي لتحليلها. لن يتم إرسال SKU أو الأسعار أو الكميات.</label><button class="btn">رفع وفحص الملف</button></form></div>
<div class="card"><b>الوظائف الحالية</b><ul><li>Excel: تنظيف المسافات وكشف الأكواد المكررة والاسم والسعر المفقود أو غير الصالح.</li><li>PDF: استخراج النص المضمن، ومحاولة OCR للصفحات المصورة عند تثبيت Tesseract وPoppler.</li><li>الصور: محاولة OCR محلية عند تثبيت Tesseract وبيانات اللغة العربية أو الإنجليزية.</li><li>بوت Telegram اختياري: يمكن تشغيله منفصلاً لاستقبال الملفات ووضعها في طابور مراجعة؛ يحتاج رمزاً وإعداد مشرف.</li></ul><p class="muted">OCR قد يخطئ في الأرقام والأسماء؛ كل النتائج تحتاج مراجعة بشرية.</p></div></div></html>"""



def extract_ai_records(xlsx_path: Path, limit: int = 50):
    """Extract only explicitly allowed product fields for optional AI analysis."""
    wb = load_workbook(xlsx_path, read_only=True, data_only=True)
    records = []

    try:
        ws = wb.active
        header_row = next(ws.iter_rows(min_row=1, max_row=1, values_only=True), ())
        mapping = header_map(list(header_row))

        field_mapping = {
            "name": "product_name",
            "brand": "brand",
            "category": "category",
            "description": "description",
            "unit": "unit",
        }

        selected = {
            source: destination
            for source, destination in field_mapping.items()
            if source in mapping
        }

        if not selected:
            return []

        for row in ws.iter_rows(min_row=2, values_only=True):
            item = {}

            for source, destination in selected.items():
                index = mapping[source]
                value = row[index] if index < len(row) else None

                if value is None:
                    continue

                value = norm(value)
                if value:
                    item[destination] = value[:500]

            if item:
                records.append(item)

            if len(records) >= limit:
                break

        return records
    finally:
        wb.close()


def _save_text_result(text: str, original_name: str, suffix: str):
    out_name = f"{Path(original_name).stem}_{suffix}_{uuid.uuid4().hex[:8]}.txt"
    out_path = OUT / out_name
    out_path.write_text(text or "لم يتم استخراج نص.", encoding="utf-8")
    return out_path


@app.get("/", response_class=HTMLResponse)
def home():
    return PAGE


@app.get("/health")
def health():
    return {"status": "ok", "service": "Catalog Rescue AI", "version": "0.3.1"}


@app.post("/upload")
async def upload(file: UploadFile = File(...), ai_consent: str = Form(default="no")):
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ALLOWED:
        raise HTTPException(400, "نوع الملف غير مدعوم")
    if not file.filename or len(file.filename) > 180:
        raise HTTPException(400, "اسم الملف غير صالح")

    safe = f"{uuid.uuid4().hex}{suffix}"
    dest = INBOX / safe
    size = 0
    try:
        with dest.open("wb") as stream:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_UPLOAD:
                    raise HTTPException(413, "الحد الأقصى 15 ميغابايت")
                stream.write(chunk)

        if suffix == ".xlsx":
            result, output, report = process_xlsx(dest, OUT)

            ai_status = "not_requested"
            ai_message = "تم الفحص المحلي فقط؛ لم يتم إرسال بيانات إلى خدمة خارجية."

            if ai_consent == "yes":
                try:
                    records = extract_ai_records(dest, limit=50)

                    if not records:
                        ai_status = "no_eligible_records"
                        ai_message = "لم يتم العثور على سجلات تحتوي حقولاً مناسبة لتحليل AI."
                    else:
                        analysis = analyze_records(records, consent=True)
                        ai_status = "success"
                        ai_message = f"اكتمل تحليل AI لـ {len(records)} سجلاً. الاقتراحات تحتاج مراجعة بشرية."

                        payload = json.loads(report.read_text(encoding="utf-8"))
                        payload["ai_status"] = ai_status
                        payload["ai_records_sent"] = len(records)
                        payload["ai_analysis"] = analysis
                        report.write_text(
                            json.dumps(payload, ensure_ascii=False, indent=2),
                            encoding="utf-8",
                        )

                except Exception:
                    ai_status = "unavailable"
                    ai_message = "تعذر إكمال تحليل AI. الفحص المحلي وملف Excel الناتج ما زالا متاحين."

                if ai_status != "success":
                    payload = json.loads(report.read_text(encoding="utf-8"))
                    payload["ai_status"] = ai_status
                    payload["ai_records_sent"] = 0
                    payload["ai_analysis"] = None
                    payload["ai_message"] = ai_message
                    report.write_text(
                        json.dumps(payload, ensure_ascii=False, indent=2),
                        encoding="utf-8",
                    )

            else:
                payload = json.loads(report.read_text(encoding="utf-8"))
                payload["ai_status"] = ai_status
                payload["ai_records_sent"] = 0
                payload["ai_analysis"] = None
                report.write_text(
                    json.dumps(payload, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )

            return HTMLResponse(
                f"""<html lang='ar' dir='rtl'><meta charset='utf-8'><body style='font-family:Arial;padding:25px'>
                <h2>اكتمل الفحص الأولي</h2>
                <p>الصفوف المفحوصة: {result['rows_checked']}</p>
                <p>الملاحظات المحلية: {result['issues_count']}</p>
                <h3>تحليل الذكاء الاصطناعي</h3>
                <p>{escape(ai_message)}</p>
                <p>حالة AI: {escape(ai_status)}</p>
                <p><a href='/download/{output.name}'>تنزيل ملف Excel الناتج</a></p>
                <p><a href='/report/{report.name}'>عرض تقرير JSON الكامل</a></p>
                <p>{escape(str(result['note']))}</p>
                <a href='/'>عودة</a></body></html>"""
            )

        if suffix == ".pdf":
            result = extract_pdf_text(dest)
            output = _save_text_result(result["text"], file.filename, "pdf_text")
            return {
                "type": "pdf",
                "ocr_used": result["ocr_used"],
                "pages_processed": result["pages_processed"],
                "characters_extracted": len(result["text"]),
                "download": f"/download/{output.name}",
                "note": result["note"],
            }

        result = extract_image_text(dest)
        output = _save_text_result(result["text"], file.filename, "image_text")
        return {
            "type": "image",
            "ocr_used": result["ocr_used"],
            "language": result["language"],
            "download": f"/download/{output.name}",
            "note": result["note"],
        }
    except HTTPException:
        dest.unlink(missing_ok=True)
        raise
    except Exception as exc:
        dest.unlink(missing_ok=True)
        raise HTTPException(400, "تعذر معالجة الملف. تحقق من سلامة الملف ونوعه وحجمه.")
    finally:
        await file.close()


@app.get("/download/{name}")
def download(name: str):
    p = (OUT / name).resolve()
    if p.parent != OUT.resolve() or not p.is_file():
        raise HTTPException(404, "الملف غير موجود")
    return FileResponse(p, filename=p.name)


@app.get("/report/{name}")
def report(name: str):
    p = (OUT / name).resolve()
    if p.parent != OUT.resolve() or not p.is_file():
        raise HTTPException(404, "التقرير غير موجود")
    return JSONResponse(json.loads(p.read_text(encoding="utf-8")))
