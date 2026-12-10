from datetime import datetime
from pathlib import Path
import shutil
from core.db import DB_PATH

ROOT = Path(__file__).resolve().parents[1]
BACKUPS = ROOT / "backups"
BACKUPS.mkdir(exist_ok=True)
if not DB_PATH.exists():
    raise SystemExit("قاعدة البيانات غير موجودة؛ شغّل run.py مرة واحدة أولاً")
target = BACKUPS / f"tayr_core_{datetime.now().strftime('%Y%m%d_%H%M%S')}.sqlite3"
shutil.copy2(DB_PATH, target)
print(f"Backup created: {target}")
