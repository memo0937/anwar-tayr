"""Telegram intake bot. Results are held for explicit admin review before delivery."""
from __future__ import annotations

import os
import re
import uuid
from pathlib import Path

from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters

from .queue_store import (
    ROOT, DEFAULT_DB, DEFAULT_OUT, add_job, get_job, has_consent,
    init_db, list_pending, process_file, purge_job, purge_user_data, record_consent, set_status,
)

MAX_UPLOAD = 15 * 1024 * 1024
ALLOWED = {".xlsx", ".pdf", ".png", ".jpg", ".jpeg", ".webp"}
INBOX = ROOT / "data" / "inbox"
INBOX.mkdir(parents=True, exist_ok=True)


def admin_ids():
    raw = os.environ.get("BOT_ADMIN_IDS", "")
    return {int(x.strip()) for x in raw.split(",") if x.strip().isdigit()}


def is_admin(update: Update) -> bool:
    return bool(update.effective_user and update.effective_user.id in admin_ids())


def safe_original_name(name: str) -> str:
    base = Path(name or "upload").name
    base = re.sub(r"[^\w.\-\u0600-\u06FF ]+", "_", base).strip(" .")
    if not base or len(base) > 120:
        base = "upload"
    return base


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(
        "مرحباً بك في Catalog Rescue AI.\n"
        "هذا بوت تجريبي: الملفات تُحفظ محلياً على الهاتف الذي يشغّل البوت، "
        "ولا ترسل بيانات شخصية أو سرية أو ملفات عميل دون إذن واضح.\n\n"
        "بعد قراءة التنبيه أرسل /consent للموافقة على المعالجة المحلية، أو /id لمعرفة رقم حسابك.\n"
        "يمكنك استخدام /forget لحذف ملفاتك المحلية وإلغاء موافقتك.\n"
        "كل نتيجة تبقى قيد المراجعة البشرية ولا تُرسل تلقائياً."
    )


async def consent(update: Update, context: ContextTypes.DEFAULT_TYPE):
    record_consent(update.effective_user.id)
    await update.effective_message.reply_text(
        "تم تسجيل موافقتك على معالجة الملف محلياً في هذا الهاتف. "
        "لا ترسل ملفات حساسة أو تخص طرفاً آخر دون إذن صاحبها."
    )


