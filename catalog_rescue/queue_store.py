"""SQLite-backed intake and human-review queue for Catalog Rescue AI."""
from __future__ import annotations

from pathlib import Path
from datetime import datetime, timezone
import json
import sqlite3
import uuid
from contextlib import contextmanager

from .processor import process_xlsx, extract_pdf_text, extract_image_text

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = ROOT / "data" / "jobs.sqlite3"
DEFAULT_OUT = ROOT / "data" / "output"


@contextmanager
def _connect(db_path: Path | str = DEFAULT_DB):
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Path | str = DEFAULT_DB):
    with _connect(db_path) as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS consents (
            user_id INTEGER PRIMARY KEY,
            accepted_at TEXT NOT NULL
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS jobs (
            job_id TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL,
            chat_id INTEGER NOT NULL,
            original_name TEXT NOT NULL,
            source_path TEXT NOT NULL,
            output_path TEXT NOT NULL,
            report_path TEXT NOT NULL,
            status TEXT NOT NULL,
            rows_checked INTEGER NOT NULL DEFAULT 0,
            issues_count INTEGER NOT NULL DEFAULT 0,
            note TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        )""")


def record_consent(user_id: int, db_path: Path | str = DEFAULT_DB):
    with _connect(db_path) as conn:
        conn.execute(
            "INSERT OR REPLACE INTO consents(user_id, accepted_at) VALUES(?, ?)",
            (int(user_id), datetime.now(timezone.utc).isoformat(timespec="seconds")),
        )


def has_consent(user_id: int, db_path: Path | str = DEFAULT_DB) -> bool:
    with _connect(db_path) as conn:
        row = conn.execute("SELECT 1 FROM consents WHERE user_id=?", (int(user_id),)).fetchone()
        return row is not None


def process_file(src: Path | str, original_name: str, outdir: Path | str = DEFAULT_OUT):
    """Process an already-downloaded file and return paths + summary. No delivery occurs here."""
    src = Path(src)
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    suffix = Path(original_name).suffix.lower()
    if suffix == ".xlsx":
        result, output, report = process_xlsx(src, outdir)
        return {
            "job_id": result["job_id"],
            "output_path": str(output),
            "report_path": str(report),
            "rows_checked": int(result.get("rows_checked", 0)),
            "issues_count": int(result.get("issues_count", 0)),
            "note": str(result.get("note", "")),
        }
    if suffix == ".pdf":
        result = extract_pdf_text(src)
        kind = "pdf"
    elif suffix in {".png", ".jpg", ".jpeg", ".webp"}:
        result = extract_image_text(src)
        kind = "image"
    else:
        raise ValueError("نوع الملف غير مدعوم")

    job_id = uuid.uuid4().hex[:10]
    output = outdir / f"{job_id}_{kind}_text.txt"
    report = outdir / f"{job_id}_{kind}_report.json"
    output.write_text(result.get("text", "") or "لم يتم استخراج نص.", encoding="utf-8")
    payload = {
        "job_id": job_id,
        "source": Path(original_name).name,
        "type": kind,
        "ocr_used": bool(result.get("ocr_used", False)),
        "pages_processed": result.get("pages_processed"),
        "language": result.get("language"),
        "characters_extracted": len(result.get("text", "")),
        "note": result.get("note", ""),
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "human_review_required": True,
    }
    report.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return {
        "job_id": job_id,
        "output_path": str(output),
        "report_path": str(report),
        "rows_checked": 0,
        "issues_count": 0,
        "note": str(result.get("note", "")),
    }


def add_job(user_id: int, chat_id: int, original_name: str, source_path: str,
            processed: dict, db_path: Path | str = DEFAULT_DB):
    job_id = processed["job_id"]
    with _connect(db_path) as conn:
        conn.execute("""INSERT INTO jobs(
            job_id,user_id,chat_id,original_name,source_path,output_path,report_path,
            status,rows_checked,issues_count,note,created_at
        ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""", (
            job_id, int(user_id), int(chat_id), Path(original_name).name, str(source_path),
            processed["output_path"], processed["report_path"], "pending_review",
            int(processed.get("rows_checked", 0)), int(processed.get("issues_count", 0)),
            str(processed.get("note", "")), datetime.now(timezone.utc).isoformat(timespec="seconds"),
        ))
    return job_id


def get_job(job_id: str, db_path: Path | str = DEFAULT_DB):
    with _connect(db_path) as conn:
        row = conn.execute("SELECT * FROM jobs WHERE job_id=?", (job_id,)).fetchone()
        return dict(row) if row else None


def list_pending(limit: int = 10, db_path: Path | str = DEFAULT_DB):
    with _connect(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM jobs WHERE status='pending_review' ORDER BY created_at LIMIT ?",
            (max(1, min(int(limit), 30)),),
        ).fetchall()
        return [dict(row) for row in rows]


def set_status(job_id: str, status: str, db_path: Path | str = DEFAULT_DB):
    allowed = {"approved", "rejected", "deleted"}
    if status not in allowed:
        raise ValueError("حالة غير مسموحة")
    with _connect(db_path) as conn:
        cur = conn.execute(
            "UPDATE jobs SET status=? WHERE job_id=? AND status='pending_review'",
            (status, job_id),
        )
        return cur.rowcount == 1


def revoke_consent(user_id: int, db_path: Path | str = DEFAULT_DB):
    with _connect(db_path) as conn:
        cur = conn.execute("DELETE FROM consents WHERE user_id=?", (int(user_id),))
        return cur.rowcount > 0


def purge_user_data(user_id: int, db_path: Path | str = DEFAULT_DB):
    with _connect(db_path) as conn:
        rows = conn.execute("SELECT job_id FROM jobs WHERE user_id=?", (int(user_id),)).fetchall()
    removed = 0
    for row in rows:
        if purge_job(row["job_id"], db_path):
            removed += 1
    revoke_consent(user_id, db_path)
    return removed


def purge_job(job_id: str, db_path: Path | str = DEFAULT_DB):
    row = get_job(job_id, db_path)
    if not row:
        return False
    allowed_root = Path(db_path).resolve().parent
    for key in ("source_path", "output_path", "report_path"):
        try:
            raw = row[key]
            if not raw:
                continue
            candidate = Path(raw).resolve()
            candidate.relative_to(allowed_root)
            if candidate.is_file() and not candidate.is_symlink():
                candidate.unlink(missing_ok=True)
        except (OSError, ValueError):
            # Never delete files outside the data directory associated with this database.
            pass
    with _connect(db_path) as conn:
        conn.execute("UPDATE jobs SET status='deleted', source_path='', output_path='', report_path='' WHERE job_id=?", (job_id,))
    return True
