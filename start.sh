#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then echo "نفّذ bash install.sh أولاً"; exit 1; fi
if [ -z "${ANWAR_ADMIN_PASSWORD:-}" ]; then
  read -rsp "أنشئ كلمة مرور لوحة الإدارة (12 حرفاً على الأقل): " ANWAR_ADMIN_PASSWORD; echo
fi
if [ "${#ANWAR_ADMIN_PASSWORD}" -lt 12 ]; then echo "كلمة المرور قصيرة؛ الحد الأدنى 12 حرفاً."; exit 1; fi
export ANWAR_ADMIN_PASSWORD
mkdir -p data/inbox data/output data/reports logs
chmod 700 data logs
 echo "ANWAR TAYR 1.1.0: http://127.0.0.1:8080"
 echo "لوحة الإدارة محمية بكلمة المرور التي أدخلتها. لا تشاركها."
exec .venv/bin/python -m uvicorn anwar_app:app --host 127.0.0.1 --port 8080