async def myid(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(
        f"Telegram user ID: {update.effective_user.id}\n"
        "لإدارة البوت على هاتفك، أضف هذا الرقم إلى BOT_ADMIN_IDS عند تشغيله."
    )


async def forget(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    removed = purge_user_data(user.id)
    await update.effective_message.reply_text(
        f"تم تنفيذ طلب حذف بياناتك المحلية: حُذفت ملفات {removed} طلب/طلبات إن كانت موجودة، وأزيلت موافقتك. "
        "لن تُقبل ملفات جديدة حتى ترسل /consent مجدداً."
    )


async def queue(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update):
        await update.effective_message.reply_text("هذا الأمر مخصص للمشرف.")
        return
    jobs = list_pending()
    if not jobs:
        await update.effective_message.reply_text("لا توجد طلبات تنتظر المراجعة.")
        return
    lines = ["الطلبات المنتظرة:"]
    for job in jobs:
        lines.append(
            f"{job['job_id']} | {job['original_name']} | "
            f"ملاحظات: {job['issues_count']} | صفوف: {job['rows_checked']}"
        )
    lines.append("استخدم /review JOB_ID لإرسال نسخة المراجعة إليك.")
    await update.effective_message.reply_text("\n".join(lines))


async def review(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update):
        await update.effective_message.reply_text("هذا الأمر مخصص للمشرف.")
        return
    if not context.args:
        await update.effective_message.reply_text("الاستخدام: /review JOB_ID")
        return
    job = get_job(context.args[0])
    if not job or job["status"] != "pending_review":
        await update.effective_message.reply_text("الطلب غير موجود أو لم يعد قيد المراجعة.")
        return
    for key, caption in (("output_path", "ملف الناتج للمراجعة البشرية"), ("report_path", "تقرير الفحص")):
        path = Path(job[key])
        if path.is_file():
            with path.open("rb") as stream:
                await update.effective_message.reply_document(stream, filename=path.name, caption=caption)
        else:
            await update.effective_message.reply_text(f"الملف غير موجود: {path.name}")
    await update.effective_message.reply_text(
        f"الطلب {job['job_id']} ما زال قيد المراجعة. بعد فحص الناتج استخدم /approve {job['job_id']} للتسليم، أو /reject {job['job_id']} للرفض."
    )


async def approve(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update):
        await update.effective_message.reply_text("هذا الأمر مخصص للمشرف.")
        return
    if not context.args:
        await update.effective_message.reply_text("الاستخدام: /approve JOB_ID")
        return
    job = get_job(context.args[0])
    if not job or job["status"] != "pending_review":
        await update.effective_message.reply_text("الطلب غير موجود أو لم يعد قيد المراجعة.")
        return
    output = Path(job["output_path"])
    report = Path(job["report_path"])
    if not output.is_file() or not report.is_file():
        await update.effective_message.reply_text("تعذر التسليم: ملف الناتج أو التقرير غير موجود.")
        return
    try:
        with output.open("rb") as stream:
            await context.bot.send_document(
                chat_id=job["chat_id"], document=stream, filename=output.name,
                caption=f"نتيجة الطلب {job['job_id']} — راجعها قبل اعتماد أي بيانات تجارية."
            )
        with report.open("rb") as stream:
            await context.bot.send_document(chat_id=job["chat_id"], document=stream, filename=report.name)
    except Exception as exc:
        await update.effective_message.reply_text(f"لم يكتمل الإرسال؛ بقي الطلب قيد المراجعة. السبب: {str(exc)[:250]}")
        return
    if set_status(job["job_id"], "approved"):
        await update.effective_message.reply_text(f"تم تسليم ملفات الطلب {job['job_id']} بعد أمر الموافقة.")
    else:
        await update.effective_message.reply_text("أُرسلت الملفات، لكن تعذر تحديث الحالة؛ راجع سجل الطلب.")


async def reject(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update):
        await update.effective_message.reply_text("هذا الأمر مخصص للمشرف.")
        return
    if not context.args:
        await update.effective_message.reply_text("الاستخدام: /reject JOB_ID")
        return
    job = get_job(context.args[0])
    if not job or job["status"] != "pending_review":
        await update.effective_message.reply_text("الطلب غير موجود أو لم يعد قيد المراجعة.")
        return
    try:
        await context.bot.send_message(
            chat_id=job["chat_id"],
            text=f"تعذر اعتماد نتيجة الطلب {job['job_id']}. لم يتم اعتماد الملف أو بياناته."
        )
    except Exception as exc:
        await update.effective_message.reply_text(f"تعذر إشعار صاحب الطلب: {str(exc)[:200]}")
        return
    set_status(job["job_id"], "rejected")
    await update.effective_message.reply_text(f"تم رفض الطلب {job['job_id']}.")


async def purge(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update):
        await update.effective_message.reply_text("هذا الأمر مخصص للمشرف.")
        return
    if not context.args:
        await update.effective_message.reply_text("الاستخدام: /purge JOB_ID — يحذف ملفات الطلب المحلية.")
        return
    if purge_job(context.args[0]):
        await update.effective_message.reply_text("حُذفت ملفات الطلب المحلية وأُغلقت سجلاته.")
    else:
        await update.effective_message.reply_text("الطلب غير موجود.")


async def receive(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    user = update.effective_user
    if update.effective_chat.type != "private":
        await msg.reply_text("لخصوصية الملفات، أرسل الملفات إلى محادثة خاصة مع البوت فقط.")
        return
    if not has_consent(user.id):
        await msg.reply_text("قبل إرسال ملف، اقرأ التنبيه في /start ثم أرسل /consent.")
        return
    if not admin_ids():
        await msg.reply_text("البوت في وضع الإعداد الآمن. اضبط BOT_ADMIN_IDS أولاً؛ استخدم /id لمعرفة رقمك.")
        return

    doc = msg.document
    if doc:
        original_name = safe_original_name(doc.file_name or "upload")
        file_id = doc.file_id
        size = doc.file_size or 0
        suffix = Path(original_name).suffix.lower()
    elif msg.photo:
        photo = msg.photo[-1]
        original_name = f"telegram_photo_{photo.file_unique_id}.jpg"
        file_id = photo.file_id
        size = photo.file_size or 0
        suffix = ".jpg"
    else:
        return

    if suffix not in ALLOWED:
        await msg.reply_text("الأنواع المدعومة: XLSX وPDF وPNG وJPG وWEBP.")
        return
    if size and size > MAX_UPLOAD:
        await msg.reply_text("حجم الملف أكبر من 15 ميغابايت.")
        return

    job_hint = uuid.uuid4().hex[:10]
    saved_name = f"{job_hint}{suffix}"
    dest = INBOX / saved_name
    try:
        tg_file = await context.bot.get_file(file_id)
        await tg_file.download_to_drive(custom_path=str(dest))
        if dest.stat().st_size > MAX_UPLOAD:
            dest.unlink(missing_ok=True)
            await msg.reply_text("حجم الملف بعد التنزيل تجاوز 15 ميغابايت.")
            return
        processed = process_file(dest, original_name, DEFAULT_OUT)
        job_id = add_job(user.id, update.effective_chat.id, original_name, str(dest), processed)
    except Exception as exc:
        dest.unlink(missing_ok=True)
        await msg.reply_text(f"تعذر فحص الملف: {str(exc)[:300]}")
        return

    await msg.reply_text(
        f"استلمنا الملف وأُنجز الفحص الأولي. رقم الطلب: {job_id}\n"
        f"الصفوف المفحوصة: {processed['rows_checked']}\n"
        f"الملاحظات المكتشفة: {processed['issues_count']}\n"
        "الحالة: بانتظار مراجعة بشرية. لن تُرسل النتيجة النهائية تلقائياً."
    )
    for admin_id in admin_ids():
        try:
            await context.bot.send_message(
                chat_id=admin_id,
                text=f"طلب جديد {job_id}: {original_name}. استخدم /queue ثم /review {job_id}."
            )
        except Exception:
            pass


def main():
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        raise SystemExit("TELEGRAM_BOT_TOKEN غير مضبوط. شغّل bash run_bot.sh")
    init_db()
    app = Application.builder().token(token).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("consent", consent))
    app.add_handler(CommandHandler("forget", forget))
    app.add_handler(CommandHandler("id", myid))
    app.add_handler(CommandHandler("queue", queue))
    app.add_handler(CommandHandler("review", review))
    app.add_handler(CommandHandler("approve", approve))
    app.add_handler(CommandHandler("reject", reject))
    app.add_handler(CommandHandler("purge", purge))
    app.add_handler(MessageHandler(filters.Document.ALL | filters.PHOTO, receive))
    app.run_polling(drop_pending_updates=False)


if __name__ == "__main__":
    main()
