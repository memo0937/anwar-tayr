import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "data" / "tayr_core.sqlite3"


def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with connect() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS projects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'planned',
            notes TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'open',
            project_code TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS approvals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            action TEXT NOT NULL,
            details TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'pending',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS audit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event TEXT NOT NULL,
            details TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        """)
        con.execute("INSERT OR IGNORE INTO projects(code,name,status,notes) VALUES(?,?,?,?)",
                    ("CATALOG_RESCUE", "Catalog Rescue AI", "audited", "MVP اختُبر سابقاً؛ يلزم نقل وفحص تكاملي"))
        con.execute("INSERT OR IGNORE INTO projects(code,name,status,notes) VALUES(?,?,?,?)",
                    ("TAYR_ASSISTANT", "TAYR AI Android MVP", "audited", "MVP محلي اختُبر سابقاً؛ لا يتضمن نموذج AI"))
        con.execute("INSERT INTO audit_log(event,details) VALUES(?,?)",
                    ("core_initialized", "TAYR DIGITAL CORE initialized"))


def list_projects():
    with connect() as con:
        return [dict(r) for r in con.execute("SELECT * FROM projects ORDER BY id")]


def add_task(title, project_code=None):
    title = title.strip()
    if not title:
        raise ValueError("عنوان المهمة مطلوب")
    with connect() as con:
        cur = con.execute("INSERT INTO tasks(title,project_code) VALUES(?,?)", (title, project_code))
        con.execute("INSERT INTO audit_log(event,details) VALUES(?,?)", ("task_created", title))
        return cur.lastrowid


def list_tasks():
    with connect() as con:
        return [dict(r) for r in con.execute("SELECT * FROM tasks ORDER BY id DESC")]


def create_approval(action, details=""):
    with connect() as con:
        cur = con.execute("INSERT INTO approvals(action,details) VALUES(?,?)", (action, details))
        return cur.lastrowid


def list_approvals():
    with connect() as con:
        return [dict(r) for r in con.execute("SELECT * FROM approvals ORDER BY id DESC")]
