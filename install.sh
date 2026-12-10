#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
command -v python >/dev/null 2>&1 || { echo "Python غير مثبت. ثبّته من مستودع Termux الرسمي أولاً: pkg install python"; exit 1; }
python -m venv --system-site-packages .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
mkdir -p data/inbox data/output data/reports logs
chmod 700 data logs
 echo "تم تثبيت ANWAR TAYR. شغّل: bash start.sh"
