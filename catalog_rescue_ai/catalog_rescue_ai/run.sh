#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
PYTHON="$PWD/.venv/bin/python"
if [ ! -x "$PYTHON" ]; then
  echo "بيئة المشروع غير موجودة. شغّل bash install.sh أولاً."
  exit 1
fi
mkdir -p data/inbox data/output data/reports
exec "$PYTHON" -m uvicorn catalog_rescue.web:app --host 127.0.0.1 --port 8000
